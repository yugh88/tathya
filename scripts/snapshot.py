# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Fetch a public URL as a time-stamped snapshot and record it in inputs/public/manifest.json.

Usage: python scripts/snapshot.py <url> <saved_name> [--kind rhp|nse_page|...] [--note "..."]
HTML pages are saved as .html and also printed to PDF (if Chrome/LibreOffice is available).
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import http.client
import json
import pathlib
import subprocess
import time
import urllib.error
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "inputs" / "public"
MANIFEST = OUT / "manifest.json"  # rebound by --out-dir (e.g. deals/<id>/inputs/public)
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"


def sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def load() -> list[dict]:
    return json.loads(MANIFEST.read_text()) if MANIFEST.exists() else []


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("url")
    ap.add_argument("name")
    ap.add_argument("--kind", default="other")
    ap.add_argument("--source-owner", default="public")
    ap.add_argument("--note", default="")
    ap.add_argument("--doc-date", default="")
    ap.add_argument("--out-dir", default="")
    a = ap.parse_args()
    global OUT, MANIFEST
    if a.out_dir:
        OUT = (ROOT / a.out_dir).resolve()
        MANIFEST = OUT / "manifest.json"
    OUT.mkdir(parents=True, exist_ok=True)
    dest = OUT / a.name
    req = urllib.request.Request(a.url, headers={"User-Agent": UA, "Accept": "*/*"})
    retrieved_at = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    for attempt in range(4):  # public sites drop large downloads now and then; retry with back-off
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                ctype = r.headers.get("Content-Type", "")
                data = r.read()
            break
        except (http.client.IncompleteRead, urllib.error.URLError, TimeoutError, ConnectionError):
            if attempt == 3:
                raise
            time.sleep(5 * (attempt + 1))
    dest.write_bytes(data)
    entry = {
        "file": a.name,
        "url": a.url,
        "kind": a.kind,
        "source_owner": a.source_owner,
        "content_type": ctype,
        "bytes": len(data),
        "sha256": sha256(dest),
        "retrieved_at": retrieved_at,
        "note": a.note,
    }
    if a.doc_date:
        entry["doc_date"] = a.doc_date
    if "html" in ctype and dest.suffix != ".pdf":
        pdf = dest.with_suffix(".pdf")
        chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        if pathlib.Path(chrome).exists():
            subprocess.run([chrome, "--headless", "--disable-gpu", f"--print-to-pdf={pdf}", a.url],
                           capture_output=True, timeout=120)
        if pdf.exists():
            entry["pdf_render"] = pdf.name
            entry["pdf_sha256"] = sha256(pdf)
    old = next((e for e in load() if e["file"] == a.name), {})
    entry = {**old, **{k: v for k, v in entry.items() if v or k not in old}}  # keep curated annotations
    m = [e for e in load() if e["file"] != a.name] + [entry]
    MANIFEST.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n")
    print(json.dumps(entry, indent=2))


if __name__ == "__main__":
    main()
