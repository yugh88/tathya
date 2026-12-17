# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""OCR profile comparison (v1 first path vs v2 improvement pass) on the DEV scanned RHPs only.

The dev scans are SYNTHETIC: digital dev RHPs rendered to 1-bit images with the text layer removed
(scripts/make_scan.py). Their digital twin gives the true page text, and the twin's gold applies unchanged.
Locked sets (held-out v2, v3, v4) are never read here: splits.assert_dev runs before any page is opened.

Three measures:
  1. pages   on every gold page of each scan, against the digital twin's text:
               fig_recall   share of the twin's figures found in the OCR text,
               word_recall  share of the twin's words (3+ letters) found,
               row_recall   share of gold figures found on the same OCR line as their row label (the words just
                            before the figure in the gold quote; what a table reader needs). A subtotal row with
                            no label of its own cannot pass, under either profile.
  2. degraded  the same pages made worse on purpose (SYNTHETIC: rotated 1.5 degrees, salt-and-pepper noise 2%),
               to test deskew and denoise, which the clean synthetic scans do not exercise.
  3. rules   the full rules pipeline on each scan under each profile, scored against gold (recall, precision).

    python eval/ocr_eval.py                 # all three, writes eval/ocr_compare.json
    python eval/ocr_eval.py --skip-rules    # page measures only
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import pathlib
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pymupdf
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

from tathya.eval import splits
from tathya.ingest import ocr as O
from tathya.ingest.parse import normalise, ocr_page

SCANS = {"travelstack_scan": "travelstack", "icel_scan": "icel"}  # dev SYNTHETIC scans -> digital twin
NUM = re.compile(r"\(?\d[\d,]*\.\d+\)?|\d{1,3}(?:,\d{2,3})+")
WORD = re.compile(r"[A-Za-z]{3,}")


def figs(t: str) -> list[str]:
    return [m.group(0).strip("()") for m in NUM.finditer(t)]


def pdf_of(deal: str, pattern: str = "*.pdf") -> pathlib.Path:
    return min((ROOT / "deals" / deal / "inputs" / "public").glob(pattern))


def row_label(quote: str, printed: str) -> list[str]:
    """The row label words in a gold quote: the words just before the figure, after skipping the row's earlier
    figures and note numbers (up to three words of 4+ letters). Empty for an unlabelled subtotal row."""
    toks = quote.replace("(", " ").replace(")", " ").split()
    try:
        i = next(k for k, t in enumerate(toks) if t.strip("-%") == printed)
    except StopIteration:
        return []
    while i > 0 and re.fullmatch(r"[-–—\d,.%]+", toks[i - 1]):
        i -= 1
    words: list[str] = []
    while i > 0 and not re.fullmatch(r"[-–—\d,.%]+", toks[i - 1]):
        i -= 1
        words.insert(0, toks[i])
    return [w for w in (re.sub(r"[^A-Za-z]", "", w) for w in words) if len(w) >= 4][-3:]


def degrade(img: Image.Image, seed: int) -> Image.Image:
    """SYNTHETIC damage: a 1.5 degree rotation and 2% salt-and-pepper noise."""
    g = img.convert("L").rotate(1.5, resample=Image.BICUBIC, expand=False, fillcolor=255)
    a = np.asarray(g).copy()
    rng = np.random.default_rng(seed)
    m = rng.random(a.shape)
    a[m < 0.01] = 0
    a[m > 0.99] = 255
    return Image.fromarray(a)


def page_text(profile: str, scan: pathlib.Path, index: int, damaged: bool) -> str:
    with pymupdf.open(scan) as doc:
        if profile == "v1":
            if not damaged:
                return ocr_page(doc[index], langs="eng")[0]
            pix = doc[index].get_pixmap(dpi=300)
            img = degrade(Image.frombytes("RGB", (pix.width, pix.height), pix.samples), index)
            tmp = pymupdf.open()
            buf = __import__("io").BytesIO()
            img.save(buf, format="PNG")
            pg = tmp.new_page(width=doc[index].rect.width, height=doc[index].rect.height)
            pg.insert_image(pg.rect, stream=buf.getvalue())
            return ocr_page(pg, langs="eng")[0]
        s = O.settings({"ocr": {"profile": profile}})
        img = O.render(doc[index], s)
    if damaged:
        img = degrade(img, index)
    return O.ocr_image(img, s, "eng")[0]


def page_measures(profile: str, damaged: bool) -> dict:
    tot = {"fig": [0, 0], "word": [0, 0], "row": [0, 0]}
    t0 = time.perf_counter()
    n = 0
    for scan_deal, twin in SCANS.items():
        splits.assert_dev(scan_deal, "OCR evaluation")
        gold = json.loads((ROOT / "deals" / twin / "gold.json").read_text())
        pages = sorted({f["page"] for f in gold["fields"] if isinstance(f.get("page"), int)})
        scan = pdf_of(scan_deal)
        with ThreadPoolExecutor(max(1, (os.cpu_count() or 2) - 1)) as ex:
            texts = dict(zip(pages, ex.map(lambda p, sc=scan: page_text(profile, sc, p - 1, damaged), pages), strict=True))
        n += len(pages)
        with pymupdf.open(pdf_of(twin, "*RHP*.pdf")) as dig:
            for p, txt in texts.items():
                true = dig[p - 1].get_text()
                got_f, got_w = set(figs(txt)), set(WORD.findall(txt))
                tf, tw = figs(true), WORD.findall(true)
                tot["fig"][0] += sum(t in got_f for t in tf)
                tot["fig"][1] += len(tf)
                tot["word"][0] += sum(w in got_w for w in tw)
                tot["word"][1] += len(tw)
                lines = [normalise(ln) for ln in txt.splitlines()]
                for f in gold["fields"]:
                    if f.get("page") != p or f.get("type") != "number" or not f.get("printed"):
                        continue
                    pr = f["printed"].strip("()-")
                    label = row_label(f.get("quote", ""), pr)
                    tot["row"][0] += any(pr in figs(ln) and all(w.lower() in ln.lower() for w in label)
                                         for ln in lines)
                    tot["row"][1] += 1
    out = {f"{k}_recall": round(a / b, 4) for k, (a, b) in tot.items()}
    out.update({f"{k}_n": b for k, (_, b) in tot.items()})
    out["pages"] = n
    out["wall_seconds"] = round(time.perf_counter() - t0, 1)
    return out


def rules(profile: str) -> dict:
    from run_eval import run_mode
    os.environ["TATHYA_OCR_PROFILE"] = profile
    try:
        per = {}
        for scan_deal in SCANS:
            splits.assert_dev(scan_deal, "OCR evaluation")
            s, _ = run_mode(scan_deal, "rules")
            m = s["metrics"]["all"]
            per[scan_deal] = {k: m[k] for k in ("gold_with_value", "shown", "correct_shown", "precision", "recall")}
            per[scan_deal]["wall_seconds"] = s.get("wall_seconds")
        g = sum(v["gold_with_value"] for v in per.values())
        sh = sum(v["shown"] for v in per.values())
        c = sum(v["correct_shown"] for v in per.values())
        per["pooled"] = {"gold_with_value": g, "shown": sh, "correct_shown": c,
                         "precision": round(c / sh, 4) if sh else None, "recall": round(c / g, 4) if g else None}
        return per
    finally:
        os.environ.pop("TATHYA_OCR_PROFILE", None)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-rules", action="store_true")
    a = ap.parse_args()
    out: dict = {"date": dt.date.today().isoformat(), "set": "dev scans only (SYNTHETIC)", "deals": SCANS,
                 "profiles": {k: v for k, v in O.PROFILES.items() if k in ("v1", "v2")}, "pages": {}, "degraded": {}}
    for prof in ("v1", "v2"):
        out["pages"][prof] = page_measures(prof, damaged=False)
        print("pages", prof, out["pages"][prof], flush=True)
        out["degraded"][prof] = page_measures(prof, damaged=True)
        print("degraded", prof, out["degraded"][prof], flush=True)
    if not a.skip_rules:
        out["rules"] = {}
        for prof in ("v1", "v2"):
            out["rules"][prof] = rules(prof)
            print("rules", prof, out["rules"][prof]["pooled"], flush=True)
    (ROOT / "eval" / "ocr_compare.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
