# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Why were the restated statements (P&L, balance sheet) found or not? One line per dev RHP and statement.

Steps logged: section map ("summary_financials" pages from the TOC / headings), the summary-statement heading match,
the generic heading fallback, the period header, the rows read, OCR route. The first failing step is the reason.
Writes eval/statement_locate.json. DEV only.
    python -m tathya.eval.statement_locate
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

from tathya.eval import splits
from tathya.extract import deterministic as D
from tathya.extract.common import Doc, has_note_column, statement_periods, table_row
from tathya.ingest.parse import normalise, parse_pdf
from tathya.models import Confidentiality, DocumentRecord

ROOT = pathlib.Path(__file__).resolve().parents[3]
HEADINGS = {"pl": r"Summary of restated (consolidated )?statement of profit and loss",
            "bs": r"Summary of restated (consolidated )?statement of assets and liabilities"}
ROWS = {"pl": D.PL_ROWS, "bs": D.BS_ROWS}


def _doc(deal: str) -> Doc | None:
    var = ROOT / "var" if deal == "tonbo" else ROOT / "var" / "deals" / deal
    run = json.loads((var / "runs" / "latest.json").read_text())
    rhp = next((d for d in run["documents"] if d["doc_type"] == "rhp"), None)
    if rhp is None:
        return None
    rec = DocumentRecord(**{**rhp, "confidentiality": Confidentiality(rhp["confidentiality"])})
    path = var / "store" / "originals" / f"{rhp['sha256']}.pdf"
    doc = Doc(rec, parse_pdf(path, var / "cache", rhp["sha256"], ocr=True), str(path))
    doc.bbox = lambda *a, **k: None
    return doc


def diagnose(doc: Doc, kind: str) -> dict[str, Any]:
    sec = doc.sections.pages("summary_financials")
    head = doc.find_pages(HEADINGS[kind], end=140)
    generic = None if head else D._generic_statement_page(doc, kind)
    out: dict[str, Any] = {"section_pages": sec[:6], "heading_pages": head[:3], "generic_page": generic}
    if not sec and not head:
        out["reason"] = "section map: no Summary Financial Information section and no summary-statement heading"
        return out
    pno = head[0] if head else (generic[0] if generic else None)
    if pno is None:
        lines = [ln.strip() for p in sec[:4] for ln in doc.page(p).text.splitlines()[:12]
                 if ln.strip().isupper() and len(ln.strip()) > 12]
        out["upper_lines_on_section_pages"] = lines[:6]
        out["reason"] = "heading style: no statement heading matched on the section pages"
        return out
    pg = doc.page(pno) if head else D._slice(doc.page(pno), generic[1])
    views = {pno: pg} if head else {pno: pg, pno + 1: D._slice(doc.page(pno + 1), 0)}
    out["page"], out["route"] = pno, pg.route
    out["heading_line"] = None if head else generic[1]
    periods = statement_periods(pg.text)
    out["periods"] = periods
    if not periods:
        t = normalise(pg.text)
        i = t.find("Particulars")
        out["header_text"] = t[i: i + 220] if i >= 0 else t[:220]
        out["reason"] = "period header: no period parsed" + (" (OCR page)" if pg.route == "ocr" else "")
        return out
    rows = {}
    for spec in ROWS[kind]:
        fid, _, rx = spec[:3]
        if fid in rows:
            continue
        for p in (pno, pno + 1):
            if p <= len(doc.pages) and table_row(views.get(p) or doc.page(p), rx if not rx.startswith("^") else D.ROW + rx[1:],
                                                 len(periods), after_rx=spec[5] if len(spec) > 5 else None,
                                                 note_col=has_note_column(pg.text)):
                rows[fid] = p
                break
    out["rows_found"] = len(rows)
    out["rows_on_next_page"] = sum(1 for p in rows.values() if p != pno)
    out["reason"] = "found" if rows else "rows: header parsed but no row label matched" + (
        " (OCR page)" if pg.route == "ocr" else "")
    return out


def main() -> dict[str, Any]:
    res = {}
    for deal in splits.dev():
        doc = _doc(deal)
        if doc is None:
            continue
        res[deal] = {k: diagnose(doc, k) for k in ("pl", "bs")}
        print(deal, {k: (v["reason"], v.get("rows_found")) for k, v in res[deal].items()}, flush=True)
    (ROOT / "eval" / "statement_locate.json").write_text(json.dumps(res, indent=1, default=str))
    return res


if __name__ == "__main__":
    main()
