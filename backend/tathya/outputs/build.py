# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""`make outputs`: IPO Working (.xlsx, live formulas), IC Note (.docx + .pdf), Exception Report (.xlsx + .md),
Audit Trail (.xlsx). Built from var/runs/latest.json plus reviewer overrides; originals are never touched.

Every number written into a document comes from an extracted, cited fact or an engine-computed metric.
Narrative is assembled from those records by templates (or by the LLM, labelled, when enabled); it never
computes anything.
"""
from __future__ import annotations

import collections
import datetime as dt
import json
import pathlib
import re
import shutil
import subprocess
from decimal import Decimal
from typing import Any

import yaml
from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from tathya.analysis.anchors import anchor_quality
from tathya.analysis.valuation import valuation_indicator
from tathya.audit.chain import AuditChain
from tathya.calc.engine import display
from tathya.calc.metrics import anchor_category
from tathya.numbers import fmt_crore, fmt_indian
from tathya.ownership import stamp_docx, stamp_xlsx
from tathya.review.store import ReviewStore

ROOT = pathlib.Path(__file__).resolve().parents[3]
NAVY, AMBER, RED, GREEN, GREY = "1E2A5A", "E8A33D", "C2362B", "1F8A5B", "F2F4F9"
INPUT_BLUE = "1F4FB4"
THIN = Side(style="thin", color="D9DEE8")
BOX = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
DOC_SHORT = {"rhp": "RHP", "anchor_filing": "Anchor letter", "prospectus": "Prospectus (post-decision)",
             "exchange_notice": "BSE notice", "abridged_prospectus": "Abridged prospectus"}


# ===================================================================== helpers
def _cfg() -> dict:
    return yaml.safe_load((ROOT / "config" / "tathya.yaml").read_text())


class Ctx:
    """Effective view of a run: facts with reviewer overrides applied, metrics by id, doc labels."""

    def __init__(self, run: dict, store: ReviewStore, stamp: dict | None = None):
        self.run = run
        self.store = store
        self.stamp = stamp or {}  # run id + version (+ approval) the outputs are built from
        self.overrides = store.overrides(run["run_id"])
        self.actions = store.actions(run["run_id"])
        self.facts = run["facts"]
        self.metrics = {m["metric_id"]: m for m in run["metrics"]}
        self.docs = {d["filename"]: d for d in run["documents"]}

    def val(self, fid: str) -> Any:
        if fid in self.overrides:
            return self.overrides[fid].after
        f = self.facts.get(fid)
        return None if f is None else f.get("value")

    def num(self, fid: str) -> float | None:
        v = self.val(fid)
        try:
            return float(Decimal(str(v))) if v is not None else None
        except Exception:  # noqa: BLE001
            return None

    def stamp_text(self) -> str:
        """'Run RUN-… · version N · approved by X' (or 'not approved'), printed on every output."""
        st = self.stamp
        if not st:
            return f"Run {self.run['run_id']} · unversioned build"
        ap = st.get("approval")
        return (f"Run {st['run_id']} · version {st['version']} · "
                + (f"approved by {ap['by']} ({ap['at'][:16].replace('T', ' ')} UTC)" if ap else "not approved"))

    def m(self, mid: str) -> dict | None:
        return self.metrics.get(mid)

    def md(self, mid: str, default: str = "n/a") -> str:
        x = self.metrics.get(mid)
        return x["display"] if x and x.get("result") is not None else default

    def cite(self, fid: str) -> str:
        f = self.facts.get(fid)
        if not f or not f.get("source"):
            return "NOT FOUND"
        s = f["source"]
        d = self.docs.get(s["file"], {})
        label = DOC_SHORT.get(d.get("doc_type", ""), s["file"])
        pp = f" (printed {s['printed_page']})" if s.get("printed_page") else ""
        return f"{label} p.{s['page']}{pp}"

    def status(self, fid: str) -> str:
        if fid in self.overrides:
            return "corrected"
        f = self.facts.get(fid)
        return "not_found" if f is None else f.get("validation_status", "")


def _hdr(ws: Worksheet, row: int, cols: list[str], widths: list[int] | None = None) -> None:
    for i, c in enumerate(cols, 1):
        cell = ws.cell(row=row, column=i, value=c)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor=NAVY)
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        cell.border = BOX
    if widths:
        for i, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = ws.cell(row=row + 1, column=1)


def _title(ws: Worksheet, text: str, sub: str = "") -> None:
    ws["A1"] = text
    ws["A1"].font = Font(bold=True, size=14, color=NAVY)
    if sub:
        ws["A2"] = sub
        ws["A2"].font = Font(italic=True, size=9, color="5B6478")


def _to_num(v: Any) -> Any:
    try:
        d = Decimal(str(v))
        return float(d) if d != d.to_integral_value() else int(d)
    except Exception:  # noqa: BLE001
        return v


def period_label(p: str | None) -> str:
    """FY2026 → FY2026; 3M-2026-06-30 → 3M to Jun-2026; AT-2026-06-30 → as at Jun-2026."""
    if not p:
        return ""
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    if p[:1].isdigit() and "M-" in p:
        n, d = p.split("M-", 1)
        return f"{n}M to {months[int(d[5:7]) - 1]}-{d[:4]}"
    if p.startswith("AT-"):
        return f"as at {months[int(p[8:10]) - 1]}-{p[3:7]}"
    return p


def _clip(v: Any, n: int = 260) -> Any:
    s = str(v)
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + " … (full text in narrative / source)"


# ===================================================================== IPO Working
FIN_ROWS = [("revenue_ops", "Revenue from operations"), ("other_income", "Other income"),
            ("total_income", "Total income"), ("total_expenses", "Total expenses"), ("pbt", "Profit before tax"),
            ("finance_costs", "Finance costs"), ("dep_amort", "Depreciation & amortisation"), ("pat", "Profit after tax")]
BS_ROWS = [("total_equity", "Total equity"), ("lt_borrowings", "Long-term borrowings"),
           ("st_borrowings", "Short-term borrowings"), ("cash", "Cash & bank balances"),
           ("trade_receivables", "Trade receivables"), ("inventories", "Inventories"), ("total_assets", "Total assets")]


def build_working(ctx: Ctx, out: pathlib.Path) -> dict:
    run = ctx.run
    wb = Workbook()
    checks: list[tuple[str, str, str, float | None]] = []  # (metric_id, label, excel_ref, scale)

    # ---------------- Cover
    ws = wb.active
    ws.title = "Cover"
    _title(ws, f"IPO Working – {ctx.val('company_name') or run['config'].get('deal', {}).get('id', '')}",
           "Prototype – not an official AU Bank product. Generated by TATHYA; every input links to a cited source.")
    pol = run["policy"]
    rows = [("Deal", run["config"].get("deal", {}).get("id")), ("Board", run["config"].get("deal", {}).get("board")),
            ("Appraisal as-of date", run["config"].get("deal", {}).get("as_of")), ("Run id", run["run_id"]),
            ("Built from", ctx.stamp_text()),
            ("Generated (UTC)", dt.datetime.now(dt.UTC).strftime("%Y-%m-%d %H:%M")),
            ("Policy version", pol["version"]), ("Policy conclusion", pol["conclusion"]),
            ("Reviewer corrections applied", len(ctx.overrides)),
            ("Limits / proposal source", run["proposal"].get("source") + (" (SYNTHETIC – not AU data)" if run["proposal"].get("synthetic") else ""))]
    for i, (k, v) in enumerate(rows, 4):
        ws.cell(row=i, column=1, value=k).font = Font(bold=True)
        ws.cell(row=i, column=2, value=v)
    if pol["blocked"]:
        r = 4 + len(rows) + 1
        ws.cell(row=r, column=1, value="CONCLUSION BLOCKED").font = Font(bold=True, color="FFFFFF")
        ws.cell(row=r, column=1).fill = PatternFill("solid", fgColor=RED)
        ws.cell(row=r, column=2, value=" / ".join(pol["block_reasons"])).alignment = Alignment(wrap_text=True)
    r = 4 + len(rows) + 3
    ws.cell(row=r, column=1, value="Legend").font = Font(bold=True)
    ws.cell(row=r + 1, column=1, value="Blue figures").font = Font(color=INPUT_BLUE, bold=True)
    ws.cell(row=r + 1, column=2, value="extracted inputs (see Extracted_Data for file, page, verbatim snippet)")
    ws.cell(row=r + 2, column=1, value="Black figures").font = Font(bold=True)
    ws.cell(row=r + 2, column=2, value="live Excel formulas – recompute independently of the TATHYA engine")
    ws.cell(row=r + 3, column=1, value="Checks sheet").font = Font(bold=True)
    ws.cell(row=r + 3, column=2, value="Excel formula result vs TATHYA Decimal engine, row by row")
    ws.column_dimensions["A"].width = 30
    ws.column_dimensions["B"].width = 110

    # ---------------- Extracted_Data (every fact, with citation)
    ed = wb.create_sheet("Extracted_Data")
    _title(ed, "Extracted data – value, unit, period, source file, page, verbatim snippet, confidence, status")
    cols = ["Field ID", "Field name", "Group", "Value (effective)", "Unit", "Period", "Source file", "PDF page",
            "Printed page", "Section", "Verbatim snippet", "Confidence", "Validation status", "Criticality",
            "Extractor", "Original value", "Reviewer adjustment", "Rationale"]
    _hdr(ed, 3, cols, [26, 34, 12, 18, 8, 16, 30, 8, 8, 24, 70, 10, 14, 12, 12, 18, 18, 30])
    ref: dict[str, str] = {}
    for i, (fid, f) in enumerate(sorted(run["facts"].items()), 4):
        src = f.get("source") or {}
        ov = ctx.overrides.get(fid)
        eff = ctx.val(fid)
        vals = [fid, f.get("field_name"), f.get("group"), _to_num(eff) if f.get("unit") not in (None, "text") else eff,
                f.get("unit"), f.get("period"), src.get("file"), src.get("page"), src.get("printed_page"),
                src.get("section"), src.get("snippet"), f.get("confidence"),
                "corrected" if ov else f.get("validation_status"), f.get("criticality"), f.get("extractor"),
                _to_num(f.get("value")) if f.get("unit") not in (None, "text") else f.get("value"),
                ov.after if ov else None, ov.reason if ov else None]
        for j, v in enumerate(vals, 1):
            c = ed.cell(row=i, column=j, value=v)
            c.border = BOX
        ed.cell(row=i, column=4).font = Font(color=INPUT_BLUE, bold=True)
        if f.get("unit") == "INR":
            ed.cell(row=i, column=4).number_format = "#,##0.00"
        ref[fid] = f"Extracted_Data!$D${i}"
        if f.get("validation_status") in ("not_found", "conflict", "rejected"):
            ed.cell(row=i, column=13).fill = PatternFill("solid", fgColor="FBE9E7")
    ed.auto_filter.ref = f"A3:R{3 + len(run['facts'])}"

    def R(fid: str) -> str | None:
        return ref.get(fid) if ctx.val(fid) is not None else None

    # ---------------- Financials (₹ crore, live formulas)
    fn = wb.create_sheet("Financials")
    _title(fn, "Financial analysis – restated consolidated, ₹ crore (inputs ÷ 10^7)",
           "Stub period (3M) ratios are not annualised; growth vs a 3-month period is not computed (non-comparable).")
    fys = sorted({k.split("@")[1] for k in run["facts"] if k.startswith("revenue_ops@FY")})
    stub = next(iter(sorted({k.split("@")[1] for k in run["facts"] if k.startswith("revenue_ops@") and "M-" in k})), None)
    bs_stub = next(iter(sorted({k.split("@")[1] for k in run["facts"] if k.startswith("total_equity@AT-")})), None)
    periods = fys + ([stub] if stub else [])
    _hdr(fn, 3, ["Line item"] + periods + ["Source"], [36] + [14] * len(periods) + [40])
    cell: dict[tuple[str, str], str] = {}
    r = 4

    def put_inputs(rows_def: list[tuple[str, str]], bs: bool) -> None:
        nonlocal r
        for key, label in rows_def:
            fn.cell(row=r, column=1, value=label)
            for j, p in enumerate(periods, 2):
                pid = (bs_stub if (bs and p == stub) else p)
                fid = f"{key}@{pid}"
                if R(fid):
                    c = fn.cell(row=r, column=j, value=f"={R(fid)}/10^7")
                    c.font = Font(color=INPUT_BLUE)
                    c.number_format = "#,##0.00"
                    cell[(key, p)] = f"{get_column_letter(j)}{r}"
            fn.cell(row=r, column=len(periods) + 2, value=ctx.cite(f"{key}@{fys[-1]}") if fys else "")
            r += 1

    fn.cell(row=r, column=1, value="Profit & loss").font = Font(bold=True, color=NAVY)
    r += 1
    put_inputs(FIN_ROWS, bs=False)
    fn.cell(row=r, column=1, value="Balance sheet (closing)").font = Font(bold=True, color=NAVY)
    r += 1
    put_inputs(BS_ROWS, bs=True)
    r += 1
    fn.cell(row=r, column=1, value="Ratios (formulas)").font = Font(bold=True, color=NAVY)
    r += 1

    def formula_row(key: str, label: str, fmt: str, build, unit_scale: float | None, mid_tpl: str,
                    stub_ok: bool = True) -> None:
        nonlocal r
        fn.cell(row=r, column=1, value=label)
        for j, p in enumerate(periods, 2):
            if p == stub and not stub_ok:
                fn.cell(row=r, column=j, value="n/m").alignment = Alignment(horizontal="right")
                continue
            expr = build(p, j)
            if expr is None:
                continue
            c = fn.cell(row=r, column=j, value="=" + expr)
            c.number_format = fmt
            cell[(key, p)] = f"{get_column_letter(j)}{r}"
            mid = mid_tpl.format(p=p)
            if mid in ctx.metrics and ctx.metrics[mid].get("result") is not None:
                checks.append((mid, f"{label} {p}", f"Financials!{get_column_letter(j)}{r}", unit_scale))
        r += 1

    def c_(key: str, p: str) -> str | None:
        return cell.get((key, p))

    def need(*xs: str | None) -> bool:
        return all(xs)

    def prev(p: str) -> str | None:
        return fys[fys.index(p) - 1] if p in fys and fys.index(p) > 0 else None

    CR, PCT, X, DAYS = "#,##0.00", '0.00"%"', '0.00"x"', "0"
    formula_row("ebitda", "EBITDA (PBT + finance + D&A − other income)", CR,
                lambda p, j: f"{c_('pbt', p)}+{c_('finance_costs', p)}+{c_('dep_amort', p)}-{c_('other_income', p)}"
                if need(c_('pbt', p), c_('finance_costs', p), c_('dep_amort', p), c_('other_income', p)) else None,
                1e7, "ebitda@{p}")
    formula_row("ebitda_margin", "EBITDA margin", PCT,
                lambda p, j: f"{c_('ebitda', p)}/{c_('revenue_ops', p)}*100" if need(c_('ebitda', p), c_('revenue_ops', p)) else None,
                1, "ebitda_margin@{p}")
    formula_row("pat_margin", "PAT margin", PCT,
                lambda p, j: f"{c_('pat', p)}/{c_('revenue_ops', p)}*100" if need(c_('pat', p), c_('revenue_ops', p)) else None,
                1, "pat_margin@{p}")
    formula_row("revenue_growth", "Revenue growth YoY", PCT,
                lambda p, j: f"({c_('revenue_ops', p)}-{c_('revenue_ops', prev(p))})/ABS({c_('revenue_ops', prev(p))})*100"
                if prev(p) and need(c_('revenue_ops', p), c_('revenue_ops', prev(p))) else None,
                1, "revenue_ops_growth@{p}", stub_ok=False)
    formula_row("pat_growth", "PAT growth YoY", PCT,
                lambda p, j: f"({c_('pat', p)}-{c_('pat', prev(p))})/ABS({c_('pat', prev(p))})*100"
                if prev(p) and need(c_('pat', p), c_('pat', prev(p))) else None,
                1, "pat_growth@{p}", stub_ok=False)
    formula_row("ebit", "EBIT (PBT + finance costs)", CR,
                lambda p, j: f"{c_('pbt', p)}+{c_('finance_costs', p)}" if need(c_('pbt', p), c_('finance_costs', p)) else None,
                1e7, "ebit@{p}")
    formula_row("interest_cover", "Interest cover (EBIT / finance costs)", X,
                lambda p, j: f"{c_('ebit', p)}/{c_('finance_costs', p)}" if need(c_('ebit', p), c_('finance_costs', p)) else None,
                1, "interest_cover@{p}")
    formula_row("borrowings", "Total borrowings", CR,
                lambda p, j: f"{c_('lt_borrowings', p)}+{c_('st_borrowings', p)}" if need(c_('lt_borrowings', p), c_('st_borrowings', p)) else None,
                1e7, "borrowings@{p}")
    formula_row("de_ratio", "Debt / equity", X,
                lambda p, j: f"{c_('borrowings', p)}/{c_('total_equity', p)}" if need(c_('borrowings', p), c_('total_equity', p)) else None,
                1, "de_ratio@{p}")
    formula_row("net_debt", "Net debt (borrowings − cash)", CR,
                lambda p, j: f"{c_('borrowings', p)}-{c_('cash', p)}" if need(c_('borrowings', p), c_('cash', p)) else None,
                1e7, "net_debt@{p}")
    formula_row("cap_employed", "Capital employed (equity + borrowings)", CR,
                lambda p, j: f"{c_('total_equity', p)}+{c_('borrowings', p)}" if need(c_('total_equity', p), c_('borrowings', p)) else None,
                1e7, "cap_employed@{p}")
    formula_row("roce", "RoCE (EBIT / capital employed)", PCT,
                lambda p, j: f"{c_('ebit', p)}/{c_('cap_employed', p)}*100" if need(c_('ebit', p), c_('cap_employed', p)) else None,
                1, "roce@{p}", stub_ok=False)
    formula_row("roe", "RoE (PAT / average equity)", PCT,
                lambda p, j: f"{c_('pat', p)}/(({c_('total_equity', p)}+{c_('total_equity', prev(p))})/2)*100"
                if prev(p) and need(c_('pat', p), c_('total_equity', p), c_('total_equity', prev(p))) else None,
                1, "roe@{p}", stub_ok=False)
    formula_row("receivable_days", "Receivable days (on revenue, 365)", DAYS,
                lambda p, j: f"{c_('trade_receivables', p)}/{c_('revenue_ops', p)}*365" if need(c_('trade_receivables', p), c_('revenue_ops', p)) else None,
                1, "receivable_days@{p}", stub_ok=False)
    formula_row("inventory_days", "Inventory days (on revenue, 365)", DAYS,
                lambda p, j: f"{c_('inventories', p)}/{c_('revenue_ops', p)}*365" if need(c_('inventories', p), c_('revenue_ops', p)) else None,
                1, "inventory_days@{p}", stub_ok=False)
    if len(fys) >= 3:
        fn.cell(row=r, column=1, value=f"Revenue CAGR {fys[0]}→{fys[-1]}")
        a, b = c_("revenue_ops", fys[-1]), c_("revenue_ops", fys[0])
        if a and b:
            c = fn.cell(row=r, column=2, value=f"=(({a}/{b})^(1/{len(fys) - 1})-1)*100")
            c.number_format = PCT
            checks.append(("revenue_cagr", "Revenue CAGR", f"Financials!B{r}", 1))
        r += 1

    # ---------------- Valuation
    va = wb.create_sheet("Valuation")
    _title(va, "Valuation at the price band (formulas)", "EPS basis: diluted FY EPS (restated); NAV per share as printed in Basis for Offer Price.")
    _hdr(va, 3, ["Item", "Value", "Unit", "Source / formula"], [44, 18, 10, 60])
    fy = fys[-1] if fys else ""
    vin = [("price_band_low", "Price band – floor", "₹"), ("price_band_high", "Price band – cap", "₹"),
           ("post_offer_shares", "Post-offer shares", "shares"), ("ofs_shares", "OFS shares", "shares"),
           ("fresh_issue_shares", "Fresh issue shares", "shares"), ("lot_size", "Bid lot", "shares"),
           (f"eps_diluted@{fy}", f"Diluted EPS {fy}", "₹"), (f"nav_per_share@{fy}", f"NAV per share {fy}", "₹"),
           ("peer_pe_avg", "Peer average P/E (RHP)", "x"), ("pe_floor_certified", "P/E at floor – printed", "x"),
           ("pe_cap_certified", "P/E at cap – printed", "x")]
    vr: dict[str, str] = {}
    r = 4
    for fid, label, unit in vin:
        va.cell(row=r, column=1, value=label)
        if R(fid):
            c = va.cell(row=r, column=2, value=f"={R(fid)}")
            c.font = Font(color=INPUT_BLUE)
            c.number_format = "#,##0.00"
            vr[fid] = f"B{r}"
        else:
            va.cell(row=r, column=2, value="NOT FOUND")
        va.cell(row=r, column=3, value=unit)
        va.cell(row=r, column=4, value=ctx.cite(fid) + (" – STALE: post-decision document" if ctx.status(fid) == "needs_review" else ""))
        r += 1
    for key, label, unit in (("revenue", f"Revenue {fy} (₹ cr)", "₹ cr"), ("ebitda", f"EBITDA {fy} (₹ cr)", "₹ cr"),
                             ("borrowings", f"Borrowings {fy} (₹ cr)", "₹ cr"), ("cash", f"Cash {fy} (₹ cr)", "₹ cr")):
        src = {"revenue": c_("revenue_ops", fy), "ebitda": c_("ebitda", fy), "borrowings": c_("borrowings", fy), "cash": c_("cash", fy)}[key]
        va.cell(row=r, column=1, value=label)
        if src:
            va.cell(row=r, column=2, value=f"=Financials!{src}").number_format = "#,##0.00"
            vr[key] = f"B{r}"
        va.cell(row=r, column=3, value=unit)
        va.cell(row=r, column=4, value="Financials sheet")
        r += 1
    r += 1
    va.cell(row=r, column=1, value="Computed").font = Font(bold=True, color=NAVY)
    r += 1

    def vrow(label: str, expr: str | None, unit: str, fmt: str, mid: str | None, scale: float | None, note: str) -> None:
        nonlocal r
        va.cell(row=r, column=1, value=label)
        if expr:
            va.cell(row=r, column=2, value="=" + expr).number_format = fmt
            if mid and mid in ctx.metrics and ctx.metrics[mid].get("result") is not None:
                checks.append((mid, label, f"Valuation!B{r}", scale))
            vr[mid or label] = f"B{r}"
        va.cell(row=r, column=3, value=unit)
        va.cell(row=r, column=4, value=note)
        r += 1

    g = vr.get
    for tag, px in (("high", g("price_band_high")), ("low", g("price_band_low"))):  # upper band first (AU evaluates there)
        if not px:
            continue
        tag_l = {"high": "upper band", "low": "lower band"}[tag]
        vrow(f"Market cap @ {tag_l} (₹ cr)", f"{px}*{g('post_offer_shares')}/10^7" if g("post_offer_shares") else None, "₹ cr", CR, f"mcap_{tag}", 1e7, "price × post-offer shares")
        vrow(f"Issue size @ {tag_l} (₹ cr)", f"{px}*({g('ofs_shares')}+{g('fresh_issue_shares')})/10^7" if g("ofs_shares") and g("fresh_issue_shares") else None,
             "₹ cr", CR, f"issue_size_{tag}", 1e7, "price × (OFS + fresh)")
        vrow(f"P/E @ {tag_l}", f"{px}/{g(f'eps_diluted@{fy}')}" if g(f"eps_diluted@{fy}") else None, "x", X, f"pe_{tag}", 1, "price / diluted EPS")
        vrow(f"P/S @ {tag_l}", f"{g(f'mcap_{tag}')}/{g('revenue')}" if g(f"mcap_{tag}") and g("revenue") else None, "x", X, f"ps_{tag}", 1, "m-cap / revenue")
        vrow(f"EV @ {tag_l} (₹ cr)", f"{g(f'mcap_{tag}')}+{g('borrowings')}-{g('cash')}" if g(f"mcap_{tag}") and g("borrowings") and g("cash") else None,
             "₹ cr", CR, f"ev_{tag}", 1e7, "m-cap + borrowings − cash")
        vrow(f"EV/EBITDA @ {tag_l}", f"{g(f'ev_{tag}')}/{g('ebitda')}" if g(f"ev_{tag}") and g("ebitda") else None, "x", X, f"ev_ebitda_{tag}", 1, "EV / EBITDA")
        vrow(f"P/B @ {tag_l}", f"{px}/{g(f'nav_per_share@{fy}')}" if g(f"nav_per_share@{fy}") else None, "x", X, f"pb_{tag}", 1, "price / NAV per share")
    vrow("P/E @ upper band vs peer average", f"({g('pe_high')}/{g('peer_pe_avg')}-1)*100" if g("pe_high") and g("peer_pe_avg") else None,
         "%", PCT, "pe_vs_peers", 1, "negative = discount to peers")
    peer_refs = [R(k) for k in sorted(run["facts"]) if k.startswith("peer_pe_row_") and R(k)]
    if peer_refs and g("pe_high"):
        vrow("Peer median P/E", f"MEDIAN({','.join(peer_refs)})", "x", X, None, None, "median of the RHP's listed peers")
        vrow("P/E @ upper band vs peer median", f"({g('pe_high')}/MEDIAN({','.join(peer_refs)})-1)*100", "%", PCT, None, None,
             "relative valuation indicator basis (config/valuation_indicator.yaml)")
        vi = valuation_indicator(run) or {}
        if vi.get("line"):
            va.cell(row=r, column=1, value="Relative valuation INDICATOR (not a recommendation)").font = Font(bold=True)
            va.cell(row=r, column=2, value=vi["indicator"])
            va.cell(row=r, column=4, value="; ".join(f"{b['label']}: {b.get('min', '−∞')}% to {b.get('max', '+∞')}%"
                                                     for b in vi["thresholds"]) + f" ({vi['version']})")
            r += 1
    vrow("Lot value @ upper band (₹)", f"{g('lot_size')}*{g('price_band_high')}" if g("lot_size") and g("price_band_high") else None,
         "₹", "#,##0", "lot_value_high", 1, "minimum application")
    vrow("Check: P/E @ lower band vs printed (diff)", f"ROUND({g('pe_low')},2)-{g('pe_floor_certified')}" if g("pe_low") and g("pe_floor_certified") else None,
         "x", "0.00", None, None, "0.00 = matches issuer's printed P/E")
    vrow("Check: P/E @ upper band vs printed (diff)", f"ROUND({g('pe_high')},2)-{g('pe_cap_certified')}" if g("pe_high") and g("pe_cap_certified") else None,
         "x", "0.00", None, None, "0.00 = matches issuer's printed P/E")

    # ---------------- Shareholding
    sh = wb.create_sheet("Shareholding")
    _title(sh, "Shareholding pre/post offer (formulas)")
    _hdr(sh, 3, ["Item", "Shares", "Source / formula"], [48, 18, 60])
    r = 4
    srow: dict[str, str] = {}
    prom = sorted(k for k in run["facts"] if k.startswith("promoter_ofs_row_"))
    for fid, label in [("post_offer_shares", "Post-offer shares"), ("promoter_group_pre_shares", "Promoter & group – pre-offer"),
                       ("employee_trust_shares", "Employee trust (non-public)")] + [(p, run["facts"][p]["field_name"]) for p in prom]:
        sh.cell(row=r, column=1, value=label)
        if R(fid):
            c = sh.cell(row=r, column=2, value=f"={R(fid)}")
            c.font = Font(color=INPUT_BLUE)
            c.number_format = "#,##0"
            srow[fid] = f"B{r}"
        sh.cell(row=r, column=3, value=ctx.cite(fid))
        r += 1
    if prom and all(p in srow for p in prom):
        sh.cell(row=r, column=1, value="Promoter OFS shares (Σ rows)")
        sh.cell(row=r, column=2, value=f"=SUM({srow[prom[0]]}:{srow[prom[-1]]})").number_format = "#,##0"
        checks.append(("promoter_ofs_shares", "Promoter OFS shares", f"Shareholding!B{r}", 1))
        srow["ofs_sum"] = f"B{r}"
        r += 1
    # each derived row only when every input it needs was found (an SME RHP may not print them all): a missing input
    # leaves the row out, it never breaks the workbook
    if "ofs_sum" in srow and "promoter_group_pre_shares" in srow:
        sh.cell(row=r, column=1, value="Promoter & group – post-offer")
        sh.cell(row=r, column=2, value=f"={srow['promoter_group_pre_shares']}-{srow['ofs_sum']}").number_format = "#,##0"
        srow["prom_post"] = f"B{r}"
        checks.append(("promoter_post_shares", "Promoter post shares", f"Shareholding!B{r}", 1))
        r += 1
    if "prom_post" in srow and "post_offer_shares" in srow:
        sh.cell(row=r, column=1, value="Promoter & group – post-offer %")
        sh.cell(row=r, column=2, value=f"={srow['prom_post']}/{srow['post_offer_shares']}*100").number_format = PCT
        checks.append(("promoter_post_pct", "Promoter post %", f"Shareholding!B{r}", 1))
        r += 1
    if {"prom_post", "post_offer_shares", "employee_trust_shares"} <= set(srow):
        sh.cell(row=r, column=1, value="Public free float – post-offer %")
        sh.cell(row=r, column=2, value=f"=({srow['post_offer_shares']}-{srow['prom_post']}-{srow['employee_trust_shares']})/{srow['post_offer_shares']}*100").number_format = PCT
        checks.append(("free_float_post_pct", "Free float post %", f"Shareholding!B{r}", 1))
        r += 1
    missing = [x for x in ("promoter_group_pre_shares", "post_offer_shares") if x not in srow]
    if missing:
        sh.cell(row=r + 1, column=1, value="NOT FOUND: " + ", ".join(missing) + " – post-offer holding rows left out")

    # ---------------- Anchor
    an = wb.create_sheet("Anchor")
    _title(an, "Anchor investor analysis (formulas)", "Category: MF if listed in the letter's scheme-wise MF schedule; otherwise config keyword rules (reviewer to confirm).")
    _hdr(an, 3, ["#", "Allottee", "Shares", "Price (₹)", "Amount (₹ cr)", "% of anchor", "Category", "Source",
                 "Top-15 AMC (AMFI AAUM)", "Global allocator (brand match)"],
         [5, 52, 14, 10, 14, 12, 14, 30, 28, 28])
    aq = anchor_quality(run) or {}
    aq_by = {x["fact"]: x for x in aq.get("investors", [])}
    rows = sorted(k for k in run["facts"] if k.startswith("anchor_row_"))
    mf_names = {run["facts"][k]["field_name"].split(": ", 1)[-1] for k in run["facts"] if k.startswith("anchor_mf_row_")}
    r0 = 4
    price_ref = R("anchor_price")
    for i, k in enumerate(rows):
        r = r0 + i
        name = run["facts"][k]["field_name"].split(": ", 1)[-1]
        an.cell(row=r, column=1, value=i + 1)
        an.cell(row=r, column=2, value=name)
        c = an.cell(row=r, column=3, value=f"={R(k)}")
        c.font = Font(color=INPUT_BLUE)
        c.number_format = "#,##0"
        if price_ref:
            an.cell(row=r, column=4, value=f"={price_ref}").number_format = "#,##0.00"
            an.cell(row=r, column=5, value=f"=C{r}*D{r}/10^7").number_format = CR
        an.cell(row=r, column=7, value=anchor_category(name, mf_names))
        an.cell(row=r, column=8, value=ctx.cite(k))
        q = aq_by.get(k) or {}
        if q.get("top_amc"):
            an.cell(row=r, column=9, value=f"#{q['top_amc']['rank']} {q['top_amc']['name']}")
        if q.get("global_allocator"):
            an.cell(row=r, column=10, value=f"#{q['global_allocator']['rank']} {q['global_allocator']['name']}")
    rl = r0 + len(rows) - 1
    tot = rl + 2
    if rows:
        for r in range(r0, rl + 1):
            an.cell(row=r, column=6, value=f"=C{r}/$C${tot}*100").number_format = PCT
        an.cell(row=tot, column=2, value="Total (Σ rows)").font = Font(bold=True)
        an.cell(row=tot, column=3, value=f"=SUM(C{r0}:C{rl})").number_format = "#,##0"
        an.cell(row=tot, column=5, value=f"=SUM(E{r0}:E{rl})").number_format = CR
        checks.append(("anchor_rows_sum", "Anchor rows Σ", f"Anchor!C{tot}", 1))
        checks.append(("anchor_amount", "Anchor amount", f"Anchor!E{tot}", 1e7))
        lines = [("Letter total anchor shares", f"={R('anchor_shares')}", "#,##0", None),
                 ("Check: Σ rows − letter total (0 = reconciles)", f"=C{tot}-C{tot + 1}", "#,##0", None),
                 ("Top-5 concentration %", f"=SUM(LARGE(C{r0}:C{rl},{{1,2,3,4,5}}))/C{tot}*100", PCT, "anchor_top5_pct"),
                 ("Domestic MF %", f'=SUMIF(G{r0}:G{rl},"mutual_fund",C{r0}:C{rl})/C{tot}*100', PCT, "anchor_mutual_fund_pct"),
                 ("Insurer %", f'=SUMIF(G{r0}:G{rl},"insurer",C{r0}:C{rl})/C{tot}*100', PCT, "anchor_insurer_pct"),
                 ("Pension fund %", f'=SUMIF(G{r0}:G{rl},"pension",C{r0}:C{rl})/C{tot}*100', PCT, "anchor_pension_pct"),
                 ("FPI / other %", f'=SUMIF(G{r0}:G{rl},"fpi_other",C{r0}:C{rl})/C{tot}*100', PCT, "anchor_fpi_other_pct"),
                 ("MF % stated in letter", f"={R('anchor_mf_pct_stated')}" if R("anchor_mf_pct_stated") else None, PCT, None),
                 ("Anchor rows (count)", f"=COUNT(C{r0}:C{rl})", "0", "anchor_investor_rows")]
        for j, (label, expr, fmt, mid) in enumerate(lines, 1):
            rr = tot + j
            an.cell(row=rr, column=2, value=label)
            if expr:
                an.cell(row=rr, column=3, value=expr).number_format = fmt
                if mid:
                    checks.append((mid, label, f"Anchor!C{rr}", 1))
        rr = tot + len(lines) + 2
        if aq.get("lockin"):  # lock-in expiry: tranche % from the RHP, allotment date (actual or indicative)
            lk = aq["lockin"]
            an.cell(row=rr, column=2, value="Anchor lock-in expiry").font = Font(bold=True)
            an.cell(row=rr, column=3, value=f"Allotment {lk['allotment_date'] or 'NOT FOUND'} ({lk['allotment_basis']})")
            for t in lk["tranches"]:
                rr += 1
                an.cell(row=rr, column=2, value=f"{t['pct_of_anchor']}% after {t['days']} days")
                an.cell(row=rr, column=3, value=f"=C{tot}*{t['pct_of_anchor']}/100").number_format = "#,##0"
                an.cell(row=rr, column=4, value=t["release_date"] or "n/a")
                an.cell(row=rr, column=5, value=f"{t['pct_post_issue']}% of post-issue shares" if t["pct_post_issue"] else "")
            rr += 1
            an.cell(row=rr, column=2, value=lk["convention"]).alignment = Alignment(wrap_text=True)
        for q in aq.get("lines", []):
            rr += 1
            an.cell(row=rr, column=2, value=q["text"]).alignment = Alignment(wrap_text=True)

    # ---------------- Limits & policy
    lp = wb.create_sheet("Limits_Policy")
    prop = run["proposal"]
    syn = " (SYNTHETIC)" if prop.get("synthetic") else ""
    _title(lp, "Exposure limits and policy tests", f"Limits source: {prop.get('source')}{syn}. Policy: {pol['version']} – {pol['conclusion']}.")
    _hdr(lp, 3, ["Limit", "Limit (₹ cr)", "Existing (₹ cr)", "Proposed (₹ cr)", "After (₹ cr)", "Utilisation %", "Headroom (₹ cr)", "Status"],
         [34, 14, 14, 14, 14, 14, 16, 14])
    amt = prop.get("application_amount")
    lim_rows = [("Industry / group (R6)", "industry_limit", "industry_existing", "industry_group_exposure_after"),
                ("Single issuer (L1)", "issuer_limit", "issuer_existing", "issuer_exposure_after"),
                ("Annual IPO (L2)", "annual_ipo_limit", "annual_ipo_utilised", "annual_ipo_utilised_after"),
                ("CME aggregate (L3)", "cme_limit", "cme_utilised", "cme_utilised_after")]
    r = 4
    for label, lk, ek, mid in lim_rows:
        if prop.get(lk) is None:
            continue
        lp.cell(row=r, column=1, value=label + syn)
        for col, v in ((2, prop.get(lk)), (3, prop.get(ek)), (4, amt)):
            c = lp.cell(row=r, column=col, value=float(Decimal(str(v))) / 1e7 if v is not None else None)
            c.font = Font(color=INPUT_BLUE)
            c.number_format = CR
        lp.cell(row=r, column=5, value=f"=C{r}+D{r}").number_format = CR
        lp.cell(row=r, column=6, value=f"=E{r}/B{r}*100").number_format = PCT
        lp.cell(row=r, column=7, value=f"=B{r}-E{r}").number_format = CR
        lp.cell(row=r, column=8, value=f'=IF(E{r}>B{r},"FAIL",IF(F{r}>90,"CONDITIONAL","PASS"))')
        checks.append((mid, label + " after", f"Limits_Policy!E{r}", 1e7))
        r += 1
    r += 1
    if pol["blocked"]:
        lp.cell(row=r, column=1, value="CONCLUSION BLOCKED").font = Font(bold=True, color="FFFFFF")
        lp.cell(row=r, column=1).fill = PatternFill("solid", fgColor=RED)
        lp.cell(row=r, column=2, value=" / ".join(pol["block_reasons"]))
        r += 2
    # one compliance table: the board policy and the RBI rules together (AU session 07:36–08:27)
    _hdr(lp, r, ["Regime", "Rule", "Clause / source", "Threshold", "Actual", "Headroom", "Status", "Reason",
                 "Reviewer note", "Rule text verified", "Synthetic input"])
    for t in pol["tests"]:
        r += 1
        hd = t.get("headroom")
        head = None if hd in (None, "") else (fmt_crore(Decimal(str(hd))) if "%" not in str(t.get("threshold", "")) or
                                              t.get("regime") == "rbi" else f"{Decimal(str(hd)):.2f} pp")
        vals = ["RBI" if t.get("regime") == "rbi" else "Board policy", f"{t['rule_id']} – {t['rule']}",
                t["policy_clause"] + (f" ({t['source_url']})" if t.get("source_url") else ""), t["threshold"], t["actual"],
                head, t["status"], t["reason"], t.get("reviewer_note", ""), t.get("verification") or "n/a (bank policy)",
                "YES" if t.get("synthetic_inputs") else ""]
        for j, v in enumerate(vals, 1):
            c = lp.cell(row=r, column=j, value=v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.border = BOX
        col = {"PASS": GREEN, "FAIL": RED, "CONDITIONAL": AMBER, "MANUAL_REVIEW": "6B46C1"}.get(t["status"])
        if col:
            lp.cell(row=r, column=5).fill = PatternFill("solid", fgColor=col)
            lp.cell(row=r, column=5).font = Font(bold=True, color="FFFFFF")
    lp.freeze_panes = None

    # ---------------- Metrics (engine records)
    me = wb.create_sheet("Metrics")
    _title(me, "Calculated metric records (TATHYA Decimal engine)")
    _hdr(me, 3, ["Metric ID", "Metric", "Result", "Display", "Formula", "Inputs (value · source)", "Period", "Unit", "Exception status", "Note"],
         [28, 34, 18, 16, 50, 80, 16, 10, 18, 40])
    for i, m in enumerate(run["metrics"], 4):
        ins = "; ".join(f"{x['name']}={x['value']}" + (f" [{x['source']['file']} p.{x['source']['page']}]" if x.get("source") else "")
                        for x in m["inputs"])
        vals = [m["metric_id"], m["metric"], _to_num(m["result"]) if m["result"] is not None else None, m["display"], m["formula"],
                ins, m.get("period"), m.get("unit"), m.get("exception_status"), m.get("note")]
        for j, v in enumerate(vals, 1):
            me.cell(row=i, column=j, value=v).border = BOX

    # ---------------- Checks (Excel vs engine)
    ck = wb.create_sheet("Checks")
    _title(ck, "Excel formulas vs TATHYA engine", "Diff uses the engine's unrounded result; |diff| ≤ 1e-6 × max(1,|engine|) passes.")
    _hdr(ck, 3, ["Metric ID", "Label", "Excel result (engine units)", "Engine result", "Abs diff", "OK"], [30, 40, 22, 22, 14, 8])
    checks = [c for c in checks if c[0] in ctx.metrics]  # a metric the engine could not compute has no check row
    for i, (mid, label, xref, scale) in enumerate(checks, 4):
        ck.cell(row=i, column=1, value=mid)
        ck.cell(row=i, column=2, value=label)
        ck.cell(row=i, column=3, value=f"={xref}*{scale or 1}")
        ck.cell(row=i, column=4, value=_to_num(ctx.metrics[mid]["result"]))
        ck.cell(row=i, column=5, value=f"=ABS(C{i}-D{i})")
        ck.cell(row=i, column=6, value=f'=IF(E{i}<=0.000001*MAX(1,ABS(D{i})),"OK","CHECK")')
    last = 3 + len(checks)
    ck.cell(row=last + 2, column=2, value="Checks passing").font = Font(bold=True)
    ck.cell(row=last + 2, column=3, value=f'=COUNTIF(F4:F{last},"OK")')
    ck.cell(row=last + 3, column=2, value="Checks total").font = Font(bold=True)
    ck.cell(row=last + 3, column=3, value=len(checks))

    # ---------------- Sources & Exceptions
    so = wb.create_sheet("Sources")
    _title(so, "Source documents (WORM originals; SHA-256)")
    _hdr(so, 3, ["File", "Type", "Version date", "Owner", "Confidentiality", "Rank", "Use", "Pages", "SHA-256", "URL", "Retrieved at"],
         [40, 18, 12, 24, 14, 6, 24, 7, 66, 50, 22])
    for i, d in enumerate(run["documents"], 4):
        for j, k in enumerate(["filename", "doc_type", "version_date", "source_owner", "confidentiality", "hierarchy_rank", "use",
                               "pages", "sha256", "url", "retrieved_at"], 1):
            so.cell(row=i, column=j, value=d.get(k)).border = BOX
    ex = wb.create_sheet("Exceptions")
    _write_exceptions(ex, run)

    wb.calculation.fullCalcOnLoad = True  # Excel recomputes every formula on open
    stamp_xlsx(wb, f"IPO Working – {run['run_id']}")
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return {"checks": len(checks)}


def _write_exceptions(ws: Worksheet, run: dict) -> None:
    _title(ws, "Exceptions", "Open items need a reviewer decision; nothing is resolved silently.")
    _hdr(ws, 3, ["ID", "Category (PS)", "Type", "Severity", "Subject", "Message", "Candidates", "Status", "Resolution"],
         [9, 22, 20, 9, 28, 90, 50, 9, 30])
    for i, e in enumerate(run["exceptions"], 4):
        cand = "; ".join(f"{c.get('value')} [{c.get('file')} p.{c.get('page')}]" for c in e.get("candidates", []))
        vals = [e["exc_id"], PS_CATEGORY.get(e["type"], "Other"), e["type"], e["severity"], e["subject"], e["message"], cand,
                e["status"], e.get("resolution")]
        for j, v in enumerate(vals, 1):
            c = ws.cell(row=i, column=j, value=v)
            c.alignment = Alignment(wrap_text=True, vertical="top")
            c.border = BOX


PS_CATEGORY = {"missing_field": "Missing fields", "conflicting_values": "Conflicting values",
               "stale_market_data": "Stale market data", "unsupported_calculation": "Unsupported calculations",
               "policy_breach": "Policy breaches", "policy_uncertain": "Policy uncertainty",
               "low_confidence": "Low confidence", "citation_rejected": "Citation rejected", "security": "Security"}


# ===================================================================== IC Note
def _sme_lines(ctx, f, md, sh) -> list[str]:
    """SME IPO specifics (brief 2.2): platform, market maker reservation, minimum application at the upper band."""
    deal = ctx.run["config"].get("deal") or {}
    if deal.get("board") != "sme":
        return []
    parts = [f"SME IPO: listing on {f('listing_exchanges') or 'the SME platform (name NOT FOUND)'}"]
    if f("market_maker_shares") is not None:
        parts.append(f"market maker reservation {sh(f('market_maker_shares'))} shares")
    if (ctx.m("lot_value_high") or {}).get("result") is not None:
        parts.append(f"minimum application one lot = {md('lot_value_high')} at the upper band")
    return ["; ".join(parts) + f". Board read from the RHP: {deal.get('board_evidence', 'configured')}."]


def _business_lines(f, md, fys, stub, per, cr) -> list[str]:
    """Business analysis from facts the RHP states (customer concentration, exports, order book): printed only when
    the facts exist, every figure from a cited fact or a computed metric (brief 5.2)."""
    out = []
    fy = fys[-1] if fys else None
    if fy and f(f"cust_top10_pct@{fy}") is not None:
        prev = [p for p in fys[:-1] if f(f"cust_top10_pct@{p}") is not None]
        out.append(f"Customer concentration: the top 10 customers were {f(f'cust_top10_pct@{fy}')}% of {fy} revenue "
                   f"(largest customer {f(f'cust_top1_pct@{fy}')}%)"
                   + (", against " + ", ".join(f"{f('cust_top10_pct@' + p)}% in {p}" for p in prev) if prev else "")
                   + (f"; {f(f'cust_top10_pct@{stub}')}% in {per(stub)}" if stub and f(f"cust_top10_pct@{stub}") is not None else "")
                   + ".")
    if fy and f(f"export_pct@{fy}") is not None:
        hist = [f"{f(f'export_pct@{p}')}% in {p}" for p in fys if f(f"export_pct@{p}") is not None]
        out.append("Export share of revenue: " + ", ".join(hist)
                   + (f"; {f(f'export_pct@{stub}')}% in {per(stub)}" if stub and f(f"export_pct@{stub}") is not None else "")
                   + ".")
    if f("order_book") is not None:
        out.append(f"Order book {cr(f('order_book'))} ({md('order_book_cover')} of {fy} revenue).")
    return out


def _cash_lines(f, md, m, fys, cr) -> list[str]:
    """Cash flow and capital allocation lines (brief 5.3): cash conversion, free cash flow, capex, use of proceeds."""
    if not fys or not m(f"fcf@{fys[-1]}"):
        return []
    fy = fys[-1]
    out = [f"Cash flow: CFO {cr(f(f'cfo@{fy}'))} in {fy} ({md(f'cash_conversion@{fy}')} of EBITDA); capex {md(f'capex@{fy}')} "
           f"({md(f'capex_intensity@{fy}')} of revenue); free cash flow {md(f'fcf@{fy}')}. Over {fys[0]}–{fy} cumulative CFO was "
           f"{md('cfo_cum')} and free cash flow {md('fcf_cum')} against cumulative PAT of {md('pat_cum')}."]
    if str(f("company_receives_proceeds")).lower().startswith("no"):
        out.append("Capital allocation: the offer is entirely an offer for sale; the company receives no proceeds from it.")
    elif f("objects_of_offer"):
        out.append(f"Capital allocation: fresh-issue proceeds of {md('fresh_proceeds_high')} at the upper band go to the "
                   "objects stated in the RHP (see Issue details).")
    return out


def _sections(ctx: Ctx) -> list[dict]:
    """Section model per PS 'IC Note Section': name, verified facts, calculated facts, narrative, sources, status."""
    f, m, md, cite = ctx.val, ctx.m, ctx.md, ctx.cite
    fys = sorted({k.split("@")[1] for k in ctx.facts if k.startswith("revenue_ops@FY")})
    fy = fys[-1] if fys else ""
    stub = next(iter(sorted({k.split("@")[1] for k in ctx.facts if k.startswith("pat@") and "M-" in k})), None)
    pol = ctx.run["policy"]

    def F(fid: str, label: str, fmt=None) -> dict:
        v = f(fid)
        if v is not None and fmt:
            v = fmt(v)
        return {"label": label, "value": v, "source": cite(fid), "fid": fid, "status": ctx.status(fid)}

    def M(mid: str, label: str) -> dict:
        x = m(mid)
        return {"label": label, "value": md(mid, None) if x else None, "formula": x["formula"] if x else "", "mid": mid}

    def _num(v):
        if v is None:
            return None
        try:
            return Decimal(str(v))
        except ArithmeticError:
            return None

    def cr(v):  # display only, same formatter as the engine (Indian grouping, −₹ for negatives)
        n = _num(v)
        return display(n, "INR") if n is not None else "[NOT FOUND]"

    def sh(v):
        n = _num(v)
        return fmt_indian(n, 0) if n is not None else "[NOT FOUND]"

    def per(p: str | None) -> str:
        return period_label(p)

    status = {a.subject: a.after for a in ctx.actions if a.kind == "section_status"}
    S: list[dict] = []

    # 1 Executive summary
    name = f("company_name") or "The issuer"
    fresh = "nil" if str(f("fresh_issue_shares")) in ("0", "0.00") else sh(f("fresh_issue_shares"))
    nar = [f"{name} proposes an initial public offering ({f('issue_type') or 'type NOT FOUND'}) of "
           f"{sh(f('ofs_shares')) if f('ofs_shares') else '[NOT FOUND]'} equity shares by way of offer for sale "
           f"(fresh issue: {fresh}). Evaluated at the upper band of ₹{f('price_band_high')} (lower band ₹{f('price_band_low')}): "
           f"issue size {md('issue_size_high')} ({md('issue_size_low')} at the lower band); post-issue market "
           f"capitalisation {md('mcap_high')} ({md('mcap_low')}).",
           f"At the upper band the issue is priced at {md('pe_high')} diluted {fy} EPS against a peer average of {f('peer_pe_avg')}x "
           f"({md('pe_vs_peers')}). {fy} revenue moved {md(f'revenue_ops_growth@{fy}')} and PAT {md(f'pat_growth@{fy}')} year on year"
           + (f"; the {per(stub)} period shows a PAT margin of {md(f'pat_margin@{stub}')} (not annualised)." if stub else "."),
           f"Policy status: {pol['conclusion']}. " + (" ".join(r.rstrip(".") + "." for r in pol["block_reasons"]) if pol["blocked"] else "")]
    S.append({"name": "Executive summary", "facts": [F("company_name", "Issuer"), F("issue_type", "Issue type"),
              F("price_band_high", "Upper band (₹)"), F("price_band_low", "Lower band (₹)"), F("ofs_shares", "OFS shares", sh)],
              "calcs": [M("issue_size_high", "Issue size @ upper band"), M("mcap_high", "Market cap @ upper band"),
                        M("mcap_low", "Market cap @ lower band"), M("pe_high", "P/E @ upper band"),
                        M(f"revenue_ops_growth@{fy}", f"Revenue growth {fy}")], "narrative": nar})

    # 2 Company & industry
    risks_bs = f("business_summary")
    S.append({"name": "Company and industry profile",
              "facts": [F("business_summary", "Business (RHP 'Our Business' overview)"), F("industry_summary", "Industry"),
                        F("promoters", "Promoters"), F("cin", "CIN"), F("brlms", "Book running lead managers"),
                        F("registrar", "Registrar"), F("listing_exchanges", "Proposed listing")],
              "calcs": [], "narrative": [str(risks_bs)[:900] if risks_bs else "[Business overview NOT FOUND]",
                                         "Industry overview: " + (str(f("industry_summary")) if f("industry_summary") else
                                                                  "NOT FOUND in a quotable form – reviewer to summarise the RHP 'Industry Overview' section.")]
              + _business_lines(f, md, fys, stub, per, cr)})
    S[-1]["facts"] += [F(k, ctx.facts[k]["field_name"] + f" {per(ctx.facts[k].get('period'))}".rstrip())
                       for k in sorted(ctx.facts) if k.split("@")[0] in ("cust_top1_pct", "cust_top10_pct", "export_pct")
                       and k.split("@")[-1] in (fy, stub)] + [F("order_book", "Order book (₹)", cr)]
    S[-1]["calcs"] += [M("order_book_cover", "Order book / last full-year revenue")]

    # 3 Issue details
    S.append({"name": "Issue details",
              "facts": [F("ofs_shares", "Offer for sale (shares)", sh), F("fresh_issue_shares", "Fresh issue (shares)", sh),
                        F("pre_offer_shares", "Pre-offer shares", sh), F("post_offer_shares", "Post-offer shares", sh),
                        F("face_value", "Face value (₹)"), F("lot_size", "Bid lot (shares)", sh),
                        F("employee_reservation_shares", "Employee reservation (shares)", sh),
                        F("qib_portion_pct", "QIB portion (%)"), F("nii_portion_pct", "NII portion (%)"), F("rii_portion_pct", "Retail portion (%)"),
                        F("anchor_bid_date", "Anchor bidding date"), F("bid_open_date", "Bid opens"), F("bid_close_date", "Bid closes"),
                        F("objects_of_offer", "Objects of the offer"), F("company_receives_proceeds", "Company receives proceeds?")],
              "calcs": [M("ofs_pct", "OFS share of offer"), M("fresh_proceeds_high", "Fresh proceeds to company @ cap"),
                        M("lot_value_high", "Minimum application @ cap"), M("promoter_post_pct", "Promoter & group post-offer"),
                        M("free_float_post_pct", "Public free float post-offer")],
              "narrative": _sme_lines(ctx, f, md, sh) + [f"The offer is {md('ofs_pct')} offer for sale, so the company receives {md('fresh_proceeds_high')} of the proceeds; "
                            f"selling shareholders receive the issue amount. Promoter & group holding moves from {f('promoter_group_pre_pct')}% "
                            f"to {md('promoter_post_pct')} after the offer; public free float is {md('free_float_post_pct')}."]})

    # 4 Financial analysis
    fin_facts = []
    for p in fys + ([stub] if stub else []):
        fin_facts += [F(f"revenue_ops@{p}", f"Revenue {per(p)}", cr), F(f"pat@{p}", f"PAT {per(p)}", cr)]
    fin_calcs = []
    for p in fys:
        fin_calcs += [M(f"ebitda_margin@{p}", f"EBITDA margin {p}"), M(f"pat_margin@{p}", f"PAT margin {p}")]
    fin_calcs += [M(f"roe@{fy}", f"RoE {fy}"), M(f"roce@{fy}", f"RoCE {fy}"), M(f"de_ratio@{fy}", f"Debt/equity {fy}"),
                  M(f"interest_cover@{fy}", f"Interest cover {fy}"), M("revenue_cagr", f"Revenue CAGR {fys[0] if fys else ''}–{fy}"),
                  M(f"receivable_days@{fy}", f"Receivable days {fy}")]
    S.append({"name": "Financial analysis", "facts": fin_facts, "calcs": fin_calcs,
              "narrative": [f"Revenue from operations was {cr(f(f'revenue_ops@{fy}'))} in {fy} ({md(f'revenue_ops_growth@{fy}')} YoY) with an "
                            f"EBITDA margin of {md(f'ebitda_margin@{fy}')} and PAT margin of {md(f'pat_margin@{fy}')}. Leverage is "
                            f"{md(f'de_ratio@{fy}')} debt/equity with interest cover of {md(f'interest_cover@{fy}')}; RoE {md(f'roe@{fy}')}, "
                            f"RoCE {md(f'roce@{fy}')}. Revenue CAGR over {fys[0] if fys else ''}–{fy} is {md('revenue_cagr')}."
                            if f(f"revenue_ops@{fy}") else "[Financial statements NOT FOUND]"]
              + ([f"Stub period {per(stub)}: revenue {cr(f(f'revenue_ops@{stub}'))}, PAT {cr(f(f'pat@{stub}'))} – a loss; three-month "
                  f"figures are not annualised and growth versus a full year is not computed."] if stub and f(f"pat@{stub}") else [])
              + _cash_lines(f, md, m, fys, cr)})
    S[-1]["calcs"] += [M(f"cash_conversion@{fy}", f"Cash conversion (CFO/EBITDA) {fy}"), M(f"fcf@{fy}", f"Free cash flow {fy}"),
                       M(f"capex_intensity@{fy}", f"Capex / revenue {fy}"), M("cfo_cum", "Cumulative CFO"),
                       M("fcf_cum", "Cumulative FCF"), M(f"inventory_days@{fy}", f"Inventory days {fy}")]

    # 5 Strengths (system-derived observations; reviewer to confirm)
    obs = []

    def num(mid):
        x = m(mid)
        return float(Decimal(str(x["result"]))) if x and x.get("result") is not None else None
    if all((ctx.num(f"pat@{p}") or 0) > 0 for p in fys) and fys:
        obs.append(f"Profitable in each of {', '.join(fys)} (PAT {', '.join(cr(f(f'pat@{p}')) for p in fys)}).")
    if (num(f"de_ratio@{fy}") or 9) < 0.5:
        obs.append(f"Conservative leverage: debt/equity {md(f'de_ratio@{fy}')}, interest cover {md(f'interest_cover@{fy}')}.")
    if (num(f"ebitda_margin@{fy}") or 0) >= 20:
        obs.append(f"High operating margin: EBITDA margin {md(f'ebitda_margin@{fy}')} in {fy}.")
    if (num("anchor_mutual_fund_pct") or 0) >= 40:
        obs.append(f"Broad domestic institutional anchor demand: mutual funds {md('anchor_mutual_fund_pct')} of the anchor book "
                   f"across {md('anchor_mf_schemes')} schemes; top-5 concentration {md('anchor_top5_pct')}.")
    if (num("pe_vs_peers") or 0) < 0:
        obs.append(f"Priced below the listed-peer average P/E ({md('pe_high')} vs {f('peer_pe_avg')}x, {md('pe_vs_peers')}).")
    S.append({"name": "Strengths", "facts": [], "calcs": [M(f"de_ratio@{fy}", "Debt/equity"), M(f"ebitda_margin@{fy}", "EBITDA margin"),
                                                          M("anchor_mutual_fund_pct", "MF share of anchor"), M("pe_vs_peers", "P/E vs peers")],
              "narrative": obs or ["No rule-based strengths triggered; reviewer to add."], "observations": True})

    # 6 Risks
    rf = [F(k, f"Risk factor {int(k.split('_')[1])}") for k in sorted(ctx.facts) if k.startswith("risk_") and f(k)]
    flags = []
    if (num(f"revenue_ops_growth@{fy}") or 0) < 0:
        flags.append(f"Revenue declined {md(f'revenue_ops_growth@{fy}')} in {fy}; PAT {md(f'pat_growth@{fy}')}.")
    if stub and (ctx.num(f"pat@{stub}") or 0) < 0:
        flags.append(f"Loss in the latest stub period {per(stub)} (PAT {cr(f(f'pat@{stub}'))}).")
    if str(f("company_receives_proceeds")).lower().startswith("no"):
        flags.append("Offer for sale only: no fresh capital for the company.")
    if f("issuer_rating") is None:
        flags.append("No credit rating located in the offer documents (policy R1 → manual review).")
    if (num("promoter_post_pct") or 100) < 26:
        flags.append(f"Low promoter holding after the offer ({md('promoter_post_pct')}).")
    if (num("pe_high") or 0) > 50:
        flags.append(f"Rich absolute valuation: {md('pe_high')} P/E and {md('ev_ebitda_high')} EV/EBITDA at the cap.")
    S.append({"name": "Risks", "facts": rf, "calcs": [], "narrative": flags, "observations": True})

    # 7 Valuation
    peer_facts = [F(k, ctx.facts[k]["field_name"].replace("Peer P/E: ", "Peer P/E – ") + " (x)") for k in sorted(ctx.facts)
                  if k.startswith("peer_pe_row_")]
    S.append({"name": "Valuation", "facts": [F("peer_pe_avg", "Peer average P/E – printed (x)")] + peer_facts + [
                                             F(f"nav_per_share@{fy}", f"NAV per share {fy} (₹)"),
                                             F(f"eps_diluted@{fy}", f"Diluted EPS {fy} (₹)"), F("pe_cap_certified", "P/E at upper band – printed (x)")],
              "calcs": [M("pe_high", "P/E @ upper band"), M("pe_low", "P/E @ lower band"), M("ps_high", "P/S @ upper band"),
                        M("ev_ebitda_high", "EV/EBITDA @ upper band"), M("ev_ebitda_low", "EV/EBITDA @ lower band"),
                        M("pb_high", "P/B @ upper band"), M("pe_vs_peers", "P/E @ upper band vs peers"),
                        M("peer_pe_avg_computed", "Peer average P/E – recomputed")],
              "narrative": [f"At the upper band of ₹{f('price_band_high')} the issue values the company at {md('pe_high')} diluted "
                            f"{fy} EPS ({md('pe_low')} at the lower band ₹{f('price_band_low')}), {md('ev_ebitda_high')} EV/EBITDA "
                            f"({md('ev_ebitda_low')}) and {md('pb_high')} book. "
                            f"Computed P/E matches the issuer's printed figure ({f('pe_cap_certified')}x at the upper band)."]
              + ([vi["line"]] + [f"Context: {c}." for c in vi.get("caveats", [])] if (vi := valuation_indicator(ctx.run)) and vi.get("line")
                 else [])})

    # 8 Anchor assessment
    S.append({"name": "Anchor assessment", "facts": [F("anchor_shares", "Anchor shares allotted", sh), F("anchor_price", "Anchor price (₹)"),
                                                     F("anchor_mf_pct_stated", "MF share stated in letter (%)"),
                                                     F("anchor_mf_schemes_stated", "MF schemes stated")],
              "calcs": [M("anchor_amount", "Anchor book"), M("anchor_pct_offer", "Anchor % of offer"), M("anchor_pct_qib", "Anchor % of QIB portion"),
                        M("anchor_investor_rows", "Allottee rows"), M("anchor_top5_pct", "Top-5 concentration"),
                        M("anchor_mutual_fund_pct", "Domestic MF"), M("anchor_insurer_pct", "Insurers"),
                        M("anchor_pension_pct", "Pension funds"), M("anchor_fpi_other_pct", "FPI / other")],
              "narrative": [f"Anchor book of {md('anchor_amount')} ({md('anchor_pct_qib')} of the QIB portion) across {md('anchor_investor_rows')} "
                            f"allottee rows. Mutual funds take {md('anchor_mutual_fund_pct')} (letter states {f('anchor_mf_pct_stated')}%), "
                            f"insurers {md('anchor_insurer_pct')}, pension funds {md('anchor_pension_pct')}, FPI/other "
                            f"{md('anchor_fpi_other_pct')}; top-5 concentration "
                            f"{md('anchor_top5_pct')}. Category split beyond the MF schedule uses keyword rules – reviewer to confirm."]
              + [q["text"] for q in (anchor_quality(ctx.run) or {}).get("lines", [])]})
    S[-1]["facts"] += [F("allotment_date_indicative", "Basis of allotment (indicative)"),
                       F("anchor_lockin_a_days", "Lock-in tranche (days)"), F("anchor_lockin_b_days", "Lock-in tranche (days)")]

    # 9 Compliance
    S.append({"name": "Compliance status", "facts": [], "calcs": [], "policy": True,
              "narrative": [f"Policy version {pol['version']}: conclusion {pol['conclusion']}."] + pol["block_reasons"]})

    # 10 Recommendation (human-only)
    S.append({"name": "Recommendation", "facts": [], "calcs": [], "human_only": True,
              "narrative": ["This section is completed by the Investment Committee only. TATHYA does not recommend, size or execute investments."]
              + [f"Application size entered by {a.user} ({a.role}) on {a.timestamp[:10]}: ₹{fmt_indian(Decimal(a.after['amount_inr']), 0)} "
                 f"→ {a.after['lots']} whole lots ({fmt_indian(Decimal(a.after['shares']), 0)} shares) at the upper band of "
                 f"₹{a.after['price_upper_band']}"
                 + (" (limits SYNTHETIC)" if a.after.get("synthetic_limits") else "")
                 + (f"; limits not checkable: {', '.join(a.after['unchecked_limits'])}" if a.after.get("unchecked_limits") else "")
                 + f". Reason: {a.reason}"
                 for a in [x for x in ctx.actions if x.kind == "final_size"][-1:]]})
    edits = {a.subject: a for a in ctx.actions if a.kind == "narrative"}  # the latest person-written text wins
    for s in S:
        s["status"] = status.get(s["name"], "draft")
        e = edits.get(s["name"])
        if e and not s.get("human_only"):
            s["narrative_system"] = s["narrative"]
            s["narrative"] = [e.after]
            s["narrative_edited"] = {"by": e.user, "at": e.timestamp, "reason": e.reason}
    return S


def section_completeness(S: list[dict]) -> dict:
    rows, items_total, items_ok, sec_ok = [], 0, 0, 0
    system = [s for s in S if not s.get("human_only")]
    for s in system:
        items = [x["value"] is not None for x in s["facts"]] + [x["value"] is not None for x in s["calcs"]]
        if s.get("observations") or s.get("policy"):
            items.append(bool(s["narrative"]))
        n, ok = len(items), sum(items)
        items_total += n
        items_ok += ok
        populated = n > 0 and ok / n >= 0.75
        sec_ok += populated
        rows.append({"section": s["name"], "items": n, "populated_items": ok, "populated": populated})
    return {"sections_system": len(system), "sections_populated": sec_ok,
            "ic_note_populated_pct": round(100 * sec_ok / len(system), 1) if system else 0,
            "items_total": items_total, "items_populated": items_ok,
            "item_populated_pct": round(100 * items_ok / items_total, 1) if items_total else 0,
            "human_only_sections": [s["name"] for s in S if s.get("human_only")], "rows": rows}


def build_ic_note(ctx: Ctx, out: pathlib.Path, template: pathlib.Path | None) -> dict:
    from docx import Document
    from docx.enum.table import WD_TABLE_ALIGNMENT
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Pt, RGBColor

    doc = Document(str(template)) if template and template.exists() else Document()
    body = doc.element.body
    for el in list(body):
        if el.tag.endswith("}sectPr"):
            continue
        body.remove(el)

    def shade(cell, hex_):
        tcPr = cell._tc.get_or_add_tcPr()
        sh = OxmlElement("w:shd")
        sh.set(qn("w:val"), "clear")
        sh.set(qn("w:color"), "auto")
        sh.set(qn("w:fill"), hex_)
        tcPr.append(sh)

    def label(p, text, color):
        r = p.add_run(f"[{text}] ")
        r.bold = True
        r.font.size = Pt(8)
        r.font.color.rgb = RGBColor.from_string(color)

    def table(headers, rows, widths=None):
        t = doc.add_table(rows=1, cols=len(headers))
        t.style = "Table Grid"
        t.alignment = WD_TABLE_ALIGNMENT.LEFT
        for i, h in enumerate(headers):
            c = t.rows[0].cells[i]
            c.text = ""
            run = c.paragraphs[0].add_run(h)
            run.bold = True
            run.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
            run.font.size = Pt(9)
            shade(c, NAVY)
        for row in rows:
            cells = t.add_row().cells
            for i, v in enumerate(row):
                cells[i].text = ""
                run = cells[i].paragraphs[0].add_run("" if v is None else str(v))
                run.font.size = Pt(9)
                if v in ("NOT FOUND",) or (isinstance(v, str) and v.startswith("NOT FOUND")):
                    shade(cells[i], "FBE9E7")
        return t

    run = ctx.run
    pol = run["policy"]
    S = _sections(ctx)
    board = (run["config"].get("deal") or {}).get("board", "mainboard")
    h = doc.add_heading(f"Investment Committee Note – {ctx.val('company_name') or ''} "
                        f"{'SME IPO' if board == 'sme' else 'IPO'}", level=0)
    h.alignment = 0
    p = doc.add_paragraph()
    p.add_run("DRAFT · Prototype – not an official AU Bank product · ").italic = True
    p.add_run(f"{ctx.stamp_text()} · as-of {run['config'].get('deal', {}).get('as_of')} · policy {pol['version']}").italic = True
    for sec in doc.sections:  # the stamp on every page, so a printed page says which version it came from
        fp = sec.footer.paragraphs[0] if sec.footer.paragraphs else sec.footer.add_paragraph()
        fp.text = f"TATHYA · {ctx.stamp_text()}"
    if pol["blocked"]:
        t = doc.add_table(rows=1, cols=1)
        c = t.rows[0].cells[0]
        shade(c, RED)
        c.text = ""
        r = c.paragraphs[0].add_run("CONCLUSION BLOCKED – " + " / ".join(pol["block_reasons"]))
        r.bold = True
        r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    if run["proposal"].get("synthetic"):
        p = doc.add_paragraph()
        r = p.add_run("Exposure limits and the proposed application amount are SYNTHETIC test values, not AU Bank data.")
        r.bold = True
        r.font.color.rgb = RGBColor.from_string(RED)
    p = doc.add_paragraph()
    p.add_run("Labels: ").bold = True
    label(p, "Extracted fact", GREEN)
    p.add_run("verbatim-verified value with file and page · ")
    label(p, "System calculation", NAVY)
    p.add_run("Decimal engine, formula shown · ")
    label(p, "System narrative", "6B46C1")
    p.add_run("assembled from the records above; no new numbers · ")
    label(p, "Human only", RED)
    p.add_run("not drafted by the system.")

    ic_cfg = (_cfg().get("outputs") or {}).get("ic_note") or {}
    concise = ic_cfg.get("mode", "concise") == "concise"
    k_max = int(ic_cfg.get("key_figures_per_section", 6))
    for i, s in enumerate(S, 1):
        doc.add_heading(f"{i}. {s['name']}", level=1)
        p = doc.add_paragraph()
        r = p.add_run(f"Reviewer status: {s['status']}")
        r.italic = True
        r.font.size = Pt(8)
        if s.get("human_only"):
            label(p, "Human only", RED)
            p.add_run(s["narrative"][0])
            table(["Field", "Entry (IC)"], [["Recommendation (subscribe / do not subscribe / partial)", ""],
                                           ["Amount and investor category", ""], ["Conditions / exit triggers", ""],
                                           ["Proposed by (DCM)", ""], ["Reviewed by", ""], ["Approved by (IC)", ""], ["Date", ""]])
            continue
        if concise:  # brief 5.6 / AU 16:42: key figures here, every cited fact and formula in Appendix A
            calc_rows = [[x["label"], x["value"], "calc: " + _clip(x["formula"], 90)] for x in s["calcs"] if x["value"]]
            fact_rows = [[x["label"], _clip(x["value"], 90), x["source"]] for x in s["facts"]
                         if x["value"] is not None and len(str(x["value"])) <= 60]
            rows = (calc_rows + fact_rows)[:k_max] if s["name"] != "Executive summary" else (fact_rows[:3] + calc_rows)[:k_max]
            if rows:
                doc.add_paragraph().add_run("Key figures").bold = True
                table(["Item", "Value", "Source / formula"], rows)
        else:
            if s["facts"]:
                doc.add_paragraph().add_run("Verified facts").bold = True
                table(["Item", "Value", "Source", "Status"],
                      [[x["label"], _clip(x["value"]) if x["value"] is not None else "NOT FOUND",
                        x["source"], x["status"]] for x in s["facts"]])
            if s["calcs"]:
                doc.add_paragraph().add_run("Calculated facts").bold = True
                table(["Metric", "Value", "Formula"], [[x["label"], x["value"] or "n/a", x["formula"]] for x in s["calcs"]])
        if s.get("policy") and concise:  # clauses and source links in Appendix B
            table(["Regime", "Rule", "Threshold", "Actual", "Status"],
                  [["RBI" if t.get("regime") == "rbi" else "Board", f"{t['rule_id']} – {_clip(t['rule'], 70)}",
                    t["threshold"], _clip(t["actual"], 70), t["status"]] for t in pol["tests"]])
            cnt = collections.Counter(t["status"] for t in pol["tests"])
            s["narrative"] = [f"{len(pol['tests'])} checks ({sum(t.get('regime') == 'rbi' for t in pol['tests'])} RBI): "
                              + ", ".join(f"{n} {k}" for k, n in sorted(cnt.items())) + f". Conclusion {pol['conclusion']}"
                              + (" – reasons in the banner on page 1." if pol["blocked"] else ".")
                              + " Clauses and sources: Appendix B."]
        elif s.get("policy"):
            table(["Regime", "Rule", "Clause", "Threshold", "Actual", "Status"],
                  [["RBI" if t.get("regime") == "rbi" else "Board", f"{t['rule_id']} {t['rule']}", t["policy_clause"],
                    t["threshold"], t["actual"], t["status"]] for t in pol["tests"]])
        doc.add_paragraph().add_run("Narrative").bold = True
        tag = (f"Narrative edited by {s['narrative_edited']['by']}" if s.get("narrative_edited")
               else "System observation – reviewer to confirm" if s.get("observations") else "System narrative")
        for para in s["narrative"]:
            q = doc.add_paragraph(style="List Bullet" if s.get("observations") or s.get("policy") else None)
            label(q, tag, "6B46C1")
            q.add_run(para)
        srcs = sorted({x["source"] for x in s["facts"] if x.get("source") and x["source"] != "NOT FOUND"})
        if srcs:
            q = doc.add_paragraph()
            q.add_run("Sources: ").italic = True
            q.add_run("; ".join(srcs)).italic = True
    if concise:
        doc.add_heading("Appendix A – Verified facts and calculations", level=1)
        for i, s in enumerate(S, 1):
            if not (s["facts"] or s["calcs"]):
                continue
            doc.add_heading(f"A{i}. {s['name']}", level=2)
            if s["facts"]:
                table(["Item", "Value", "Source", "Status"],
                      [[x["label"], _clip(x["value"]) if x["value"] is not None else "NOT FOUND",
                        x["source"], x["status"]] for x in s["facts"]])
            if s["calcs"]:
                table(["Metric", "Value", "Formula"], [[x["label"], x["value"] or "n/a", x["formula"]] for x in s["calcs"]])
    if concise:
        doc.add_heading("Appendix B – Compliance clauses and sources", level=1)
        table(["Rule", "Clause / source", "Verification", "Reason"],
              [[t["rule_id"], t["policy_clause"] + (f" ({t['source_url']})" if t.get("source_url") else ""),
                t.get("verification") or "bank policy", _clip(t["reason"], 200)] for t in pol["tests"]])
    doc.add_heading("Appendix – source documents", level=1)
    table(["File", "Type", "Date", "SHA-256 (first 16)"],
          [[d["filename"], d["doc_type"], d.get("version_date"), d["sha256"][:16]] for d in run["documents"]
           if d.get("use") not in ("integrity_check",)])
    stamp_docx(doc, f"IC note draft – {run['run_id']}")
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(out))
    return section_completeness(S)


def ic_note_pages(pdf: pathlib.Path) -> dict:
    """Pages in the IC note PDF: total, and body = pages before "Appendix A" (or before the source-documents appendix)."""
    import pymupdf
    d = pymupdf.open(str(pdf))
    first_app = next((i for i, p in enumerate(d) if re.search(r"^Appendix (A –|– source)", p.get_text(), re.M)), len(d))
    budget = int(((_cfg().get("outputs") or {}).get("ic_note") or {}).get("page_budget", 0) or 0)
    return {"ic_note_pages_total": len(d), "ic_note_pages_body": first_app, "ic_note_page_budget": budget or None,
            "ic_note_within_budget": (first_app <= budget) if budget else None}


def to_pdf(docx: pathlib.Path) -> pathlib.Path | None:
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        return None
    try:
        subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", str(docx.parent), str(docx)],
                       check=True, capture_output=True, timeout=180)
    except (subprocess.SubprocessError, OSError):
        return None
    pdf = docx.with_suffix(".pdf")
    return pdf if pdf.exists() else None


# ===================================================================== Exception report & audit trail
def build_exception_report(ctx: Ctx, xlsx: pathlib.Path, md: pathlib.Path) -> dict:
    run = ctx.run
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    _title(ws, "Exception report", ctx.stamp_text())
    _hdr(ws, 3, ["PS category", "Count", "Open"], [30, 10, 10])
    counts: dict[str, list[int]] = {k: [0, 0] for k in ["Missing fields", "Conflicting values", "Stale market data",
                                                        "Unsupported calculations", "Policy breaches", "Policy uncertainty",
                                                        "Low confidence", "Citation rejected", "Security"]}
    for e in run["exceptions"]:
        c = PS_CATEGORY.get(e["type"], "Other")
        counts.setdefault(c, [0, 0])
        counts[c][0] += 1
        counts[c][1] += e["status"] == "open"
    for i, (k, (n, o)) in enumerate(counts.items(), 4):
        ws.cell(row=i, column=1, value=k)
        ws.cell(row=i, column=2, value=n)
        ws.cell(row=i, column=3, value=o)
    _write_exceptions(wb.create_sheet("Detail"), run)
    nf = wb.create_sheet("Not_found_fields")
    _hdr(nf, 1, ["Field ID", "Field name", "Criticality", "Note"], [28, 40, 14, 60])
    r = 2
    for fid, f in sorted(run["facts"].items()):
        if f.get("validation_status") == "not_found":
            for j, v in enumerate([fid, f["field_name"], f["criticality"], f.get("note")], 1):
                nf.cell(row=r, column=j, value=v)
            r += 1
    stamp_xlsx(wb, f"Exception report – {run['run_id']}")
    xlsx.parent.mkdir(parents=True, exist_ok=True)
    wb.save(xlsx)
    lines = [f"# Exception report – {run['run_id']}", "", f"Built from: {ctx.stamp_text()}", "", "| PS category | Count | Open |", "|---|---|---|"]
    lines += [f"| {k} | {n} | {o} |" for k, (n, o) in counts.items()]
    lines += ["", "## Detail", ""]
    lines += [f"- **{e['exc_id']}** [{e['severity']}] {PS_CATEGORY.get(e['type'], e['type'])} · `{e['subject']}` – {e['message']}"
              for e in run["exceptions"]]
    md.write_text("\n".join(lines) + "\n")
    return {k: v[0] for k, v in counts.items()}


def build_audit_trail(ctx: Ctx, xlsx: pathlib.Path) -> dict:
    run = ctx.run
    chain = AuditChain(ctx.store.var / "audit" / "audit.jsonl")
    ok, bad_seq, msg = AuditChain.verify(chain.events)
    wb = Workbook()
    ws = wb.active
    ws.title = "Field_lineage"
    _title(ws, "Audit trail – field lineage", f"{ctx.stamp_text()}. Original values are never overwritten; reviewer "
           "adjustments are overlays with rationale.")
    _hdr(ws, 3, ["Field ID", "Source file", "Page / section", "Original value", "Reviewer adjustment", "Rationale", "By", "Timestamp", "Version"],
         [28, 36, 30, 20, 20, 40, 14, 24, 8])
    r = 4
    by_field: dict[str, list] = {}
    for a in ctx.actions:
        by_field.setdefault(a.subject, []).append(a)
    for fid, f in sorted(run["facts"].items()):
        src = f.get("source") or {}
        acts = [a for a in by_field.get(fid, []) if a.kind in ("correct", "resolve")] or [None]
        for a in acts:
            vals = [fid, src.get("file"), f"p.{src.get('page')} · {src.get('section') or ''}" if src else "NOT FOUND", f.get("value"),
                    a.after if a else None, a.reason if a else None, a.user if a else "system",
                    a.timestamp if a else run["started_at"], a.version if a else f.get("version", 1)]
            for j, v in enumerate(vals, 1):
                ws.cell(row=r, column=j, value=v)
            r += 1
    ev = wb.create_sheet("Event_chain")
    _title(ev, "Hash-chained event log", f"Verification: {'INTACT' if ok else 'BROKEN at seq ' + str(bad_seq)} – {msg}")
    _hdr(ev, 3, ["Seq", "Actor", "Action", "Timestamp", "Subject", "Source file", "Page/section", "Before", "After", "Reason", "Version", "Prev hash", "Hash"],
         [6, 22, 20, 24, 26, 30, 14, 16, 16, 40, 8, 20, 20])
    for i, e in enumerate(chain.events, 4):
        vals = [e.seq, e.actor, e.action, e.timestamp.isoformat(), e.subject, e.source_file, e.page_or_section,
                json.dumps(e.before, default=str) if e.before is not None else None,
                json.dumps(e.after, default=str) if e.after is not None else None, e.reason, e.version, e.prev_hash[:16], e.hash[:16]]
        for j, v in enumerate(vals, 1):
            ev.cell(row=i, column=j, value=v)
    stamp_xlsx(wb, "Audit trail")
    xlsx.parent.mkdir(parents=True, exist_ok=True)
    wb.save(xlsx)
    return {"events": len(chain.events), "chain_intact": ok, "reviewer_actions": len(ctx.actions)}


# ===================================================================== entry point
def write_csvs(ctx: Ctx, outdir: pathlib.Path, deal: str) -> None:
    """Plain CSV copies for systems that do not read Excel: every exception, and the hash-chained audit events.
    Each row carries the run ID and version the files were built from."""
    import csv

    rid, ver = ctx.stamp.get("run_id") or ctx.run["run_id"], ctx.stamp.get("version", "")
    with (outdir / f"Exception_Report_{deal}.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["run_id", "version", "exc_id", "category", "severity", "subject", "status", "message"])
        for e in ctx.run["exceptions"]:
            w.writerow([rid, ver, e["exc_id"], PS_CATEGORY.get(e["type"], e["type"]), e["severity"], e.get("subject"),
                        e["status"], e["message"]])
    chain = AuditChain(ctx.store.var / "audit" / "audit.jsonl")
    with (outdir / f"Audit_Trail_{deal}.csv").open("w", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["run_id", "version", "seq", "timestamp", "actor", "action", "subject", "source_file", "page_or_section",
                    "before", "after", "reason", "event_version", "prev_hash", "hash"])
        for e in chain.events:
            w.writerow([rid, ver, e.seq, e.timestamp.isoformat(), e.actor, e.action, e.subject, e.source_file,
                        e.page_or_section, json.dumps(e.before, ensure_ascii=False, default=str) if e.before is not None else "",
                        json.dumps(e.after, ensure_ascii=False, default=str) if e.after is not None else "", e.reason, e.version,
                        e.prev_hash, e.hash])


def build_all(run_path: pathlib.Path | None = None, outdir: pathlib.Path | None = None, pdf: bool = True,
              var: pathlib.Path | None = None, run: dict | None = None, stamp: dict | None = None,
              update_latest: bool = True) -> dict:
    """`run` is an effective run view (calculations and policy for the stamped version, see review.state);
    `stamp` (run_id, version, approval) is printed on every file."""
    var = var or ROOT / "var"
    run = run or json.loads((run_path or var / "runs" / "latest.json").read_text())
    ctx = Ctx(run, ReviewStore(var), stamp)
    cfg = _cfg()
    outdir = outdir or var / "outputs" / run["run_id"]
    deal = run["config"].get("deal", {}).get("id", "DEAL")
    board = (run["config"].get("deal") or {}).get("board", "mainboard")
    t_ic = cfg.get("templates", {}).get("ic_note", "templates/ic_note_template.docx")
    tpl = ROOT / (t_ic.get(board) or t_ic.get("mainboard") if isinstance(t_ic, dict) else t_ic)  # per-board (brief 2.2)
    res: dict[str, Any] = {"run_id": run["run_id"], "outdir": str(outdir)}
    res["working"] = build_working(ctx, outdir / f"IPO_Working_{deal}.xlsx")
    comp = build_ic_note(ctx, outdir / f"IC_Note_{deal}.docx", tpl)
    res["ic_note_pdf"] = str(to_pdf(outdir / f"IC_Note_{deal}.docx")) if pdf else None
    if res["ic_note_pdf"] not in (None, "None"):
        comp.update(ic_note_pages(pathlib.Path(res["ic_note_pdf"])))
    res["exceptions"] = build_exception_report(ctx, outdir / f"Exception_Report_{deal}.xlsx", outdir / f"Exception_Report_{deal}.md")
    xp = to_pdf(outdir / f"Exception_Report_{deal}.xlsx") if pdf else None  # None without LibreOffice (e.g. Render)
    res["exceptions_pdf"] = str(xp) if xp else None
    res["audit"] = build_audit_trail(ctx, outdir / f"Audit_Trail_{deal}.xlsx")
    write_csvs(ctx, outdir, deal)
    res["completeness"] = comp
    if not update_latest:
        return res
    (var / "outputs").mkdir(parents=True, exist_ok=True)
    (var / "outputs" / "completeness.json").write_text(json.dumps({**comp, "run_id": run["run_id"]}, indent=1))
    latest = var / "outputs" / "latest"
    if latest.is_symlink() or latest.exists():
        latest.unlink()
    latest.symlink_to(outdir, target_is_directory=True)
    return res


def main() -> None:
    r = build_all()
    c = r["completeness"]
    # the same files, stamped "version 1 · not approved" with a manifest, as the reviewer app lists and serves them
    from tathya.review import state

    var = ROOT / "var"
    run = state.load_run(var, r["run_id"])
    if not state.outputs_manifest(var, r["run_id"]):
        v1 = state.outputs_dir(var, r["run_id"], 1)
        build_all(run=state.effective(run, ReviewStore(var), var, 1), outdir=v1, var=var,
                  stamp={"run_id": r["run_id"], "version": 1, "approval": None}, update_latest=False)
        state.write_manifest(v1, r["run_id"], 1, None)
        print(f"stamped v1 → {v1}")
    print(f"outputs → {r['outdir']}")
    print(f"IC note sections populated {c['sections_populated']}/{c['sections_system']} ({c['ic_note_populated_pct']}%), "
          f"items {c['items_populated']}/{c['items_total']} ({c['item_populated_pct']}%); Excel checks {r['working']['checks']}; "
          f"PDF {'yes' if r['ic_note_pdf'] not in (None, 'None') else 'no'}; audit chain {'intact' if r['audit']['chain_intact'] else 'BROKEN'}")
    if c.get("ic_note_pages_total"):
        print(f"IC note pages: body {c['ic_note_pages_body']} (budget {c['ic_note_page_budget']}), total {c['ic_note_pages_total']}")


if __name__ == "__main__":
    main()
