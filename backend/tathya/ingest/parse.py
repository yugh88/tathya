# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Page-level parsing with coordinates. Every token keeps page number + bbox.

Router per page: digital text (PyMuPDF) vs scanned (OCR via Tesseract; eng, +hin if installed).
The OCR profile (v1 first path, v2 improvement pass) comes from config `ocr:`; see tathya/ingest/ocr.py.
Results are cached by document SHA-256 and OCR profile, so re-ingesting the same bytes is a cache hit.
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import tempfile
from dataclasses import asdict, dataclass, field

import pymupdf

SCANNED_MIN_CHARS = 50


@dataclass
class Word:
    text: str
    x0: float
    y0: float
    x1: float
    y1: float


@dataclass
class Page:
    number: int  # 1-based
    text: str
    route: str  # digital | ocr | empty
    printed_folio: str | None = None
    ocr_confidence: float | None = None
    words: list[Word] = field(default_factory=list)

    @property
    def lines(self) -> list[str]:
        return [ln.strip() for ln in self.text.splitlines() if ln.strip()]

    def norm(self) -> str:
        return normalise(self.text)


def normalise(s: str) -> str:
    s = s.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    s = s.replace("ﬁ", "fi").replace("ﬂ", "fl").replace("\xa0", " ").replace("−", "-")
    s = s.replace("\u2010", "-").replace("\u2011", "-").replace("\u2012", "-")  # Unicode hyphens ("Long‐Term")
    return re.sub(r"\s+", " ", s).strip()


def _folio(text: str) -> str | None:
    """The printed page number: a bare number in the first lines, or an SME header/footer "Page 83 of 480"."""
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for ln in lines[:3]:
        if re.fullmatch(r"\d{1,4}", ln):
            return ln
    for ln in lines[:3] + lines[-3:]:
        m = re.fullmatch(r"Page\s+(\d{1,4})\s+of\s+\d{1,4}", ln, re.I)
        if m:
            return m.group(1)
    return None


def tesseract_langs() -> set[str]:
    if not shutil.which("tesseract"):
        return set()
    out = subprocess.run(["tesseract", "--list-langs"], capture_output=True, text=True).stdout
    return {ln.strip() for ln in out.splitlines()[1:] if ln.strip()}


def ocr_page(page: pymupdf.Page, dpi: int = 300, langs: str | None = None) -> tuple[str, float, list[Word]]:
    """OCR one page with Tesseract TSV output; returns text, mean word confidence (0-1), words with bbox."""
    available = tesseract_langs()
    if not available:
        return "", 0.0, []
    if langs is None:
        langs = "+".join(lang for lang in ("eng", "hin") if lang in available) or "eng"
    pix = page.get_pixmap(dpi=dpi)
    scale = 72.0 / dpi
    with tempfile.TemporaryDirectory() as td:
        img = pathlib.Path(td) / "p.png"
        pix.save(img)
        tsv = subprocess.run(["tesseract", str(img), "stdout", "-l", langs, "tsv"],
                             capture_output=True, text=True, timeout=300).stdout
    words: list[Word] = []
    confs: list[float] = []
    lines: dict[tuple[int, int, int], list[str]] = {}
    for row in tsv.splitlines()[1:]:
        c = row.split("\t")
        if len(c) < 12 or not c[11].strip():
            continue
        conf = float(c[10])
        if conf < 0:
            continue
        x, y, w, h = (int(v) for v in c[6:10])
        words.append(Word(c[11], x * scale, y * scale, (x + w) * scale, (y + h) * scale))
        confs.append(conf / 100)
        lines.setdefault((int(c[2]), int(c[3]), int(c[4])), []).append(c[11])
    text = "\n".join(" ".join(v) for v in lines.values())
    return text, (sum(confs) / len(confs) if confs else 0.0), words


def parse_pdf(path: str | pathlib.Path, cache_dir: str | pathlib.Path | None = None, sha256: str | None = None,
              ocr: bool = True, keep_words: bool = True) -> list[Page]:
    path = pathlib.Path(path)
    from tathya.eval.splits import assert_unlocked
    from tathya.ingest import ocr as O
    assert_unlocked(path, "parsing", sha256)
    s = O.settings()
    cache = None
    if cache_dir and sha256:
        v1_cache = pathlib.Path(cache_dir) / f"{sha256}.pages.json"
        cache = v1_cache if s["name"] == "v1" else pathlib.Path(cache_dir) / f"{sha256}.pages.{O.cache_tag(s)}.json"
        hit = cache if cache.exists() else None
        if hit is None and v1_cache.exists():
            raw = json.loads(v1_cache.read_text())
            if not any(p["route"] == "ocr" for p in raw):
                hit = v1_cache  # a digital document reads the same under every OCR profile
        if hit is not None:
            raw = json.loads(hit.read_text())
            # the folio is re-read from the cached text, so a better folio rule applies without re-parsing
            return [Page(**{**p, "printed_folio": _folio(p["text"]) or p.get("printed_folio"),
                            "words": [Word(**w) for w in p["words"]]}) for p in raw]
    doc = pymupdf.open(path)
    pages: list[Page | None] = []
    todo: list[int] = []
    for i, pg in enumerate(doc):
        text = pg.get_text()
        words = [Word(w[4], w[0], w[1], w[2], w[3]) for w in pg.get_text("words")] if keep_words else []
        if len(text.strip()) >= SCANNED_MIN_CHARS:
            pages.append(Page(i + 1, text, "digital", _folio(text), None, words))
        elif ocr and pg.get_images():
            pages.append(None)
            todo.append(i)
        else:
            pages.append(Page(i + 1, text, "empty", None, None, words))
    if todo and s["name"] == "v1":
        for i in todo:
            t, conf, ws = ocr_page(doc[i])
            pages[i] = Page(i + 1, t, "ocr", _folio(t), conf, ws if keep_words else [])
    elif todo:
        available = O.langs_available()
        langs = "+".join(lang for lang in ("eng", "hin") if lang in available) or "eng"
        scale = 72.0 / s["dpi"]
        from concurrent.futures import ThreadPoolExecutor  # tesseract runs as a subprocess, so threads run in parallel
        with ThreadPoolExecutor(max_workers=s["workers"]) as ex:
            results = list(ex.map(lambda i: O.ocr_pdf_page(str(path), i, s, langs), todo)) if available else []
        for i, (t, conf, ows, _info) in zip(todo, results, strict=False):
            ws = [Word(w.text, w.x0 * scale, w.y0 * scale, w.x1 * scale, w.y1 * scale) for w in ows]
            pages[i] = Page(i + 1, t, "ocr", _folio(t), conf, ws if keep_words else [])
        for i in todo:
            if pages[i] is None:
                pages[i] = Page(i + 1, "", "ocr", None, 0.0, [])
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps([asdict(p) for p in pages]))
    return pages  # type: ignore[return-value]
