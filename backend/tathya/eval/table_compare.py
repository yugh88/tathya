# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Table parsing compared on dev gold: the engine's text-line row reader (PyMuPDF text) against pdfplumber's
layout-aware table extraction (ruled tables, then tables found by text alignment). Each method is given the gold page of every statement field (so locating the page
is not being measured, only reading the row) and the same column order (statement_periods of the page); a cell
counts as correct when its value, after the statement's scale, equals the gold value exactly.

    python -m tathya.eval.table_compare            # dev deals only (held-out refused)
Writes eval/tables.json.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
import time
from decimal import Decimal

import pdfplumber

from tathya.eval import splits
from tathya.extract.common import fy_of, statement_periods, table_row, try_num
from tathya.extract.deterministic import BS_ROWS, EPS_PFX, PL_ROWS, ROW, _scale_of
from tathya.ingest.parse import normalise, parse_pdf
from tathya.numbers import SCALES

ROOT = pathlib.Path(__file__).resolve().parents[3]


def _rhp(deal: str) -> pathlib.Path:
    if deal == "tonbo":
        return ROOT / "inputs/public/tonbo_RHP_2026-10-10_SEBI.pdf"
    return next((ROOT / "deals" / deal / "inputs" / "public").glob("*RHP*.pdf"))


def _gold(deal: str) -> dict:
    p = ROOT / "eval/gold/tonbo.json" if deal == "tonbo" else ROOT / "deals" / deal / "gold.json"
    return json.loads(p.read_text())


def _specs(fam: str) -> list[tuple[str, str | None]]:
    out = []
    for spec in PL_ROWS + BS_ROWS:
        if spec[0] != fam:
            continue
        rx = spec[2]
        if rx.startswith("^") and not rx.startswith(("^(?:-", ROW, EPS_PFX)):
            rx = ROW + rx[1:]
        out.append((rx, spec[5] if len(spec) > 5 else None))
    return out


def _period_col(page_text: str, period: str, bs: bool) -> tuple[int, int] | None:
    pers = statement_periods(page_text)
    ids = [fy_of(x) if x.startswith("AT-") and bs else x for x in pers]
    return (ids.index(period), len(ids)) if period in ids else None


def _plumber_row(tables: list[list[list[str | None]]], rx: str, after: str | None, ncols: int) -> list | None:
    lab = re.compile(rx, re.I)
    arx = re.compile(after, re.I) if after else None
    for t in tables:
        seen_after = arx is None
        for row in t:
            cells = [normalise(c or "").replace("\n", " ").strip() for c in row]
            label = next((c for c in cells if c and try_num(c) is None), "")
            if arx and not seen_after and arx.search(label):
                seen_after = True
                continue
            if not seen_after or not label or not lab.search(label):
                continue
            nums = [try_num(c) for c in cells if c and try_num(c) is not None and c != label]
            if len(nums) >= ncols:
                return nums[-ncols:]
    return None


def compare(deals: list[str]) -> dict:
    splits.assert_dev_all(deals, "compare table parsers")
    res = {"text_lines": {"ok": 0, "n": 0, "sec": 0.0}, "pdfplumber": {"ok": 0, "n": 0, "sec": 0.0}, "per_deal": {}}
    for deal in deals:
        gold = _gold(deal)
        fields = [f for f in gold["fields"] if "@" in f["field_id"] and f["type"] == "number"]
        if not fields:
            continue
        path = _rhp(deal)
        pages = parse_pdf(path, ROOT / "var" / "cache", hashlib.sha256(path.read_bytes()).hexdigest(), ocr=True)
        pdf = pdfplumber.open(path)
        cache: dict[int, list] = {}
        d = {"text_lines": [0, 0], "pdfplumber": [0, 0]}
        for f in fields:
            fam, period = f["field_id"].split("@")
            pno = int(f["page"])
            pg = pages[pno - 1]
            bs = fam in {"total_equity", "cash", "total_assets", "inventories", "trade_receivables", "lt_borrowings",
                         "st_borrowings"}
            col = _period_col(pg.text, period, bs)
            if col is None:
                col = _period_col(pages[pno - 2].text, period, bs) if pno > 1 else None
            if col is None:
                continue
            k, ncols = col
            scale = _scale_of(pg.text)[0] or _scale_of(pages[pno - 2].text)[0]
            mult = Decimal(1) if fam.startswith("eps") else SCALES.get(scale, Decimal(1))
            want = Decimal(f["expected"])
            for method in ("text_lines", "pdfplumber"):
                t0 = time.perf_counter()
                got = None
                for rx, after in _specs(fam):
                    if method == "text_lines":
                        r = table_row(pg, rx, ncols, after_rx=after)
                        nums = r[0] if r else None
                    else:
                        if pno not in cache:
                            page = pdf.pages[pno - 1]
                            cache[pno] = (page.extract_tables() or [],
                                          page.extract_tables({"vertical_strategy": "text",
                                                               "horizontal_strategy": "text"}) or [])
                        # ruled tables first; tables found by text alignment when the ruled ones have no such row
                        nums = _plumber_row(cache[pno][0], rx, after, ncols) or \
                            _plumber_row(cache[pno][1], rx, after, ncols)
                    if nums:
                        got = nums[k].value * mult
                        break
                res[method]["sec"] += time.perf_counter() - t0
                res[method]["n"] += 1
                d[method][1] += 1
                if got is not None and got == want:
                    res[method]["ok"] += 1
                    d[method][0] += 1
        res["per_deal"][deal] = {m: f"{a}/{b}" for m, (a, b) in d.items()}
        pdf.close()
        print(deal, res["per_deal"][deal], flush=True)
    for m in ("text_lines", "pdfplumber"):
        r = res[m]
        r["accuracy"] = round(r["ok"] / r["n"], 4) if r["n"] else None
        r["sec"] = round(r["sec"], 2)
    return res


if __name__ == "__main__":
    ds = sys.argv[1:] or [d for d in splits.dev() if (ROOT / "deals" / d / "gold.json").exists() or d == "tonbo"]
    ds = [d for d in ds if not d.endswith("_scan")]
    out = compare(ds)
    (ROOT / "eval" / "tables.json").write_text(json.dumps(out, indent=1))
    print({m: out[m] for m in ("text_lines", "pdfplumber")})
