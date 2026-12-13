# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Make a SYNTHETIC scanned copy of a public RHP: every page rasterised to a black-and-white (1-bit) image, text layer removed,
so the engine has to read it through OCR. Used only to test the scanned-document path; the copy is labelled
SYNTHETIC in its file name (the registry then treats it as synthetic: never sent to an external model) and in
its manifest note. Page numbers are unchanged, so the source deal's gold labels apply as they are.

    python scripts/make_scan.py travelstack travelstack_scan [--dpi 200] [--threshold 160]
Bilevel pages, as office scanners produce them, keep the file under the 64 MB upload limit (greyscale page images
came to 72-106 MB).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import pathlib
import shutil

import pymupdf
from PIL import Image

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--dpi", type=int, default=200)
    ap.add_argument("--threshold", type=int, default=160)
    a = ap.parse_args()
    sdir, ddir = ROOT / "deals" / a.src, ROOT / "deals" / a.dst
    src = next((sdir / "inputs" / "public").glob("*RHP*.pdf"))
    out_dir = ddir / "inputs" / "public"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{a.src}_RHP_SYNTHETIC_SCAN.pdf"
    doc, new = pymupdf.open(src), pymupdf.open()
    for page in doc:
        pix = page.get_pixmap(dpi=a.dpi, colorspace=pymupdf.csGRAY)
        p = new.new_page(width=page.rect.width, height=page.rect.height)
        im = Image.frombytes("L", (pix.width, pix.height), pix.samples).point(
            lambda v: 255 if v > a.threshold else 0, mode="1")
        buf = io.BytesIO()
        im.save(buf, format="PNG", optimize=True)
        p.insert_image(p.rect, stream=buf.getvalue())
    new.save(out, deflate=True, garbage=3)
    sha = hashlib.sha256(out.read_bytes()).hexdigest()
    src_manifest = json.loads((sdir / "inputs" / "public" / "manifest.json").read_text())[0]
    (out_dir / "manifest.json").write_text(json.dumps([{
        "file": out.name, "url": src_manifest.get("url"), "kind": "rhp",
        "source_owner": "SYNTHETIC scan made by the team from " + src_manifest.get("source_owner", "a public filing"),
        "content_type": "application/pdf", "bytes": out.stat().st_size, "sha256": sha,
        "retrieved_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "note": f"SYNTHETIC SCAN: {src.name} rasterised at {a.dpi} dpi black-and-white (threshold {a.threshold}), text layer removed "
                "(scripts/make_scan.py); tests the OCR path only"}], indent=1))
    shutil.copy(sdir / "deal.yaml", ddir / "deal.yaml")
    y = (ddir / "deal.yaml").read_text().replace("id: ", "id: SCAN-", 1)
    (ddir / "deal.yaml").write_text("# SYNTHETIC SCAN of deals/" + a.src + " (scripts/make_scan.py)\n" + y)
    gold = json.loads((sdir / "gold.json").read_text())
    for f in gold["fields"]:
        if f.get("doc"):
            f["doc"] = out.name
    gold["case"] = f"SYNTHETIC SCAN of {a.src}: " + gold.get("case", "")
    gold["status"] = "gold copied from deals/" + a.src + " (same pages); the document is a synthetic scan"
    (ddir / "gold.json").write_text(json.dumps(gold, indent=1, ensure_ascii=False))
    print(out, f"{out.stat().st_size / 1e6:.1f} MB", len(new), "pages")


if __name__ == "__main__":
    main()
