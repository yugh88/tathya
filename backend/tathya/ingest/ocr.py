# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""OCR for scanned pages: image preprocessing, Tesseract settings and table layout (config `ocr:`).

Profiles:
  v1  the first OCR path (parse.ocr_page): 300 dpi colour render, Tesseract defaults, lines in Tesseract's block order.
  v2  the improvement pass:
      - grey render at a higher DPI (upscaling);
      - median-filter denoise;
      - deskew by projection profile;
      - Otsu binarisation;
      - LSTM engine with interword spaces preserved;
      - on table pages, rows rebuilt from word boxes (a second pass as one block, `table_psm: 6`, is available but
        read ruled tables worse on the dev scans: figure recall 70.9% vs 99.1%).
        A wrapped label is re-joined before its figures, whether it wraps below them ("Revenue from 2,333.48 ... /
        operations") or above them ("Profit before exceptional and / items and tax 1,892.68"), and a wrapped
        column header is read column by column.

The text is only re-ordered: every word is still the word Tesseract read, with its box on the page, so a citation
is checked against what the scan says. Nothing is inferred or filled in.
"""
from __future__ import annotations

import os
import pathlib
import re
import shutil
import statistics
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pymupdf
from PIL import Image, ImageFilter

REV = 1  # bump when the v2 code changes what it reads; the cache key carries it with a hash of the settings
PROFILES: dict[str, dict[str, Any]] = {
    "v1": {"dpi": 300, "grey": False, "denoise": False, "deskew": False, "binarise": False, "oem": None, "psm": None,
           "table_psm": None, "table_layout": False},
    "v2": {"dpi": 400, "grey": True, "denoise": True, "deskew": True, "binarise": True, "oem": 1, "psm": 3,
           "table_psm": None, "table_layout": True},
}
NUM = re.compile(r"^[(\[]?[-–]?[₹%`]?\d[\d,]*(\.\d+)?[)\]]?[%*#^]*$")
DASH = {"-", "–", "—"}
CONNECTORS = {"from", "and", "of", "for", "to", "in", "on", "the", "before", "after", "per", "with", "by", "under",
              "restated", "&", "/"}


@dataclass
class OWord:
    text: str
    x0: int
    y0: int
    x1: int
    y1: int
    conf: float

    @property
    def yc(self) -> float:
        return (self.y0 + self.y1) / 2

    @property
    def h(self) -> int:
        return max(1, self.y1 - self.y0)


@dataclass
class Line:
    words: list[OWord] = field(default_factory=list)

    @property
    def yc(self) -> float:
        return statistics.fmean(w.yc for w in self.words)

    @property
    def y0(self) -> int:
        return min(w.y0 for w in self.words)

    @property
    def y1(self) -> int:
        return max(w.y1 for w in self.words)


def settings(cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    """The OCR profile in force: env TATHYA_OCR_PROFILE (for measurement), else config `ocr.profile`, else v1.
    Keys under `ocr:` override the profile's values."""
    cfg = cfg if cfg is not None else _config()
    o = (cfg or {}).get("ocr") or {}
    name = os.environ.get("TATHYA_OCR_PROFILE") or o.get("profile") or "v1"
    if name not in PROFILES:
        raise ValueError(f"unknown OCR profile {name!r}; expected one of {sorted(PROFILES)}")
    s = dict(PROFILES[name])
    s.update({k: v for k, v in o.items() if k in s})
    s["name"] = name
    s["workers"] = int(o.get("workers") or max(1, (os.cpu_count() or 2) - 1))
    return s


def cache_tag(s: dict[str, Any]) -> str:
    """Cache-file tag for a non-v1 profile: name, code revision and a hash of the settings that change the text."""
    import hashlib
    import json
    keyed = {k: v for k, v in s.items() if k not in ("name", "workers")}
    h = hashlib.sha256(json.dumps(keyed, sort_keys=True).encode()).hexdigest()[:8]
    return f"ocr-{s['name']}-r{REV}-{h}"


def _config() -> dict[str, Any]:
    import yaml
    p = pathlib.Path(__file__).resolve().parents[3] / "config" / "tathya.yaml"
    return yaml.safe_load(p.read_text()) if p.exists() else {}


# ---------------------------------------------------------------- image preprocessing

def otsu(a: np.ndarray) -> int:
    hist = np.bincount(a.ravel(), minlength=256).astype(float)
    total, cum, cum_mean = a.size, np.cumsum(hist), np.cumsum(hist * np.arange(256))
    w0, w1 = cum, total - cum
    with np.errstate(divide="ignore", invalid="ignore"):
        between = (cum_mean[-1] * w0 - cum_mean * total) ** 2 / (w0 * w1)
    return int(np.nanargmax(between))


def skew_angle(img: Image.Image, limit: float = 5.0, step: float = 0.25) -> float:
    """Text skew in degrees (positive = counter-clockwise), from the angle that makes row ink sums peakiest."""
    small = img.convert("L")
    small.thumbnail((1000, 1000))
    ink = Image.fromarray((np.asarray(small) <= otsu(np.asarray(small))).astype(np.uint8) * 255)  # dark class
    best, best_score = 0.0, -1.0
    for ang in np.arange(-limit, limit + step / 2, step):
        rows = np.asarray(ink.rotate(float(ang), resample=Image.NEAREST, fillcolor=0)).sum(axis=1, dtype=float)
        score = float(np.var(rows))
        if score > best_score:
            best, best_score = float(ang), score
    return round(best, 2)


def preprocess(img: Image.Image, s: dict[str, Any]) -> tuple[Image.Image, dict[str, Any]]:
    info: dict[str, Any] = {}
    if s["grey"]:
        img = img.convert("L")
    if s["denoise"]:
        img = img.filter(ImageFilter.MedianFilter(3))
    if s["deskew"]:
        ang = skew_angle(img)
        info["skew_deg"] = ang
        if abs(ang) >= 0.3:
            img = img.rotate(ang, resample=Image.BICUBIC, expand=False, fillcolor=255)
    if s["binarise"]:
        a = np.asarray(img.convert("L"))
        img = Image.fromarray(np.where(a > otsu(a), 255, 0).astype(np.uint8))
    return img, info


# ---------------------------------------------------------------- tesseract

def langs_available() -> set[str]:
    if not shutil.which("tesseract"):
        return set()
    out = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True).stdout
    return {ln.strip() for ln in out.splitlines()[1:] if ln.strip()}


def tesseract_words(img: Image.Image, langs: str, dpi: int, oem: int | None, psm: int | None) -> list[OWord]:
    args = ["-l", langs]
    if oem is not None:
        args += ["--oem", str(oem)]
    if psm is not None:
        args += ["--psm", str(psm), "-c", "preserve_interword_spaces=1"]
    args += ["--dpi", str(dpi)]
    with tempfile.TemporaryDirectory() as td:
        p = pathlib.Path(td) / "p.png"
        img.save(p)
        tsv = subprocess.run(["tesseract", str(p), "stdout", *args, "tsv"], capture_output=True, text=True,
                             timeout=300).stdout
    out: list[OWord] = []
    for row in tsv.splitlines()[1:]:
        c = row.split("\t")
        if len(c) < 12 or not c[11].strip() or float(c[10]) < 0:
            continue
        x, y, w, h = (int(v) for v in c[6:10])
        out.append(OWord(c[11].strip(), x, y, x + w, y + h, float(c[10]) / 100))
    return out


# ---------------------------------------------------------------- table layout

def rows(words: list[OWord]) -> list[Line]:
    """Visual rows across the full page width: words whose centres sit within half a line height."""
    if not words:
        return []
    hmed = statistics.median(w.h for w in words)
    out: list[Line] = []
    for w in sorted(words, key=lambda w: (w.yc, w.x0)):
        if out and abs(w.yc - out[-1].yc) <= 0.5 * hmed:
            out[-1].words.append(w)
        else:
            out.append(Line([w]))
    for ln in out:
        ln.words.sort(key=lambda w: w.x0)
    return out


YEAR_OR_DAY = re.compile(r"^((19|20)\d{2}|\d{1,2},)$")  # "2026", "31," are dates in a header, not amounts


def _is_num(t: str) -> bool:
    return bool(NUM.match(t)) and not YEAR_OR_DAY.match(t)


def split_values(ln: Line) -> tuple[list[OWord], list[OWord]]:
    """(label words, trailing value words): the run of figures (or nil dashes) at the right end of a row."""
    ws = ln.words
    i = len(ws)
    while i > 0 and (_is_num(ws[i - 1].text) or ws[i - 1].text in DASH):
        i -= 1
    vals = ws[i:]
    if not any(_is_num(w.text) for w in vals):
        return ws, []
    return ws[:i], vals


def is_table(lines: list[Line], min_rows: int = 4) -> bool:
    return sum(1 for ln in lines if sum(_is_num(w.text) for w in split_values(ln)[1]) >= 2) >= min_rows


def _columns(lines: list[Line]) -> list[float]:
    """Right edges of the figure columns (figures are right-aligned), from the rows that carry the most common
    number of figures."""
    runs = [split_values(ln)[1] for ln in lines]
    runs = [r for r in runs if len(r) >= 2]
    if not runs:
        return []
    k = statistics.mode(len(r) for r in runs)
    full = [r for r in runs if len(r) == k]
    return [statistics.median(r[j].x1 for r in full) for j in range(k)]


def _cells(ws: list[OWord], hmed: float) -> list[list[OWord]]:
    """Split a header line into cells at gaps wider than a word height."""
    out: list[list[OWord]] = []
    for w in ws:
        if out and w.x0 - out[-1][-1].x1 <= 1.2 * hmed:
            out[-1].append(w)
        else:
            out.append([w])
    return out


def table_text(words: list[OWord]) -> str:
    """Rows rebuilt from word boxes; wrapped labels re-joined before their figures; a wrapped column header read
    column by column. Returns one text line per logical row."""
    lines = rows(words)
    if not lines:
        return ""
    cols = _columns(lines)
    value_x = min((split_values(ln)[1][0].x0 for ln in lines if len(split_values(ln)[1]) >= 2), default=None)
    hmed = statistics.median(w.h for w in words)

    def col_of(cell: list[OWord]) -> int:
        return min(range(len(cols)), key=lambda j: abs(cols[j] - cell[-1].x1))

    def head_cells(ln: Line) -> tuple[list[str], dict[int, list[str]]]:
        left: list[str] = []
        per: dict[int, list[str]] = {}
        for cell in _cells(ln.words, hmed):
            if value_x is not None and cell[-1].x1 > value_x - 2 * hmed:
                per.setdefault(col_of(cell), []).extend(w.text for w in cell)
            else:
                left.extend(w.text for w in cell)
        return left, per

    # 1. the column header just above the first figure row, read column by column
    first_val = next((i for i, ln in enumerate(lines) if len(split_values(ln)[1]) >= 2), None)
    header_idx: list[int] = []
    if first_val is not None and cols and value_x is not None:
        i = first_val - 1
        while i >= 0 and not head_cells(lines[i])[1]:
            i -= 1  # section labels such as "I. Income" stay where they are
        seen_multi = False
        while i >= 0 and len(header_idx) < 6 and head_cells(lines[i])[1] and len(split_values(lines[i])[1]) < 2:
            ncols = len(head_cells(lines[i])[1])
            if seen_multi and ncols < 2:
                break  # above a multi-column header row only column headers continue (not a unit line)
            if header_idx and lines[header_idx[0]].yc - lines[i].yc > 1.8 * hmed:
                break  # a header wraps tightly; a wider gap is a title or unit line above the table
            seen_multi = seen_multi or ncols >= 2
            header_idx.insert(0, i)
            i -= 1
    header_line = None
    if header_idx:
        left_all: list[str] = []
        per_col: dict[int, list[str]] = {}
        for i in header_idx:
            left, per = head_cells(lines[i])
            left_all += left
            for j, t in per.items():
                per_col.setdefault(j, []).extend(t)
        header_line = " ".join(left_all + [" ".join(per_col[j]) for j in sorted(per_col)])

    # 2. logical rows
    logical: list[tuple[list[str], list[str], Line]] = []
    for i, ln in enumerate(lines):
        if i in header_idx:
            if i == header_idx[0]:
                logical.append(([header_line or ""], [], ln))
            continue
        label, vals = split_values(ln)
        if not vals and logical and logical[-1][1]:
            prev_label, prev_vals, prev_ln = logical[-1]
            first = label[0].text if label else ""
            gap = ln.y0 - prev_ln.y1
            cont = first[:1].islower() or first[:1] in "(&/" or (prev_label and prev_label[-1].lower() in CONNECTORS)
            if cont and gap <= 1.2 * hmed and (value_x is None or all(w.x1 <= value_x for w in label)):
                logical[-1] = (prev_label + [w.text for w in label], prev_vals, ln)
                continue
        if vals and label and logical and not logical[-1][1] and logical[-1][0]:
            prev_label, _, prev_ln = logical[-1]
            first = label[0].text
            starts_cont = first[:1].islower() or first[:1] in "(&/" or prev_label[-1].lower() in CONNECTORS
            if starts_cont and not prev_label[-1].endswith(":") and ln.y0 - prev_ln.y1 <= 1.2 * hmed \
                    and i - 1 not in header_idx:
                logical[-1] = (prev_label + [w.text for w in label], [w.text for w in vals], ln)
                continue  # a label wrapped above its figures: "Profit before ... / items and tax 1,892.68"
        logical.append(([w.text for w in label], [w.text for w in vals], ln))
    return "\n".join(t for t in (" ".join(lb + vs).strip() for lb, vs, _ in logical) if t)


def plain_text(words: list[OWord]) -> str:
    return "\n".join(" ".join(w.text for w in ln.words) for ln in rows(words))


# ---------------------------------------------------------------- one page

def render(page: pymupdf.Page, s: dict[str, Any]) -> Image.Image:
    pix = page.get_pixmap(dpi=s["dpi"], colorspace=pymupdf.csGRAY if s["grey"] else pymupdf.csRGB)
    return Image.frombytes("L" if s["grey"] else "RGB", (pix.width, pix.height), pix.samples)


def ocr_image(img: Image.Image, s: dict[str, Any], langs: str) -> tuple[str, float, list[OWord], dict[str, Any]]:
    """v2: preprocess, OCR, and on table pages re-OCR as one block and rebuild the rows."""
    img, info = preprocess(img, s)
    words = tesseract_words(img, langs, s["dpi"], s["oem"], s["psm"])
    text = plain_text(words)
    if s["table_layout"] and is_table(rows(words)):
        info["table"] = True
        if s["table_psm"] is not None and s["table_psm"] != s["psm"]:
            words = tesseract_words(img, langs, s["dpi"], s["oem"], s["table_psm"]) or words
        text = table_text(words)
    return text, (statistics.fmean(w.conf for w in words) if words else 0.0), words, info


def ocr_pdf_page(path: str, index: int, s: dict[str, Any], langs: str) -> tuple[str, float, list[OWord], dict[str, Any]]:
    """OCR page `index` (0-based) of the PDF at `path`; opens its own handle so pages can run in parallel."""
    with pymupdf.open(path) as doc:
        img = render(doc[index], s)
    return ocr_image(img, s, langs)
