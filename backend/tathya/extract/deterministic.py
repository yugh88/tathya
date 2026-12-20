# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Deterministic extractor (path A): section anchors + regex + text-table parsing.

Generic across SEBI-format RHPs (ICDR mandated section names and statement layouts). Every value is
returned with a verbatim snippet from the cited page; `validate.verify` re-checks that independently.
Fields it cannot find are returned as NOT_FOUND, never guessed.
"""
from __future__ import annotations

import os
import re
from decimal import Decimal

from tathya.extract.common import Doc, first_match, fy_of, has_note_column, rec, statement_periods, table_row, try_num
from tathya.ingest.parse import Page, normalise
from tathya.models import ExtractedFieldRecord, ValidationStatus
from tathya.numbers import SCALES, detect_scale, parse_number
from tathya.units import governing, line_of, unit_word

FIN = "financials"
EPS_PFX = r"^(?:-+\s*|\(?\d\)\s*|\(?[a-h]\)\s*|\(?[ivx]{1,4}\)\s*)?"
# statement line numbering in front of a label: "V. ", "VII. ", "iii. ", "(1) ", "a) "
ROW = r"^(?:[IVX]{1,5}\.\s*|\(?[ivx]{1,4}[.)]\s*|\(?[a-h][.)]\s*|\(\d{1,2}\)\s*|\d{1,2}\.\s+)?"  # "1. Revenue ..." too
EPS_UNIT = r"(?:\((?:in\s*)?(?:₹|INR|Rs\.?)\)|\bEPS\b|earnings per)"

PL_ROWS = [
    # NBFC / multi-line layouts: "Revenue from operations" is a heading over sub-rows (Interest income, Fees, ...)
    # and the figure is on "Total revenue from operations"; prefer that row whenever it exists
    ("revenue_ops", "Revenue from operations", r"^Total Revenue from Operations\b", True),
    ("revenue_ops", "Revenue from operations", r"^Revenue from Operations\b", True),
    ("other_income", "Other income", r"^Other Income\b", False),
    ("total_income", "Total income", r"^Total Income\b", False),
    ("finance_costs", "Finance costs", r"^Finance Costs?\b", True),
    ("dep_amort", "Depreciation and amortisation", r"^Depreciation and Amorti[sz]ation", True),
    # "Depreciation/amortiza tion/impairment" (slash form, word broken by the line wrap)
    ("dep_amort", "Depreciation and amortisation", r"^Depreciation\s*(?:and|&|/|,)\s*amorti[sz]a\s?tion", True),
    ("total_expenses", "Total expenses", r"^Total expenses\b", False),
    # the final PBT row only: not "Profit before tax & share of associates ..." nor "... before tax and exceptional items"
    ("pbt", "Restated profit before tax", r"^(Restated )?Profit before tax\b(?!\s*(?:&|and\b|,|before\b))(?!.*\bexceptional\b)", True),
    ("pat", "Restated profit after tax", r"^(Restated )?Profit (/ \(Loss\) )?for the (year|period)", True),
    ("pbt", "Restated profit before tax", ROW + r"(Restated )?Profit\s*(?:/\s*\(Loss\)\s*)?before tax\b(?!\s*(?:&|and\b|,|before\b))(?!.*\bexceptional\b)", True),
    ("pat", "Restated profit after tax", ROW + r"(Restated )?Profit\s*(?:/\s*\(Loss\)\s*)?for the (year|period)", True),
    # not the subtotal "Profit after Tax and before share of Profit from Associate" (the final line follows it)
    ("pat", "Restated profit after tax", ROW + r"(Restated )?(?:Net )?Profit\s*(?:/\s*\(Loss\)\s*)?after tax(?:es)?\b"
     r"(?!\s*(?:and|&)\s*before\b)", True),
    # a statement printing the EPS twice, before and after a bonus issue: the post-bonus row is the comparable one
    ("eps_basic", "Basic EPS", EPS_PFX + r"(?:Restated\s+)?Basic\s*(?:and|&|/)\s*Diluted\b.*\bpost[- ]bonus\b", True),
    ("eps_diluted", "Diluted EPS", EPS_PFX + r"(?:Restated\s+)?Basic\s*(?:and|&|/)\s*Diluted\b.*\bpost[- ]bonus\b", True),
    ("eps_basic", "Basic EPS", EPS_PFX + r"Basic(?: earnings per share| EPS| \(in ₹\)| \(₹\))", True),
    ("eps_diluted", "Diluted EPS", EPS_PFX + r"Diluted(?: earnings per share| EPS| \(in ₹\)| \(₹\))", True),
    # generic EPS labels seen across SEBI RHPs: "- Basic (in INR)*", "(1) Basic (INR)", "Basic EPS (₹)"
    ("eps_basic", "Basic EPS", EPS_PFX + r"Basic\b(?!\s*(?:and|&))(?:[^0-9]{0,40})?" + EPS_UNIT, True),
    ("eps_diluted", "Diluted EPS", EPS_PFX + r"Diluted\b(?:[^0-9]{0,40})?" + EPS_UNIT, True),
    # "Earnings per share – Basic (in ₹)" / "Earnings per equity share: Diluted"
    ("eps_basic", "Basic EPS", r"^Earnings per (?:equity )?share\s*[-–—:]\s*Basic\b", True),
    ("eps_diluted", "Diluted EPS", r"^Earnings per (?:equity )?share\s*[-–—:]\s*Diluted\b", True),
    # bare "Basic" / "Diluted" rows under an "Earnings per equity share (face value ₹2 each):" line
    ("eps_basic", "Basic EPS", EPS_PFX + r"Basic\s*(?:\((?:in\s*)?(?:₹|INR|Rs\.?)\))?\s*\*?$", True, 1, r"^\W{0,3}Earnings per\b"),
    ("eps_diluted", "Diluted EPS", EPS_PFX + r"Diluted\s*(?:\((?:in\s*)?(?:₹|INR|Rs\.?)\))?\s*\*?$", True, 1, r"^\W{0,3}Earnings per\b"),
    # one combined row: "Basic and Diluted Earnings per equity share (in ₹)", "Basic & Diluted (₹)" -> same value for both
    ("eps_basic", "Basic EPS", EPS_PFX + r"(?:Restated\s+)?Basic\s*(?:and|&|/)\s*Diluted\b", True),
    ("eps_diluted", "Diluted EPS", EPS_PFX + r"(?:Restated\s+)?Basic\s*(?:and|&|/)\s*Diluted\b", True),
]
# Ind AS statements prefix sub-rows with "i)", "(ii)", "a)" or "-"
PFX = r"^(?:-\s*|\(?[ivx]{1,4}[.)]\s*|\(?[a-h][.)]\s*)?"
# (field, name, label regex, critical, occurrence[, section line the row must sit under])
BS_ROWS = [
    # not "Total Equity & Liabilities"; SME statements: "Total Shareholders' Fund(s)"
    ("total_equity", "Total equity (net worth per statement)",
     r"^Total (?:Equity|Shareholders?'?s?'? ?Funds?)\b(?!\s*(?:&|and)\s*Liabilit)", True, 1),
    ("lt_borrowings", "Long-term borrowings", PFX + r"Long Term Borrowings", False, 1),
    ("lt_borrowings", "Long-term borrowings", PFX + r"Borrowings\b", False, 1, r"^Non-current liabilities\b"),
    ("st_borrowings", "Short-term borrowings", PFX + r"Short Term Borrowings", False, 1),
    ("st_borrowings", "Short-term borrowings", PFX + r"Borrowings\b", False, 1, r"^Current liabilities\b"),
    ("cash", "Cash and bank balances", PFX + r"Cash and (Bank Balances|Cash Equivalents)", True, 1),
    ("total_assets", "Total assets", r"^Total Assets\b", False, 1),
    ("total_equity_liabilities", "Total equity and liabilities", r"^Total Equity (?:and|&) Liabilit", False, 1),
    ("inventories", "Inventories", PFX + r"Inventories\b", False, 1),
    ("trade_receivables", "Trade receivables", PFX + r"Trade Receivables", False, 1),
]

# summary cash-flow statement: the three section totals and capital expenditure (PPE + intangibles), for cash
# conversion and free cash flow (brief 5.3). Read only under its own heading: no generic-page fallback.
CF_ROWS = [
    ("cfo", "Net cash from operating activities",
     PFX + r"Net Cash (?:flows? )?(?:\(?used in\)?|from|generated from|generated (?:from|by)\s*/\s*\(used in\))\s*\)?\s*"
           r"(?:/\s*\(?used in\)?\s*)?Operating Activities", True, 1),
    ("cfi", "Net cash from investing activities",
     PFX + r"Net Cash (?:flows? )?(?:\(?used in\)?|from|generated from|generated (?:from|by)\s*/\s*\(used in\))\s*\)?\s*"
           r"(?:/\s*\(?used in\)?\s*)?Investing Activities", False, 1),
    ("cff", "Net cash from financing activities",
     PFX + r"Net Cash (?:flows? )?(?:\(?used in\)?|from|generated from|generated (?:from|by)\s*/\s*\(used in\))\s*\)?\s*"
           r"(?:/\s*\(?used in\)?\s*)?Financing Activities", False, 1),
    ("capex_ppe", "Purchase of property, plant and equipment",
     PFX + r"(?:Payments? for )?(?:the )?(?:purchase|acquisition) of property,? plant (?:and|&) equipment", False, 1),
    ("capex_intangible", "Purchase of intangible assets", PFX + r"(?:Payments? for )?(?:the )?(?:purchase|acquisition) of intangible assets", False, 1),
]

_GENERIC_NAME_WORDS = {"india", "limited", "private", "pvt", "ltd", "the", "of", "and", "&", "company"}


_CELL = re.compile(r"(?:Up to )?([\d,]+|\[[●•]\]) Equity Shares of (?:face value|Face Value)(?: of)? ₹ ?\d+(?:\.\d+)?(?:/-)? each"
                   r"(?: \w+){0,4}? aggregating (?:up )?to ₹ ?([\d,]+(?:\.\d+)?|\[[●•]\]) ?(million|lakhs?|crores?)"
                   r"|\b(NIL|Not applicable)\b", re.I)


def _offer_table(doc: Doc) -> list[ExtractedFieldRecord]:
    """The cover's "Details of the Offer" table: Fresh Issue size | Offer for Sale size | Total Offer size cells, each
    "Up to N Equity Shares ... aggregating up to ₹ X million" (either may be [●]) or NIL / Not applicable. Only printed
    numbers are kept: the total offer shares and any printed amounts (they feed the consistency checks)."""
    out: list[ExtractedFieldRecord] = []
    hit = first_match(doc, r"TYPE\W{0,3}(?:OF (?:THE )?(?:OFFER|ISSUE) )?\*?FRESH ISSUE.{0,160}?TOTAL (?:OFFER|ISSUE)(?: SIZE)?"
                           r"(?:\(\d\))?", [1])
    if not hit:
        return out
    n, m = hit
    t = doc.page(n).norm()
    cells = list(_CELL.finditer(t, m.end()))[:3]
    if len(cells) < 3:
        return out
    for (fid, name), c in zip([("fresh_issue_amount", "Fresh issue amount"), ("ofs_amount", "Offer for sale amount"),
                               ("total_offer_amount", "Total offer amount")], cells, strict=True):
        if c.group(2) and c.group(2)[0].isdigit():
            word = unit_word(c.group(3))
            if word is None:
                continue
            out.append(rec(fid, name, "issue", _num(c.group(2)) * SCALES[word], unit="INR", raw=c.group(2),
                           source=doc.cite(n, c.group(0), section="Cover page – Details of the Offer"), critical=False,
                           confidence=0.9, note=f"scale: ₹ {word} (printed in the cell)"))
    tot = cells[2]
    if tot.group(1) and tot.group(1)[0].isdigit():
        out.append(rec("total_offer_shares", "Total offer (shares)", "issue", _num(tot.group(1)), unit="shares",
                       raw=tot.group(1), source=doc.cite(n, tot.group(0), section="Cover page – Details of the Offer"),
                       critical=False, confidence=0.9))
    return out


def _distinctive(name: str) -> bool:
    """A firm name needs at least one word beyond the generic suffixes: "India Limited" alone is a fragment."""
    return any(w.lower().strip(".,") not in _GENERIC_NAME_WORDS for w in name.split())


def _substantive(text: str) -> bool:
    """Free text that is more than a list number or a fragment ("1."), and not a list's lead-in ("... the following
    objects: 1.") whose items were not captured."""
    if re.search(r"\bfollowing\b[^:]{0,120}:\s*(?:\d{1,2}|[a-z]|[ivx]{1,4})?[.)]?\s*$", text, re.I):
        return False
    return len(re.sub(r"[\W\d_]", "", text)) >= 15


def _scale_of(text: str) -> tuple[str, Decimal]:
    s = detect_scale(text)
    return s if s else ("million", SCALES["million"])


# Generic statement headings (first lines of a page inside the "Summary Financial Information" section). SEBI RHPs
# word these many ways: "SUMMARY RESTATED STATEMENT OF PROFIT AND LOSS", "SUMMARY OF PROFIT AND LOSS",
# "RESTATED CONSOLIDATED STATEMENT OF PROFIT AND LOSS", "SUMMARY OF BALANCE SHEET", "... INFORMATION OF ASSETS AND
# LIABILITIES". Cash-flow statements are excluded.
_HEAD_WORDS = r"(?:SUMMARY|SUMMARISED|RESTATED|STATEMENTS?|CONSOLIDATED|STANDALONE|FINANCIAL|OF|OUR|THE|INFORMATION|/|\s)*"
_ANNEX = r"(?:ANNEXURE\s*[-–]?\s*[\dIVXA-Z]{1,4}\s*[:.\-–]?\s*)?"  # SME style: "ANNEXURE 1: RESTATED ..."
GENERIC_HEADING = {
    "pl": r"^(?!.*CASH ?FLOW)" + _ANNEX + _HEAD_WORDS + r"(?:PROFIT (?:AND|&) LOSS|INCOME)\b",
    "bs": r"^(?!.*CASH ?FLOW)" + _ANNEX + _HEAD_WORDS + r"(?:ASSETS (?:AND|&) LIABILITIES|BALANCE SHEET|FINANCIAL POSITION)\b",
}
_ANY_STATEMENT = re.compile("|".join(f"(?:{v})" for v in GENERIC_HEADING.values())
                            + r"|^" + _ANNEX + _HEAD_WORDS + r"CASH ?FLOWS?\b", re.I)


def _is_heading(line: str, rx: re.Pattern) -> bool:
    """A statement heading line: upper case, or an SME "Annexure I - Restated Statement of ..." title in any case."""
    t = normalise(line).strip()
    if len(t) > 160:
        return False
    if t.isupper():
        return bool(rx.search(t))
    return bool(re.match(r"Annexure\b", t, re.I)) and bool(re.compile(rx.pattern, re.I).search(t.upper()))


def _generic_statement_page(doc: Doc, kind: str) -> tuple[int, int] | None:
    """(page, line index) of the statement heading inside the Summary Financial Information section. The heading
    may sit anywhere on the page: SME RHPs start a statement directly under the end of the previous one."""
    rx = re.compile(GENERIC_HEADING[kind], re.I)
    for pno in doc.sections.pages("summary_financials")[:12]:
        lines = doc.page(pno).lines
        for i, line in enumerate(lines):
            if _is_heading(line, rx):
                return pno, i
            # a heading wrapped over two lines ("... STATEMENT OF ASSETS &" / "LIABILITIES")
            if i + 1 < len(lines) and len(lines[i + 1].strip()) <= 40 and _is_heading(line + " " + lines[i + 1], rx):
                return pno, i
    return None


def _slice(pg: Page, start: int = 0, stop_at_next: bool = True) -> Page:
    """The part of a page from line `start` to the next statement heading (a statement's rows end where the next
    statement begins)."""
    lines = pg.lines
    end = len(lines)
    if stop_at_next:
        end = next((j for j in range(start + 1, len(lines)) if _is_heading(lines[j], _ANY_STATEMENT)
                    and re.search(r"STATEMENT|BALANCE SHEET|CASH ?FLOW|ANNEXURE", lines[j], re.I)), len(lines))
    return Page(number=pg.number, text="\n".join(lines[start:end]), route=pg.route, printed_folio=pg.printed_folio)


def _statement(doc: Doc, heading_rx: str, rows, *, unit_map, end_page: int = 140,
               generic_ok: bool = True) -> list[ExtractedFieldRecord]:
    out: list[ExtractedFieldRecord] = []
    pages = doc.find_pages(heading_rx, end=end_page)
    generic = None if pages or not generic_ok else _generic_statement_page(doc, unit_map)
    if not pages and generic is None:
        return out
    if pages:
        pno = pages[0]
        pg = doc.page(pno)
        views = {pno: pg}
    else:  # read from the heading line to the next statement heading, then on to the top of the next page
        pno, line_i = generic
        pg = _slice(doc.page(pno), line_i)
        views = {pno: pg}
        if pno + 1 <= len(doc.pages):
            views[pno + 1] = _slice(doc.page(pno + 1), 0)
    periods = statement_periods(pg.text)
    note_col = has_note_column(pg.text)
    scale_word, _ = _scale_of(pg.text)
    cont = [pno] + ([pno + 1] if pno + 1 <= len(doc.pages) else [])  # statements may continue
    done: set[str] = set()
    for spec in rows:
        fid, name, rx, critical = spec[:4]
        if rx.startswith("^") and not rx.startswith(("^(?:-", ROW, EPS_PFX)):
            rx = ROW + rx[1:]  # "(a) Revenue from Operations", "V. Profit before tax": numbering before the label
        after = spec[5] if len(spec) > 5 else None
        if fid in done:  # an earlier alternative already matched (e.g. "Long Term Borrowings")
            continue
        found = None
        for p in cont:
            r = table_row(views.get(p) or doc.page(p), rx, len(periods), after_rx=after, note_col=note_col)
            if r:
                found = (p, r)
                break
        if not found:
            continue
        p, (nums, snippet, label) = found
        done.add(fid)
        word, decl_text = scale_word, None
        if os.environ.get("TATHYA_UNITS") != "legacy":  # the declaration above this row's table, not the page's first
            lines = doc.page(p).lines
            li = line_of(lines, snippet)
            d = governing(lines, li if li is not None else len(lines), doc.page(p - 1).lines if p > 1 else None)
            word, decl_text = (d.word, d.text) if d else ("million", None)
        for per, pn in zip(periods, nums, strict=False):
            is_eps = fid.startswith("eps")
            unit = "INR/share" if is_eps else "INR"
            value = pn.value if is_eps else pn.value * SCALES[word]
            if unit_map == "bs":  # a balance sheet is "as at" its date, even under a "for the period ended" header
                per = re.sub(r"^\d{1,2}M-(?=\d{4}-\d{2}-\d{2}$)", "AT-", per)
            elif per.startswith("AT-"):  # a P&L or cash flow headed "As at <date>" (SME RHPs) covers the period to that
                y, mo, dd = per[3:].split("-")  # date: March 31 is the fiscal year, other dates a stub from April 1
                per = f"FY{y}" if (mo, dd) == ("03", "31") else f"{(int(mo) - 3) % 12 or 12}M-{y}-{mo}-{dd}"
            per_id = fy_of(per) if per.startswith("AT-") and unit_map == "bs" else per
            out.append(rec(
                f"{fid}@{per_id}", name, FIN, value, unit=unit, period=per_id,
                source=doc.cite(p, snippet, section=label, bbox_needle=label), raw=pn.raw, critical=critical,
                confidence=0.95,
                note=("parentheses → negative; " if pn.negative_by_parentheses else "")
                + ("dash → nil; " if pn.was_dash else "") + ("" if is_eps else f"scale: ₹ {word}"
                                                               + ("" if decl_text or os.environ.get("TATHYA_UNITS") ==
                                                                  "legacy" else " ASSUMED (no unit declaration)")),
            ))
            if not is_eps:
                out[-1].unit_declared = decl_text
    return out


def _gaap_rows(kind: str) -> list[tuple]:
    """Indian GAAP label aliases from config/gaap_map.yaml, tried after the Ind AS labels (brief 2.1)."""
    import pathlib

    import yaml
    p = pathlib.Path(__file__).resolve().parents[3] / "config" / "gaap_map.yaml"
    if not p.exists():
        return []
    names = {r[0]: r[1] for r in PL_ROWS + BS_ROWS}
    names["total_equity_liabilities"] = "Total equity and liabilities"
    return [(e["field"], names.get(e["field"], e["field"]), e["label"], e["field"] in CRITICAL_FIN, 1)
            for e in (yaml.safe_load(p.read_text()) or {}).get(kind, [])]


CRITICAL_FIN = {r[0] for r in PL_ROWS + BS_ROWS if r[3]}

def financials(doc: Doc) -> list[ExtractedFieldRecord]:
    out = _statement(doc, r"Summary of restated (consolidated )?statement of profit and loss", PL_ROWS + _gaap_rows("pl"),
                     unit_map="pl")
    out += _statement(doc, r"Summary of restated (consolidated )?statement of assets and liabilities",
                      BS_ROWS + _gaap_rows("bs"), unit_map="bs")
    if not any(r.field_id.startswith("total_equity@") for r in out):
        out += _equity_subtotal(doc, out)
    out += _statement(doc, r"Summary of restated (consolidated )?statements? of cash flows?", CF_ROWS, unit_map="pl",
                      generic_ok=False)
    return out


def _equity_subtotal(doc: Doc, out: list[ExtractedFieldRecord]) -> list[ExtractedFieldRecord]:
    """Indian GAAP balance sheets print Shareholders' funds as an unlabelled subtotal under Share capital and Reserves
    and surplus. Read it only when, in every period column, it equals Share capital + Reserves (checked in code); the
    citation is the printed rows themselves."""
    import pathlib

    import yaml
    cfg = (yaml.safe_load((pathlib.Path(__file__).resolve().parents[3] / "config" / "gaap_map.yaml").read_text())
           or {}).get("equity_subtotal")
    anchor = next((r for r in out if r.field_id.split("@")[0] in ("cash", "inventories", "trade_receivables",
                                                                  "lt_borrowings", "st_borrowings", "total_assets")
                   and r.source and r.raw_text), None)
    if not cfg or anchor is None:
        return []
    fam = anchor.field_id.split("@")[0]
    pers = [r.period for r in out if r.field_id.split("@")[0] == fam]
    n, p = len(pers), anchor.source.page
    try:
        factor = anchor.value / parse_number(anchor.raw_text).value
    except (ArithmeticError, ValueError, TypeError):
        return []
    pg = doc.page(p)
    nc = has_note_column(pg.text)
    sc, rs = table_row(pg, cfg["share_capital"], n, note_col=nc), table_row(pg, cfg["reserves"], n, note_col=nc)
    if not sc or not rs:
        return []
    t, snip = pg.norm(), normalise(rs[1])
    k = t.find(snip)
    if k < 0:
        return []
    num = r"(\(?-?[\d,]+\.\d{1,2}\)?)"
    m = re.match(r"\s*" + r"\s+".join([num] * n), t[k + len(snip):])
    if not m:
        return []
    subs = [parse_number(x) for x in m.groups()]
    if any(a.value + b.value != c.value for a, b, c in zip(sc[0], rs[0], subs, strict=False)):
        return []
    snippet = t[k: k + len(snip) + m.end()].strip()
    src = doc.cite(p, snippet, section="Shareholders' funds (subtotal)", bbox_needle=rs[2][:30])
    res = []
    for per, c in zip(pers, subs, strict=False):
        r = rec(f"total_equity@{per}", "Total equity (net worth per statement)", FIN, c.value * factor, unit="INR",
                period=per, raw=c.raw, source=src, critical=True, confidence=0.9,
                note="unlabelled Shareholders' funds subtotal; equals Share capital + Reserves and surplus "
                     "(checked in code)")
        r.unit_declared = anchor.unit_declared
        res.append(r)
    return res




def _num(s: str) -> Decimal:
    return parse_number(s).value


def issue_and_capital(doc: Doc) -> list[ExtractedFieldRecord]:
    out: list[ExtractedFieldRecord] = []
    G = "issuer"

    def add(fid, name, group, pattern, *, conv=None, unit=None, critical=True, pages=None, grp=1, snippet_grp=0,
            section=None, period=None):
        hit = first_match(doc, pattern, pages)
        if not hit:
            return
        n, m = hit
        raw = m.group(grp)
        val = conv(raw) if conv else raw.strip()
        out.append(rec(fid, name, group, val, unit=unit, period=period, raw=raw, critical=critical,
                       source=doc.cite(n, m.group(snippet_grp), section=section), confidence=0.93))

    add("company_name", "Issuer name", G, r"(?:100% Book Buil(?:t|ding) (?:Offer|Issue) )?([A-Z][A-Z&.' ]+ (?:\(?INDIA\)? )?LIMITED) "
        r"(?:\(\W?(?:formerly|previously) known as [^)]{3,120}\) )?(?:CORPORATE IDENTI(?:TY|FICATION)|CIN\b)",
        pages=[1], section="Cover page")
    if not any(r.field_id == "company_name" for r in out):  # name followed by the office block instead of the CIN
        add("company_name", "Issuer name", G, r"(?-i:(?:Book Built (?:Offer|Issue) )?([A-Z][A-Z&.']+(?: [A-Z&.'()]+)* LIMITED)) "
            r"(?:\((?:formerly|previously) known as [^)]{3,120}\) )?(?:REGISTERED|CORPORATE IDENTITY|CIN\b)",
            pages=[1], section="Cover page")
    add("cin", "Corporate Identity Number", G,
        # an IPO issuer is a public company: its CIN carries PLC (or GOI / SGC for government companies); a cover
        # also prints the BRLM's and registrar's CINs, which OCR may read first
        r"(?:CORPORATE IDENTI(?:TY|FICATION) NUMBER|\bCIN)\s*:?\s*([LU]\d{5}[A-Z]{2}\d{4}(?:PLC|GOI|SGC)\d{6})",
        pages=[1], section="Cover page")
    add("promoters", "Promoters", G, r"(?:OUR PROMOTERS?|(?:THE )?PROMOTERS? OF OUR COMPANY)(?::| IS| ARE)?\s*(.+?)\s+DETAILS OF (?:THE )?(?:OFFER|ISSUE)",
        pages=[1], section="Cover page")
    if not any(r.field_id == "promoters" for r in out):  # SME: "NAME OF PROMOTER(S) OF THE COMPANY ..."
        add("promoters", "Promoters", G, r"NAME OF (?:THE )?PROMOTERS?(?:\(S\))? OF (?:THE|OUR) COMPANY:?\s*(.+?)\s+"
                                         r"DETAILS OF (?:THE )?(?:OFFER|ISSUE)", pages=[1], section="Cover page")
    if not any(r.field_id == "promoters" for r in out):  # professionally managed issuers state there is no promoter
        add("promoters", "Promoters", G, r"((?:OUR COMPANY IS A PROFESSIONALLY MANAGED COMPANY AND )?(?:OUR COMPANY )?"
                                         r"DOES NOT HAVE AN? IDENTIFIABLE PROMOTERS?)", pages=[1], section="Cover page")
    add("issue_type", "Issue type", "issue", r"(100% Book Buil(?:t|ding) (?:Offer|Issue))", pages=[1], section="Cover page")
    add("face_value", "Face value per share", "issue", r"face value (?:of )?₹\s?(\d+(?:\.\d+)?)(?:/-)? each", conv=_num,
        unit="INR/share", pages=[1], section="Cover page")
    if not any(r.field_id == "face_value" for r in out):  # "The face value of the Equity Shares is ₹ 10 each"
        add("face_value", "Face value per share", "issue",
            r"face value of (?:the |each )?Equity Shares? is ₹\s?(\d+(?:\.\d+)?)(?:/-)? each", conv=_num,
            unit="INR/share", pages=[1], section="Cover page")
    add("ofs_shares", "Offer for sale (shares)", "issue",
        # not a tranche: "... of up to 8,700,000 Equity Shares ... and up to 17,737,236 Equity Shares ..., respectively"
        r"Offer for Sale of (?:up to )?([\d,]+) Equity Shares(?![^.]{0,200}?\band up ?to [\d,]+ Equity Shares)",
        conv=_num, unit="shares", section="Capital Structure")
    add("pre_offer_shares", "Paid-up equity shares before the offer", "capital",
        r"PAID-UP SHARE CAPITAL (?:BEFORE|PRIOR TO) THE (?:OFFER|ISSUE)[*$#^]*\s*(?:\(\d\)\s*)?(?:1\.\s*)?([\d,]+) Equity Shares",
        conv=_num, unit="shares",
        section="Capital Structure")
    if not any(r.field_id == "pre_offer_shares" for r in out):
        add("pre_offer_shares", "Paid-up equity shares before the offer", "capital",
            r"Equity Shares outstanding prior to the Offer(?: \([^)]{0,80}\))? ([\d,]+) Equity Shares", conv=_num,
            unit="shares", section="The Offer")
    add("post_offer_shares", "Paid-up equity shares after the offer", "capital",
        r"PAID-UP (?:SHARE )?CAPITAL AFTER THE (?:OFFER|ISSUE)[*$#^]*\s*(?:\(\d\)\s*)?(?:1\.\s*)?([\d,]+) Equity Shares",
        conv=_num, unit="shares",
        section="Capital Structure")
    add("employee_reservation_shares", "Employee reservation (shares)", "issue",
        r"Employee Reservation Portion of up to ([\d,]+) Equity Shares", conv=_num, unit="shares", critical=False,
        section="Capital Structure")
    # Offer for sale: the cover says there are no selling shareholders ("DETAILS OF OFFER FOR SALE ... NOT APPLICABLE")
    if not any(r.field_id == "ofs_shares" for r in out):
        hit = first_match(doc, r"DETAILS OF (?:THE )?OFFER FOR SALE.{0,200}?\b(NOT APPLICABLE|NIL|NA)\b", [1]) or \
            first_match(doc, r"(?-i:\bOFFER FOR SALE)\s*[-:]?\s*(NOT APPLICABLE)\b(?!\s*(?:Up ?to|\[|₹|\d))", [1])
        if hit:
            n, m = hit
            out.append(rec("ofs_shares", "Offer for sale (shares)", "issue", Decimal(0), unit="shares", raw=m.group(1),
                           source=doc.cite(n, m.group(1), section="Cover page – Offer for sale"), critical=True,
                           confidence=0.9, note="Cover: no offer for sale (fresh issue only)"))
    # Fresh issue: explicit 'Not applicable' on the cover table is itself the fact (OFS-only)
    hit = first_match(doc, r"TYPE(?: OF (?:THE )?(?:OFFER|ISSUE))? FRESH ISSUE SIZE.{0,200}?Offer for Sale Not applicable",
                      [1])
    if hit:
        n, m = hit
        out.append(rec("fresh_issue_shares", "Fresh issue (shares)", "issue", Decimal(0), unit="shares",
                       raw="Not applicable", critical=True, source=doc.cite(n, m.group(0), section="Cover page"),
                       confidence=0.93, note="Cover table states Fresh Issue 'Not applicable' → OFS-only offer"))
    else:
        add("fresh_issue_shares", "Fresh issue (shares)", "issue",
            r"Fresh Issue of (?:up to )?([\d,]+) Equity Shares", conv=_num, unit="shares")
    out += _offer_table(doc)
    # Selling shareholders: promoter / promoter-group OFS shares (needed for post-issue free float)
    p1 = doc.page(1).norm()
    k = 0
    for m in re.finditer(r"(Promoter Group Selling Shareholder|Promoter Selling Shareholder)\s+Up to ([\d,]+) (?:Equity )?Shares", p1):
        k += 1
        out.append(rec(f"promoter_ofs_row_{k:02d}", f"Promoter/group OFS row {k}", "capital", _num(m.group(2)),
                       unit="shares", raw=m.group(2), critical=False, confidence=0.9,
                       source=doc.cite(1, m.group(0), section="Cover page – Selling Shareholders",
                                       bbox_needle=m.group(2))))
    # Shareholding pattern (pre-offer)
    cs = doc.sections.pages("capital_structure")
    hit = first_match(doc, r"\(A\) Promoters and Promoter Group (\d+) ([\d,]+) .{0,40}? ([\d,]+) (\d{1,2}\.\d{2})",
                      range(100, 160))
    if not hit and cs:
        # generic SEBI shareholding pattern row; the share count is printed twice (fully paid-up and total held) and
        # must read the same both times, so a number the text layer split across cells is never taken
        hit = first_match(doc, r"\(A\)\s*Promoters? (?:and|&) Promoter Group (\d+) (\d{1,3}(?:,\d{2,3})+) .{0,40}? "
                               r"(\d{1,3}(?:,\d{2,3})+) (\d{1,2}\.\d{2})", cs)
        if hit and hit[1].group(2) != hit[1].group(3):
            hit = None
    if hit:
        n, m = hit
        out.append(rec("promoter_group_pre_shares", "Promoter & group shares (pre-offer)", "capital",
                       _num(m.group(2)), unit="shares", raw=m.group(2), critical=True,
                       source=doc.cite(n, m.group(0), section="Capital Structure – Shareholding pattern",
                                       bbox_needle="(A) Promoters and Promoter Group"), confidence=0.9))
        out.append(rec("promoter_group_pre_pct", "Promoter & group holding (pre-offer)", "capital",
                       _num(m.group(4)), unit="%", raw=m.group(4), critical=False,
                       source=doc.cite(n, m.group(0), section="Capital Structure – Shareholding pattern",
                                       bbox_needle="(A) Promoters and Promoter Group"), confidence=0.9))
    if not any(r.field_id == "promoter_group_pre_shares" for r in out):
        # fallback: the "Shareholding of our Promoters and Promoter Group" table total (A + B)
        hit = first_match(doc, r"Promoter Group .{0,3000}?Total \(A\)? ?\+ ?\(?B\) ([\d,]{7,}) (\d{1,2}\.\d{2})", range(100, 200))
        if hit:
            n, m = hit
            src = doc.cite(n, m.group(0)[-80:], section="Capital Structure – Promoter & group holding",
                           bbox_needle="Total (A + B)")
            out.append(rec("promoter_group_pre_shares", "Promoter & group shares (pre-offer)", "capital",
                           _num(m.group(1)), unit="shares", raw=m.group(1), critical=True, source=src, confidence=0.88))
            out.append(rec("promoter_group_pre_pct", "Promoter & group holding (pre-offer)", "capital",
                           _num(m.group(2)), unit="%", raw=m.group(2), source=src, confidence=0.88))
    if not any(r.field_id == "promoter_group_pre_shares" for r in out) and cs:
        # the promoter-holding table's plain "Total" row, taken only when the shareholding-pattern row "(A) Promoter
        # & Promoter Group" (whose cells the text layer may split, "6,618,36 3,000") carries the same digits
        hit = first_match(doc, r"Shareholding of (?:our )?Promoters? and (?:the )?Promoter Group.{0,3000}?"
                               r"\bTotal ([\d,]{7,})\*? (\d{1,3}\.\d{2})", cs)
        row = first_match(doc, r"\(A\)\s*Promoters? (?:and|&) Promoter Group (.{0,300}?)\(B\)", cs)
        if hit and row:
            digits = re.sub(r"\D", "", row[1].group(1))
            n, m = hit
            if digits.count(re.sub(r"\D", "", m.group(1))) >= 2:
                src = doc.cite(n, m.group(0)[-60:], section="Capital Structure – Promoter & group holding",
                               bbox_needle="Total")
                out.append(rec("promoter_group_pre_shares", "Promoter & group shares (pre-offer)", "capital",
                               _num(m.group(1)), unit="shares", raw=m.group(1), critical=True, source=src,
                               confidence=0.86, note=f"Equals the shareholding-pattern row (A) on page {row[0]}"))
    if not any(r.field_id == "promoter_group_pre_shares" for r in out) and cs:
        # Row (A) "Promoters and Promoter Group" whose count cells the text layer split ("245,45 4,368") but one cell
        # (e.g. dematerialised shares) prints whole: take that whole figure, and only when it equals the sentence
        # "our Promoters hold X ... members of Promoter Group (other than our Promoters) hold Y" (X + Y, checked in code)
        hit = first_match(doc, r"our Promoters hold ([\d,]{5,}) Equity Shares.{0,80}? members of (?:the |our )?Promoter Group"
                               r" \(other than our Promoters\) hold ([\d,]{5,}) Equity Shares", cs)
        row = first_match(doc, r"\(A\)\s*Promoters? (?:and|&) Promoter Group (.{0,300}?)\(B\)", cs)
        if hit and row:
            total = _num(hit[1].group(1)) + _num(hit[1].group(2))
            n, m = row
            whole = next((t for t in re.findall(r"(?<![\d,])\d{1,3}(?:,\d{2,3})+(?![\d,])", m.group(1))
                          if _num(t) == total), None)
            if whole:
                out.append(rec("promoter_group_pre_shares", "Promoter & group shares (pre-offer)", "capital",
                               _num(whole), unit="shares", raw=whole, critical=True,
                               source=doc.cite(n, m.group(0), section="Capital Structure – Shareholding pattern",
                                               bbox_needle="(A)"), confidence=0.86,
                               note=f"Row (A) figure {whole} equals promoters {hit[1].group(1)} + promoter group "
                                    f"{hit[1].group(2)} stated on page {hit[0]} (checked in code)"))
    hit = first_match(doc, r"\(C2\) Shares held by Employee Trusts (\d+) ([\d,]+)", range(100, 160))
    if hit:
        n, m = hit
        out.append(rec("employee_trust_shares", "Shares held by employee trusts (non-public)", "capital",
                       _num(m.group(2)), unit="shares", raw=m.group(2), critical=False,
                       source=doc.cite(n, m.group(0), section="Capital Structure – Shareholding pattern",
                                       bbox_needle="Shares held by Employee Trusts"), confidence=0.9))
    hit = first_match(doc, r"\(B\) Public (\d+) ([\d,]+) .{0,40}? (\d{1,2}\.\d{2})", range(100, 160))
    if hit:
        n, m = hit
        out.append(rec("public_pre_pct", "Public holding (pre-offer)", "capital", _num(m.group(3)), unit="%",
                       raw=m.group(3), source=doc.cite(n, m.group(0), section="Capital Structure – Shareholding pattern",
                                                        bbox_needle="(B) Public"), confidence=0.9))
    # Offer structure (allocation %): this issue's own figures from the Issue/Offer Structure table first (an SME table
    # prints e.g. "Not more than 1.06% of the Net Issue" where the cover repeats the regulatory "not more than 50%")
    split = _allocation_row(doc)
    out += split or _issue_structure_split(doc)
    for fid, name, rx in [
        ("qib_portion_pct", "QIB portion of net offer", r"Not (?:more|less) than (\d{1,2})% of the (?:Net )?(?:Offer|Issue) shall be (?:available for )?allocat\w* (?:on a proportionate basis )?to (?:QIBs|Qualified Institutional Buyers)"),
        ("nii_portion_pct", "NII portion of net offer", r"Not less than (\d{1,2})% of the Net (?:Offer|Issue) shall be available for allocation (?:on a proportionate basis )?to (?:Non-Institutional|NIBs|NIIs)"),
        ("rii_portion_pct", "Retail portion of net offer", r"Not less than (\d{1,2})% of the Net (?:Offer|Issue) shall be available for allocation to (?:Retail|RIBs|RIIs|Individual Investors)"),
    ]:
        if any(r.field_id == fid for r in out):  # read from this issue's Issue Structure table above
            continue
        add(fid, name, "issue", rx, conv=_num, unit="%", critical=fid == "qib_portion_pct", section="Offer structure")
    add("anchor_pct_of_qib", "Anchor share of QIB portion (max)", "issue",
        r"allocate up to (\d{1,2})% of the QIB Portion to Anchor Investors", conv=_num, unit="%", critical=False)
    add("listing_exchanges", "Proposed listing", "issue",
        r"proposed to be listed on (?:the Stock Exchanges,? being )?(BSE Limited .{0,20}?and National Stock Exchange of India Limited|BSE and NSE|NSE and BSE)",
        critical=False, pages=range(1, 6))
    if not any(r.field_id == "listing_exchanges" for r in out):  # SME platforms
        add("listing_exchanges", "Proposed listing", "issue",
            r"proposed to be listed on the ((?:SME|Emerge) Platform of (?:the )?National Stock Exchange of India(?: Limited)?"
            r"|SME Platform of BSE(?: Limited)?|BSE SME(?: Platform)?)", critical=False, pages=range(1, 6))
    hit = first_match(doc, r"BOOK RUNNING LEAD MANAGERS NAMES? AND LOGOS?.+?REGISTRAR TO THE OFFER", range(1, 6))
    if hit:
        n, m = hit
        seg = re.sub(r"\(formerly known as [^)]*\)", " ", m.group(0)).replace("E-MAIL", " ").replace("E-mail", " ")
        names = re.findall(r"([A-Z][A-Za-z&.]+(?: [A-Z][A-Za-z&.]+){0,4} Limited)", seg)
        names = [x for x in dict.fromkeys(names) if x.split()[0] not in {"MAIL", "NAME", "LOGO"} and _distinctive(x)]
        if names:
            out.append(rec("brlms", "Book running lead managers", "issue", "; ".join(names), raw=m.group(0)[:300],
                           source=doc.cite(n, names[0], section="Cover page – BRLMs"), critical=True, confidence=0.9))
    if not any(r.field_id == "brlms" for r in out):  # cover table "NAME OF THE BOOK RUNNING LEAD MANAGER ... REGISTRAR"
        out += _brlm_table(doc)
    if not any(r.field_id == "brlms" for r in out):
        hit = first_match(doc, r"BOOK RUNNING LEAD MANAGERS?\b(?! ?\(\“|\s*”).+?REGISTRAR TO THE (?:OFFER|ISSUE)", range(1, 4))
        if hit:
            n, m = hit
            seg = re.sub(r"\((?:formerly|previously) known as [^)]*\)", " ", m.group(0))
            names = re.findall(r"([A-Z][A-Za-z&.]*(?: (?:&|[A-Z][A-Za-z&.()]*)){0,5} Limited)", seg)
            names = [re.sub(r"^(?:(?:E-?MAIL|EMAIL|MAIL|AND|TELEPHONE|CONTACT|PERSON|PERSONS?\(S\)|NAME|LOGO|OF|THE|BOOK|"
                            r"RUNNING|LEAD|MANAGERS?)\s+)+",
                            "", x) for x in dict.fromkeys(names)]
            names = [x for x in names if x and x.split()[0] not in {"MAIL", "NAME", "LOGO", "Name", "Logo"}
                     and _distinctive(x) and not _NOT_BRLM.search(x)]
            if names:
                out.append(rec("brlms", "Book running lead managers", "issue", "; ".join(names), raw=m.group(0)[:300],
                               source=doc.cite(n, names[0], section="Cover page – BRLMs"), critical=True,
                               confidence=0.88))
    add("registrar", "Registrar to the offer", "issue",
        r"(?:NAME AND LOGO OF THE |NAME OF (?:THE )?)REGISTRAR CONTACT PERSON TELEPHONE AND E-?MAIL ([A-Z][A-Za-z&. ]+? Limited)", critical=False,
        pages=range(1, 6), section="Cover page – Registrar")
    if not any(r.field_id == "registrar" for r in out):  # "NAME OF THE REGISTRAR AND LOGO CONTACT PERSON CONTACT DETAILS"
        add("registrar", "Registrar to the offer", "issue",
            r"(?:DETAILS OF THE REGISTRAR TO THE (?:OFFER|ISSUE) Name of the Registrar|NAME OF THE REGISTRAR AND LOGO)"
            r" Contact Person (?:Telephone and E-?mail|Contact Details) ([A-Z][A-Za-z&. ]+? Limited)", critical=False,
            pages=range(1, 6), section="Cover page – Registrar")
    # Dates
    add("anchor_bid_date", "Anchor investor bidding date", "issue",
        r"ANCHOR INVESTOR (?:BIDDING DATE|BID ?/ ?(?:OFFER|ISSUE) (?:OPENS AND CLOSES ON|PERIOD))\*?\s*:?\s*(\w+day,? \w+ \d{1,2},? \d{4})", critical=False, pages=range(1, 6))
    add("bid_open_date", "Bid/offer opening date", "issue",
        r"BID ?/ ?(?:OFFER|ISSUE) OPEN(?:S|ING DATE)? ON\*?\s*:?\s*(\w+day,? \w+ \d{1,2},? \d{4})", critical=True)
    add("bid_close_date", "Bid/offer closing date", "issue",
        r"BID ?/ ?(?:OFFER|ISSUE) CLOS(?:ES|ING DATE)? ON(?:\(\d\))?\*?\s*:?\s*(\w+day,? \w+ \d{1,2},? \d{4})", critical=True)
    # SME: the market maker's reserved portion, from its glossary definition only
    add("market_maker_shares", "Market maker reservation (shares)", "issue",
        r"Market Maker Reservation Portion\W{0,3} The [Rr]eserved [Pp]ortion of (?:up to )?([\d,]+) Equity Shares",
        conv=_num, unit="shares", critical=False, section="Definitions and abbreviations")
    # indicative timetable ("Offer Procedure"/"Terms of the Offer") and the anchor lock-in ("Capital Structure"):
    # the inputs to the anchor lock-in expiry dates
    add("allotment_date_indicative", "Finalisation of Basis of Allotment (indicative)", "issue",
        r"Finalisation of Basis of Allotment with the Designated Stock Exchange,? On or about (\w+day,? \w+ \d{1,2},? \d{4})",
        critical=False, section="Indicative timetable")
    add("listing_date_indicative", "Commencement of trading (indicative)", "issue",
        r"Commencement of trading of the Equity Shares on the Stock Exchanges,? On or about (\w+day,? \w+ \d{1,2},? \d{4})",
        critical=False, section="Indicative timetable")
    hit = first_match(doc, r"(\d{1,3})% of the Equity Shares Allotted to Anchor Investors (?:under|in) the Anchor Investor "
                           r"Portion shall be locked-in for a period (?:of )?(\d{2,3}) days from the date of Allotment,? and "
                           r"the remaining (\d{1,3})% of the Equity Shares Allotted to Anchor Investors (?:under|in) the Anchor "
                           r"Investor Portion shall be locked-in for a period (?:of )?(\d{2,3}) days from the date of Allotment")
    if hit:
        n, m = hit
        src = doc.cite(n, m.group(0), section="Capital Structure – anchor lock-in", bbox_needle="Allotted to Anchor Investors")
        for fid, name, g, unit in (("anchor_lockin_a_pct", "Anchor lock-in tranche A (% of anchor shares)", 1, "%"),
                                   ("anchor_lockin_a_days", "Anchor lock-in tranche A (days from allotment)", 2, "days"),
                                   ("anchor_lockin_b_pct", "Anchor lock-in tranche B (% of anchor shares)", 3, "%"),
                                   ("anchor_lockin_b_days", "Anchor lock-in tranche B (days from allotment)", 4, "days")):
            out.append(rec(fid, name, "issue", _num(m.group(g)), unit=unit, raw=m.group(g), source=src, critical=False,
                           confidence=0.93))
    return out


def basis_for_offer_price(doc: Doc) -> list[ExtractedFieldRecord]:
    out: list[ExtractedFieldRecord] = []
    sec = doc.sections.pages("basis_price")
    pages = sec or doc.find_pages(r"BASIS (?:FOR|OF) (?:THE )?(?:OFFER|ISSUE) PRICE", flags=0, start=60, end=260)
    rng = range(pages[0], min(pages[0] + 6, len(doc.pages) + 1)) if pages else range(130, 160)
    hit = first_match(doc, r"P/E Ratio#?\s+(?:Highest\s+([\d.]+)\s+)?Lowest\s+([\d.]+)\s+Average\s+([\d.]+)", rng) or \
        first_match(doc, r"P/ ?E\b[^0-9]{0,80}?Highest\s+([\d.]+)\s+Lowest\s+([\d.]+)\s+Average\s+([\d.]+)", rng) or \
        first_match(doc, r"P/ ?E\b[^0-9]{0,120}?Highest\s+([\d.]+)\b(?:(?!Average).){0,80}?Lowest\s+([\d.]+)\s+"
                         r"(?:Average|Industry Composite|Industry Average)\s+([\d.]+)", rng) or \
        first_match(doc, r"P/ ?E\b[^0-9]{0,160}?Highest\s+(\d+\.\d+)\b(?:(?!Average).){0,80}?Lowest\s+(\d+\.\d+)\b"
                         r"(?:(?!Average|Highest).){0,80}?(?:Industry )?(?:Average|Composite)\s+(\d+\.\d+)", rng)
    if hit:
        n, m = hit
        src = doc.cite(n, m.group(0), section="Basis for Offer Price – Industry P/E", bbox_needle="Average")
        out.append(rec("peer_pe_avg", "Industry peer P/E (average)", "valuation", _num(m.group(3)), unit="x",
                       raw=m.group(3), source=src, critical=True, confidence=0.92))
        out.append(rec("peer_pe_low", "Industry peer P/E (lowest)", "valuation", _num(m.group(2)), unit="x",
                       raw=m.group(2), source=src, confidence=0.92))
    # RoNW: the weighted table rows "<period> <RoNW> <weight 3/2/1>", period printed as "March 31, 2026",
    # "Fiscal 2026" or "FY2026"; years are read from the table, never assumed
    blk = first_match(doc, r"Return on Net Worth .{0,1500}?Weighted", rng)
    if blk:
        n, b = blk
        for rm in re.finditer(r"((?:March 31, |Fiscal |FY ?)(\d{4})(?:-(\d{2}))?\*? (\(?[\d.]+\)?)%? ([123]))(?=\s)",
                              b.group(0)):
            fy = f"FY{int(rm.group(2)) + 1}" if rm.group(3) else "FY" + rm.group(2)  # "FY 2025-26" is fiscal 2026
            out.append(rec(f"ronw_reported@{fy}", "RoNW (as reported, certified)", FIN, _num(rm.group(4)), unit="%",
                           period=fy, raw=rm.group(4), confidence=0.9,
                           source=doc.cite(n, rm.group(1), section="Basis for Offer Price – RoNW",
                                           bbox_needle="Return on Net Worth")))
    hit = first_match(doc, r"Net Asset Value .{0,400}?((?:As (?:on|at)|(?:Financial )?Year ended) March 31, (\d{4})) "
                           r"(\d[\d,]*\.\d{1,2})\b", rng)
    if hit:
        n, m = hit
        out.append(rec("nav_per_share@FY" + m.group(2), "NAV per share", "valuation", _num(m.group(3)),
                       unit="INR/share", period="FY" + m.group(2), raw=m.group(3), confidence=0.9,
                       source=doc.cite(n, f"{m.group(1)} {m.group(3)}", section="Basis for Offer Price – NAV",
                                       bbox_needle="Net Asset Value")))
    # peers: one verbatim-cited fact per peer row (P/E as printed); the set and average are derived/cross-checked
    peers_hit = first_match(doc, r"Comparison of accounting ratios with listed industry peers Name of the", range(rng.start, rng.stop + 3))
    if peers_hit:
        n, _ = peers_hit
        t = doc.page(n).norm()
        word = r"(?:[A-Z(][A-Za-z().&]*|and|of)"
        rx = (rf"((?:{word} ){{1,7}}Limited) (Consolidated|Standalone) ([\d,]+\.\d{{2}}) (\d+\.\d{{2}}) "
              r"([\d,]+\.\d{2}) ([\d,]+\.\d{2})")
        for k, pm in enumerate(re.finditer(rx, t), 1):
            name = pm.group(1).strip()
            out.append(rec(f"peer_pe_row_{k:02d}", f"Peer P/E: {name}", "valuation", _num(pm.group(6)), unit="x",
                           raw=pm.group(6), confidence=0.9,
                           source=doc.cite(n, pm.group(0), section="Basis for Offer Price – listed peers",
                                           bbox_needle=name.split()[0])))
    return out


def section_map(doc: Doc) -> dict[str, int]:
    """Section title -> PDF page, from the table of contents (printed folios mapped to PDF pages)."""
    toc: dict[str, int] = {}
    for p in doc.pages[:10]:
        for m in re.finditer(r"([A-Z][A-Z ,&'’-]{5,}?) \.{5,} (\d{1,4})", p.norm()):
            toc.setdefault(m.group(1).strip(), int(m.group(2)))
    offsets = [p.number - int(p.printed_folio) for p in doc.pages if p.printed_folio and p.printed_folio.isdigit()]
    if not toc or not offsets:
        return {}
    off = max(set(offsets), key=offsets.count)
    if offsets.count(off) < max(5, len(offsets) // 2):  # no consistent folio numbering: don't guess an offset
        return {}
    smap = {}
    for title, folio in toc.items():
        pdf = folio + off
        # the section may start a page later than the TOC folio; confirm by heading text
        for cand in (pdf, pdf + 1, pdf - 1):
            if 1 <= cand <= len(doc.pages) and title.split()[-1] in doc.page(cand).norm():
                smap[title] = cand
                break
        else:
            if 1 <= pdf <= len(doc.pages):
                smap[title] = pdf
    return smap


def objects_and_profile(doc: Doc) -> list[ExtractedFieldRecord]:
    out: list[ExtractedFieldRecord] = []
    osec = doc.sections.pages("objects")
    orng = range(osec[0], min(osec[0] + 4, len(doc.pages) + 1)) if osec else range(100, 200)
    hit = first_match(doc, r"OBJECTS OF THE OFFER (The objects of the Offer are .+?\.) ", orng, flags=0)
    if hit and _substantive(hit[1].group(1)):
        n, m = hit
        out.append(rec("objects_of_offer", "Objects of the offer", "objects", m.group(1), raw=m.group(1),
                       source=doc.cite(n, m.group(1), section="Objects of the Offer"), critical=True, confidence=0.9))
    else:
        # fresh issue: "Our Company proposes to utilise the Net Proceeds ... towards funding the following objects: 1. ..."
        # a list number ("1. Investment ...") is not the end of the sentence
        hit = first_match(doc, r"proposes to utili[sz]e the Net Proceeds[^:]{0,120}?following (?:stated )?object(?:s|ives)[^:]{0,80}?: "
                               r"((?:[^.]|\.(?=\d)|\.(?= [a-z])|(?<= \d)\.|(?<=^\d)\.)+?(?<![ :]\d)\.)(?= [A-Z(“\x22]|$)", orng, flags=0)
        if not hit:
            hit = first_match(doc, r"Net Proceeds\W{0,3}\)? (?:are|is) proposed to be utili[sz]ed in the following manner: "
                                   r"(?:[➢•▪●\-]\s*)?((?:[^.]|\.(?=\d))+?\.)", orng, flags=0)
        if not hit:
            hit = first_match(doc, r"proposes to utili[sz]e the Net Proceeds(?: from the Fresh Issue)? towards "
                                   r"(?!(?:funding )?the following)((?:[^.]|\.(?=\d))+?\.)", orng, flags=0)
        if hit and _substantive(hit[1].group(1)):
            n, m = hit
            out.append(rec("objects_of_offer", "Objects of the offer", "objects", m.group(1), raw=m.group(1),
                           source=doc.cite(n, m.group(1), section="Objects of the Offer"), critical=True,
                           confidence=0.88))
    # Does the company get money? Only "not receive ... from the Offer" (not "from the Offer for Sale") means No;
    # a stated use of Net Proceeds means Yes.
    hit = first_match(doc, r"(Our Company will not receive any (?:proceeds|amount) from the Offer(?! for Sale)[^.]*\.)",
                      orng)
    if hit:
        n, m = hit
        out.append(rec("company_receives_proceeds", "Company receives offer proceeds", "objects", "No",
                       raw=m.group(1), source=doc.cite(n, m.group(1), section="Objects of the Offer"),
                       critical=True, confidence=0.93))
    else:
        hit = first_match(doc, r"(Our Company proposes to utili[sz]e the Net Proceeds(?:[^:]{0,120}?following objects| from"
                               r" the Fresh Issue towards)|Net Proceeds\W{0,3}\)? (?:are|is) proposed to be utili[sz]ed)", orng)
        if hit:
            n, m = hit
            out.append(rec("company_receives_proceeds", "Company receives offer proceeds", "objects", "Yes",
                           raw=m.group(1), source=doc.cite(n, m.group(1), section="Objects of the Offer"),
                           critical=True, confidence=0.9, note="Fresh issue: Net Proceeds go to the Company"))
    smap = section_map(doc)
    start = smap.get("OUR BUSINESS")
    if start:
        for pno in range(start, min(start + 4, len(doc.pages) + 1)):
            t = doc.page(pno).norm()
            m = re.search(r"\b(?:Overview|OVERVIEW) ([A-Z].{60,}?\.(?: [A-Z][^.]{30,}?\.){1,2})", t)
            if m and re.match(r"Our Company was (?:originally )?incorporated", m.group(1)):
                m = None  # the incorporation history, not what the business does: leave it to the reviewer
            if m:
                out.append(rec("business_summary", "Business summary", "issuer", m.group(1), raw=m.group(1),
                               confidence=0.85, source=doc.cite(pno, m.group(1), section="Our Business – Overview",
                                                                bbox_needle=m.group(1)[:60])))
                break
    ind = smap.get("INDUSTRY OVERVIEW")
    end = smap.get("OUR BUSINESS", (ind or 0) + 80)
    if ind:
        for pno in range(ind, min(end, len(doc.pages) + 1)):
            t = doc.page(pno).norm()
            m = re.search(INDUSTRY_RX, t)
            if m:
                out.append(rec("industry_summary", "Industry summary (market size/growth)", "issuer", m.group(1),
                               raw=m.group(1), confidence=0.8,
                               source=doc.cite(pno, m.group(1), section="Industry Overview",
                                               bbox_needle=m.group(1)[:60])))
                break
    # Top risk factors: numbered headings in the Risk Factors section
    rf = doc.sections.pages("risk_factors")[:1] or doc.find_pages(r"^\d+ RISK FACTORS", flags=0, start=15, end=80) or \
        doc.find_pages(r"RISK FACTORS", flags=0, start=20, end=60)
    if rf:
        # sequential parser: accept headings numbered 1, 2, 3 ... in document order (robust to any first word)
        expected, k, ir_page, last_p = 1, 0, None, None
        end = min(rf[0] + 25, len(doc.pages) + 1)
        ir_rx = re.compile(r"\bINTERNAL RISK(?:S| FACTORS)?\b", re.I)
        # numbered lists before the "Internal Risks" heading (the SEBI materiality criteria, definitions) are not
        # risks: when the section has that heading, numbering starts after it, whichever page it is on
        first_ir = next((p for p in range(rf[0], min(rf[0] + 8, end)) if ir_rx.search(doc.page(p).norm())), None)
        for p in range(first_ir or rf[0], end):
            txt_p = doc.page(p).norm()
            if k == 0 and ir_page is not None and p > ir_page + 1:
                break  # risk 1 starts right under "Internal Risks"; a later "1." is a cross-reference (OCR lost the number)
            if k > 0 and last_p is not None and p > last_p + 3:
                break  # risk k+1 follows risk k within a few pages; a "k+1." further on is something else
            if k == 0:
                ir = ir_rx.search(txt_p)
                if ir:
                    txt_p = txt_p[ir.end():]
                    ir_page = p if ir_page is None else ir_page
            # "2.We depend ..." (no space) and decimals inside the heading ("derive 41.31% of ...") are allowed
            for m in re.finditer(r"(?:^|\s)(\d{1,2})\.\s*([A-Z](?:[^.]|\.(?=\d)){30,600}?(?:\.(?!\d)|\s*$))", txt_p):  # or runs onto the next page
                if int(m.group(1)) != expected:
                    continue
                txt = m.group(2)
                if re.search(r"\s\d{1,2}\.$", txt):
                    continue  # the match ran into the next item's number ("... dated March 2, 2023 3."): a fragment
                k += 1
                expected += 1
                last_p = p
                out.append(rec(f"risk_{k:02d}", f"Risk factor #{k}", "risk", txt, raw=txt, confidence=0.85,
                               source=doc.cite(p, txt[:160], section="Risk Factors", bbox_needle=txt[:50]),
                               critical=k <= 3))
                if k >= 10:
                    break
            if k >= 10:
                break
    return out


_S = r"(?:[^.]|\.(?=\d))"  # sentence character: a full stop only inside a decimal number
# first sentence in Industry Overview that sizes an Indian market and gives a CAGR
INDUSTRY_RX = re.compile(rf"([A-Z]{_S}{{0,250}}?\b(?:Indian|India's|India)\b{_S}{{0,150}}?\bmarket\b{_S}{{0,250}}?"
                         rf"\bCAGR\b{_S}{{0,200}}?\.)(?!\d)")
RATING_RX = re.compile(r"Long[- ]term (?:credit |bank facilit(?:y|ies) |issuer )?ratings?\s*:?\s*"
                       r"((?:CRISIL|ICRA|CARE|IND|India Ratings|ACUITE|Acuite|Infomerics|INFOMERICS|BWR|Brickwork)\s?"
                       r"\[?(?:AAA|AA|A|BBB|BB|B|C|D)[+\-−]?\]?)\s?(?:/|\()\s?(Stable|Positive|Negative|Developing)")


def credit_rating(doc: Doc) -> list[ExtractedFieldRecord]:
    """Latest long-term rating disclosed in the RHP (first column of a ratings table, or a stated rating)."""
    hit = first_match(doc, RATING_RX.pattern, flags=0)
    if not hit:
        return []
    n, m = hit
    src = doc.cite(n, m.group(0), section="Credit rating (as disclosed)", bbox_needle=m.group(1))
    note = "Long-term rating as disclosed in the RHP; reviewer to confirm it is the rating the policy refers to"
    return [rec("issuer_rating", "Issuer long-term rating", "issuer", m.group(1), raw=m.group(1), source=src,
                confidence=0.85, note=note),
            rec("issuer_rating_outlook", "Rating outlook", "issuer", m.group(2), raw=m.group(2), source=src,
                confidence=0.85, note=note)]


def prospectus_pricing(doc: Doc) -> list[ExtractedFieldRecord]:
    """Price band / lot from the price-band ad or (fallback) the final Prospectus."""
    out = []
    hit = first_match(doc, r"Floor Price of ₹\s?([\d,.]+) per Equity Share .{0,40}?to the Cap Price of ₹\s?([\d,.]+)",
                      range(1, 40))
    if hit:
        n, m = hit
        src = doc.cite(n, m.group(0), section="Definitions – Price Band", bbox_needle="Price Band")
        out.append(rec("price_band_low", "Price band – floor", "issue", _num(m.group(1)), unit="INR/share",
                       raw=m.group(1), source=src, critical=True, confidence=0.95))
        out.append(rec("price_band_high", "Price band – cap", "issue", _num(m.group(2)), unit="INR/share",
                       raw=m.group(2), source=src, critical=True, confidence=0.95))
    hit = first_match(doc, r"Bid Lot (\d+) Equity Shares", range(1, 40))
    if hit:
        n, m = hit
        out.append(rec("lot_size", "Bid lot (shares)", "issue", _num(m.group(1)), unit="shares", raw=m.group(1),
                       source=doc.cite(n, m.group(0), section="Definitions – Bid Lot"), critical=True, confidence=0.95))
    hit = first_match(doc, r"P/E at the Floor Price .{0,120}?Based on diluted EPS for Fiscal (\d{4}) ([\d.]+) ([\d.]+)",
                      range(100, 200))
    if hit:
        n, m = hit
        src = doc.cite(n, m.group(0), section="Basis for Offer Price – P/E (certified)", bbox_needle="diluted EPS")
        out.append(rec("pe_floor_certified", "P/E at floor (issuer-certified)", "valuation", _num(m.group(2)),
                       unit="x", raw=m.group(2), source=src, confidence=0.95))
        out.append(rec("pe_cap_certified", "P/E at cap (issuer-certified)", "valuation", _num(m.group(3)), unit="x",
                       raw=m.group(3), source=src, confidence=0.95))
    hit = first_match(doc, r"Market Capitali[sz]ation to Revenue For Fiscal (\d{4}) ([\d.]+) ([\d.]+)", range(60, 120))
    if hit:
        n, m = hit
        out.append(rec("mcap_to_revenue_certified", "Market cap / revenue at offer price (issuer)", "valuation",
                       _num(m.group(3)), unit="x", raw=m.group(3), confidence=0.9,
                       source=doc.cite(n, m.group(0), section="The Offer – valuation", bbox_needle="Market Capitalization")))
    return out


def anchor_letter(doc: Doc) -> list[ExtractedFieldRecord]:
    out: list[ExtractedFieldRecord] = []
    G = "anchor"
    hit = first_match(doc, r"allocation of ([\d,]+) Equity Shares in aggregate, to Anchor Investors at the Anchor Investor "
                           r"Allocation Price of ₹\s?([\d,.]+)")
    if hit:
        n, m = hit
        src = doc.cite(n, m.group(0), section="Anchor allocation", bbox_needle="Anchor Investor Allocation Price")
        out.append(rec("anchor_shares", "Anchor shares allocated", G, _num(m.group(1)), unit="shares",
                       raw=m.group(1), source=src, critical=True, confidence=0.95))
        out.append(rec("anchor_price", "Anchor allocation price", G, _num(m.group(2)), unit="INR/share",
                       raw=m.group(2), source=src, critical=True, confidence=0.95))
    hit = first_match(doc, r"in consultation with (.+?) \(collectively, the \"BRLMs\"\)")
    if hit:
        n, m = hit
        out.append(rec("brlms", "Book running lead managers", "issue", m.group(1), raw=m.group(1),
                       source=doc.cite(n, m.group(0)[:200], section="Anchor letter"), critical=True, confidence=0.9))
    hit = first_match(doc, r"Out of the total allocation of ([\d,]+) Equity Shares to the Anchor Investors, ([\d,]+) Equity "
                           r"Shares \(i\.e\. ([\d.]+)% of the total allocation to Anchor Investors\) were allocated to (\d+) "
                           r"domestic Mutual Funds applied through a total of (\d+) schemes")
    if hit:
        n, m = hit
        src = doc.cite(n, m.group(0), section="Anchor letter – MF statement", bbox_needle="Out of the total allocation")
        for fid, name, g, unit in (("anchor_mf_shares_stated", "Anchor shares to domestic MFs (stated)", 2, "shares"),
                                   ("anchor_mf_pct_stated", "MF share of anchor book (stated)", 3, "%"),
                                   ("anchor_mf_count_stated", "Domestic MFs in anchor book (stated)", 4, "count"),
                                   ("anchor_mf_schemes_stated", "MF schemes in anchor book (stated)", 5, "count")):
            out.append(rec(fid, name, G, _num(m.group(g)), unit=unit, raw=m.group(g), source=src, confidence=0.95))
    # investor table rows: "<n>. <NAME> <shares> <pct>% 700.00 <amount>"; a second, scheme-wise MF schedule
    # follows the marker below and is captured separately (anchor_mf_row_*)
    rx = re.compile(r"(\d{1,3})\. ([A-Z][A-Z0-9&.,'()/\- ]+?) ([\d,]{3,}) (\d{1,2}\.\d{2})% ([\d,]+\.\d{2}) ([\d,]+\.\d{2})")
    marker = "scheme-wise details of the Mutual Funds"
    in_mf = False
    main: dict[int, tuple] = {}
    mf: dict[int, tuple] = {}
    for p in doc.pages:
        t = p.norm()
        cut = t.find(marker) if not in_mf else 0
        for m in rx.finditer(t):
            target = mf if (in_mf or (cut >= 0 and m.start() > cut)) else main
            target.setdefault(int(m.group(1)), (m.group(2).strip(), _num(m.group(3)), _num(m.group(4)), p.number,
                                                m.group(0)))
        if cut >= 0:
            in_mf = True
    for prefix, table, label in (("anchor_row", main, "Anchor"), ("anchor_mf_row", mf, "MF scheme")):
        for no in sorted(table):
            name, sh, pct, pno, snip = table[no]
            out.append(rec(f"{prefix}_{no:02d}", f"{label} #{no}: {name}", "anchor_table", sh, unit="shares",
                           raw=snip.split(" ")[-4] if False else None, confidence=0.9, note=f"pct={pct}",
                           source=doc.cite(pno, snip, section="Anchor allocation table", bbox_needle=name[:40])))
    return out


def exchange_notice(doc: Doc) -> list[ExtractedFieldRecord]:
    hit = first_match(doc, r"([\d,]+) equity shares have been subscribed today at Rs\.\s?([\d,.]+)")
    if not hit:
        return []
    n, m = hit
    src = doc.cite(n, m.group(0), section="Exchange notice")
    return [rec("anchor_shares", "Anchor shares allocated", "anchor", _num(m.group(1)), unit="shares", raw=m.group(1),
                source=src, critical=True, confidence=0.95),
            rec("anchor_price", "Anchor allocation price", "anchor", _num(m.group(2).rstrip("/-")), unit="INR/share",
                raw=m.group(2), source=src, critical=True, confidence=0.95)]


def _isolated(doc: Doc, *groups) -> list[ExtractedFieldRecord]:
    """Run each extractor group on its own: a failure in one section is recorded, never fatal to the run."""
    out: list[ExtractedFieldRecord] = []
    for g in groups:
        try:
            out += g(doc)
        except Exception as e:  # noqa: BLE001 - any parser failure on an unseen layout must degrade to NOT FOUND
            doc.errors.append(f"{g.__name__}: {type(e).__name__}: {e}")
    return out


_PCT = r"(\d{1,2}(?:\.\d{1,2})?)\s?%"


_ALLOC_LABEL = re.compile(r"Percentage of (?:the )?(?:Net )?(?:Issue|Offer)(?: Size)?(?:\s?/\s?Net (?:Issue|Offer))? "
                          r"available for (?:allotment ?/ ?)?allocation", re.I)
_NET_PCT = re.compile(r"(\d{1,2}(?:\.\d{1,2})?)\s?% (?:than )?of (?:the )?Net (?:Issue|Offer)(?! ?QIB)", re.I)


def _allocation_row(doc: Doc) -> list[ExtractedFieldRecord]:
    """The Issue Structure table's "Percentage of Issue Size available for allocation" row, read left to right: the
    figures stated as a share of the Net Issue/Offer are, in SEBI's fixed column order, QIB, Non-Institutional and
    Retail/Individual (a Market Maker column is stated against the whole Issue Size and so is skipped). Taken only when
    the three add up to 100% (checked in code, ±0.05 for rounding); otherwise nothing is read from this row."""
    for n in range(40, len(doc.pages) + 1):
        t = doc.page(n).norm()
        m = _ALLOC_LABEL.search(t)
        if not m:
            continue
        nxt = doc.page(n + 1).norm() if n + 1 <= len(doc.pages) else ""
        seg = (t + " " + nxt)[m.end(): m.end() + 3000]
        hits = list(_NET_PCT.finditer(seg))[:3]
        if len(hits) < 3:
            continue
        vals = [_num(h.group(1)) for h in hits]
        if abs(sum(vals) - 100) > Decimal("0.05"):
            continue
        out = []
        for (fid, name), h, v in zip((("qib_portion_pct", "QIB portion of net offer"),
                                      ("nii_portion_pct", "NII portion of net offer"),
                                      ("rii_portion_pct", "Retail portion of net offer")), hits, vals, strict=True):
            at = m.end() + h.start()
            page = n if at < len(t) else n + 1
            out.append(rec(fid, name, "issue", v, unit="%", raw=h.group(1), critical=fid == "qib_portion_pct",
                           confidence=0.92, source=doc.cite(page, h.group(0), section="Issue Structure"),
                           note=f"Issue Structure allocation row: QIB + NII + Retail = {sum(vals)}% (checked in code)"))
        return out
    return []


def _issue_structure_split(doc: Doc) -> list[ExtractedFieldRecord]:
    """QIB / NII / Retail-or-Individual shares of the net issue from the Issue (Offer) Structure table. Each figure is
    read from its own column wording; the retail column without its own wording is taken only as the next
    "Not less than X% of the Net Issue" after the NII column on the same page (the order SEBI's table format fixes)."""
    start = next((n for n in range(40, len(doc.pages) + 1)
                  if re.match(r"\s*(?:\d{1,4}\s+)?(?:SECTION [IVX]+\s*[-–]\s*)?(?:ISSUE|OFFER) STRUCTURE\b",
                              doc.page(n).norm())), None)
    if start is None:
        return []
    out: list[ExtractedFieldRecord] = []
    for n in (start, start + 1):
        if n > len(doc.pages) or out:
            break
        t = doc.page(n).norm()
        q = re.search(rf"Not more than {_PCT} of the Net (?:Issue|Offer) (?:shall be |being )?(?:available for )?"
                      r"allocat\w* to QIB", t)
        nii = re.search(rf"Not less than {_PCT} of the Net (?:Issue|Offer) or the (?:Net )?(?:Issue|Offer) less allocation "
                        r"to QIB(?:s| Bidders)? and (?:Retail|Individual)", t)
        rii = re.search(rf"Not less than {_PCT} of the Net (?:Issue|Offer) or the (?:Net )?(?:Issue|Offer) less allocation "
                        r"to QIB(?:s| Bidders)? and Non-?\s?Institutional", t)
        if nii and not rii:
            rii = re.compile(r"Not less (?:than )?(\d{1,2}(?:\.\d{1,2})?)\s?% (?:than )?of the Net (?:Issue|Offer)").search(
                t, nii.end(), nii.end() + 1500)
        for fid, name, m in (("qib_portion_pct", "QIB portion of net offer", q),
                             ("nii_portion_pct", "NII portion of net offer", nii),
                             ("rii_portion_pct", "Retail portion of net offer", rii)):
            if m:
                out.append(rec(fid, name, "issue", _num(m.group(1)), unit="%", raw=m.group(1),
                               critical=fid == "qib_portion_pct", confidence=0.9,
                               source=doc.cite(n, m.group(0), section="Issue Structure")))
    return out


_NOT_BRLM = re.compile(r"^(?:BSE|National Stock Exchange|Securities and Exchange Board|Metropolitan Stock Exchange)\b"
                       r"|Stock Exchange|Depository|Registrar of Companies", re.I)


def _brlm_table(doc: Doc) -> list[ExtractedFieldRecord]:
    """BRLM names from the cover table between its own header and the registrar's (the table may cross a page break:
    the end of one page is read with the top of the next). Names are all-caps or title-case "... Limited"; an exchange,
    depository or SEBI is never a BRLM."""
    for n in range(1, 4):
        if n > len(doc.pages):
            break
        t = doc.page(n).norm() + (" " + doc.page(n + 1).norm() if n + 1 <= len(doc.pages) else "")
        m = re.search(r"(?:NAME OF (?:THE )?|DETAILS OF (?:THE )?)BOOK RUNNING LEAD MANAGERS?\b(.{0,500}?)"
                      r"(?:NAME OF (?:THE )?REGISTRAR|DETAILS OF (?:THE )?REGISTRAR)", t, re.I)
        if not m:
            continue
        seg = re.sub(r"\((?:formerly|previously) known as [^)]*\)", " ", m.group(1))
        names = re.findall(r"\b([A-Z][A-Z&.]*(?: (?:&|[A-Z][A-Z&.]*)){0,5} LIMITED)\b", seg) + \
            re.findall(r"\b((?:[A-Z]{2,4}|[A-Z][a-z&.]*)(?: (?:&|[A-Z]{2,4}|[A-Z][a-z&.]*)){0,5} Limited)\b", seg)
        # table header words run into the first name ("... Telephone Equirus Capital Limited"): strip, never keep
        names = [re.sub(r"^(?:(?:NAME|LOGO|CONTACT|PERSONS?|DETAILS|TELEPHONE|TEL|EMAIL|E-MAIL|AND)\s+)+", "", x, flags=re.I)
                 for x in names]
        names = [x for x in dict.fromkeys(names) if x and _distinctive(x) and not _NOT_BRLM.search(x)]
        names = sorted(names, key=seg.find)
        if not names:
            continue
        page = n if names[0] in doc.page(n).norm() else n + 1
        return [rec("brlms", "Book running lead managers", "issue", "; ".join(names), raw=names[0],
                    source=doc.cite(page, names[0], section="Cover page – BRLMs"), critical=True, confidence=0.88)]
    return []


def _isolated_post(doc: Doc, out: list[ExtractedFieldRecord], *checks) -> list[ExtractedFieldRecord]:
    """Cross-checks over the extracted records; a failure is recorded and the records are kept unchanged."""
    for c in checks:
        try:
            out = c(doc, out)
        except Exception as e:  # noqa: BLE001
            doc.errors.append(f"{c.__name__}: {type(e).__name__}: {e}")
    return out


_ADJUSTED = re.compile(r"adjust(?:ed|ing) (?:for|to reflect)\b[^.]{0,60}\b(?:bonus|split|sub-?division|changes? in capital)"
                       r"|after adjusting for (?:the )?bonus|post[- ]bonus", re.I)


def basis_eps(doc: Doc) -> tuple[dict[str, tuple[Decimal, Decimal, str, int]], bool]:
    """EPS by fiscal year from the Basis for Issue/Offer Price weighted-average table: {FY: (basic, diluted, row, page)},
    and whether that section states the EPS is adjusted for a bonus / split / changes in capital."""
    sec = doc.sections.pages("basis_price")
    pages = sec or doc.find_pages(r"BASIS (?:FOR|OF) (?:THE )?(?:OFFER|ISSUE) PRICE", flags=0, start=60, end=260)
    if not pages:
        return {}, False
    rng = range(pages[0], min(pages[0] + 4, len(doc.pages) + 1))
    # to the weighted-average figure itself: a "Weighted Average EPS:" caption can precede the rows
    blk = first_match(doc, r"Earnings? per (?:Equity )?Share.{0,1800}?Weighted Average(?: EPS)?:?\s*\(?\d+\.\d", rng)
    if not blk:
        return {}, False
    n, b = blk
    found: dict[str, tuple[Decimal, Decimal, str, int]] = {}
    row = (r"((?:March 31, |Fiscal |FY ?|Financial Year ended March 31, )(\d{4})(?:-(\d{2}))?\*? "
           r"(\(?\d+\.\d{1,2}\)?)(?: (\(?\d+\.\d{1,2}\)?))? ([123]))(?=\s|$)")
    for m in re.finditer(row, b.group(0)):
        y = int(m.group(2)) + 1 if m.group(3) else int(m.group(2))  # "FY 2025-26" is fiscal 2026
        basic = _num(m.group(4))
        found.setdefault(f"FY{y}", (basic, _num(m.group(5)) if m.group(5) else basic, m.group(1), n))
    text = " ".join(doc.page(p).norm() for p in rng)
    return found, bool(_ADJUSTED.search(text))


def _eps_cross_check(doc: Doc, out: list[ExtractedFieldRecord]) -> list[ExtractedFieldRecord]:
    """Statement EPS against the Basis for Issue Price EPS for the same fiscal year. Where they differ, the RHP prints
    two figures and the field is a CONFLICT with no value committed (default), both cited for the reviewer. With
    TATHYA_EPS_TWO_BASES=prefer_adjusted, a Basis that says its EPS is adjusted for a bonus/split supplies the value,
    held for review. Never silently one or the other."""
    basis, adjusted = basis_eps(doc)
    if not basis:
        return out
    res: list[ExtractedFieldRecord] = []
    for r in out:
        base, _, per = r.field_id.partition("@")
        if base not in ("eps_basic", "eps_diluted") or per not in basis or r.value is None:
            res.append(r)
            continue
        b_basic, b_dil, row, n = basis[per]
        want = b_basic if base == "eps_basic" else b_dil
        if Decimal(str(r.value)) == want:
            res.append(r)
            continue
        printed = f"statement p.{r.source.page if r.source else '?'} prints {r.value}; Basis for Issue Price p.{n} prints {want}"
        if adjusted and os.environ.get("TATHYA_EPS_TWO_BASES", "conflict") == "prefer_adjusted":
            res.append(rec(r.field_id, r.field_name, r.group, want, unit=r.unit, period=r.period, raw=str(want),
                           critical=r.criticality == "critical", confidence=0.8,
                           source=doc.cite(n, row, section="Basis for Issue Price – EPS (adjusted)"),
                           note=f"two EPS figures: {printed}; the Basis states its EPS is adjusted for bonus/changes in "
                                "capital, so the comparable figure is used: reviewer to confirm"))
            res[-1].agreement = "held_for_review"
        else:
            r.value, r.validation_status, r.agreement = None, ValidationStatus.CONFLICT, "intra_document_conflict"
            r.note = (f"CONFLICT: {printed}" + ("; the Basis states its EPS is adjusted for bonus/changes in capital"
                                                if adjusted else "") + "; no value is committed: reviewer to choose")
            res.append(r)
    return res


_MONTHS = {m: i for i, m in enumerate(("january", "february", "march", "april", "may", "june", "july", "august",
                                        "september", "october", "november", "december"), 1)}
_NUM_WORDS = {"three": 3, "six": 6, "nine": 9}


def _stated_periods(sentence: str) -> list[str]:
    """Column order as the RHP states it before a KPI table: "for the three months ended June 30, 2026 and Fiscals
    2026, 2025 and 2024" → ["3M-2026-06-30", "FY2026", "FY2025", "FY2024"]. Empty when not stated."""
    out = []
    m = re.search(r"(three|six|nine) months (?:period )?ended (\w+) (\d{1,2}),? (\d{4})", sentence, re.I)
    if m and m.group(2).lower() in _MONTHS:
        out.append(f"{_NUM_WORDS[m.group(1).lower()]}M-{m.group(4)}-{_MONTHS[m.group(2).lower()]:02d}-{int(m.group(3)):02d}")
    f = re.search(r"Fiscals? ((?:\d{4}(?:,\s*|\s+and\s+))*\d{4})", sentence)
    if f:
        out += [f"FY{y}" for y in re.findall(r"\d{4}", f.group(1))]
    return out


def business_kpis(doc: Doc) -> list[ExtractedFieldRecord]:
    """Business-analysis facts the RHP states (brief 5.2): customer concentration, export share, order book. Each is
    read from its own table or sentence with the period order the RHP states just before it; a table whose period
    order is not stated is skipped rather than guessed."""
    out: list[ExtractedFieldRecord] = []
    G, N = "business", r"(\(?[\d,]+\.\d{1,2}\)?|NA\W?)"
    intro = first_match(doc, r"revenue contribution (?:and revenue contribution )?as a percentage of our revenue from "
                             r"operations of our largest customer.{0,160}?for the ([^:]{10,160}?)(?:, respectively)?:")
    if intro:
        pers = _stated_periods(intro[1].group(1))
        for fid, label, rx in (("cust_top1_pct", "Largest customer (% of revenue)", r"Largest customer\W{0,2}"),
                               ("cust_top5_pct", "Top 5 customers (% of revenue)", r"Top 5 customers\W{0,2}"),
                               ("cust_top10_pct", "Top 10 customers (% of revenue)", r"Top 10 customers\W{0,2}")):
            hit = first_match(doc, rx + " " + " ".join([N] * (2 * len(pers))), range(intro[0], intro[0] + 2)) if pers else None
            if not hit:
                continue
            n, m = hit
            src = doc.cite(n, m.group(0), section="Risk factors – customer concentration", bbox_needle=label.split(" (")[0])
            for j, per in enumerate(pers):
                raw = m.group(2 * j + 2)
                if raw.upper().startswith("NA"):
                    continue
                out.append(rec(f"{fid}@{per}", label, G, _num(raw), unit="%", period=per, raw=raw, source=src,
                               confidence=0.9, note="amount/percentage pairs; percentage column read"))
    intro = first_match(doc, r"revenue from exports (?:in|for) the ([^:]{10,160}?)(?:, respectively)?:")
    if intro:
        pers = _stated_periods(intro[1].group(1))
        hit = first_match(doc, r"Revenue from exports " + " ".join([N] * (2 * len(pers))),
                          range(intro[0], intro[0] + 2)) if pers else None
        if hit:
            n, m = hit
            src = doc.cite(n, m.group(0), section="Our Business – exports", bbox_needle="Revenue from exports")
            for j, per in enumerate(pers):
                raw = m.group(2 * j + 2)
                if not raw.upper().startswith("NA"):
                    out.append(rec(f"export_pct@{per}", "Revenue from exports (% of revenue)", G, _num(raw), unit="%",
                                   period=per, raw=raw, source=src, confidence=0.9))
    hit = first_match(doc, r"As (?:of|at) (\w+) (\d{1,2}),? (\d{4}),? (?:we|our Company) had an (?:outstanding )?order book "
                           r"of ₹ ?([\d,]+(?:\.\d+)?) (million|crore|lakh)")
    if hit and hit[1].group(1).lower() in _MONTHS:
        n, m = hit
        per = f"AT-{m.group(3)}-{_MONTHS[m.group(1).lower()]:02d}-{int(m.group(2)):02d}"
        word = {"million": "million", "crore": "crore", "lakh": "lakh"}[m.group(5).lower()]
        out.append(rec("order_book", "Order book", G, _num(m.group(4)) * SCALES[word], unit="INR", period=per,
                       raw=m.group(4), source=doc.cite(n, m.group(0), section="Our Business – order book",
                                                       bbox_needle="order book"),
                       confidence=0.92, note=f"scale: ₹ {word} (stated in the sentence)"))
    return out


def extract_document(doc: Doc) -> list[ExtractedFieldRecord]:
    kind = doc.record.doc_type
    if kind == "rhp":
        out = _isolated(doc, financials, issue_and_capital, basis_for_offer_price, objects_and_profile, credit_rating,
                        business_kpis)
        return _isolated_post(doc, out, _eps_cross_check)
    if kind in ("prospectus", "price_band_ad"):
        return prospectus_pricing(doc)
    if kind == "anchor_filing":
        return anchor_letter(doc)
    if kind == "exchange_notice":
        return exchange_notice(doc)
    return []


__all__ = ["extract_document", "ValidationStatus", "try_num"]
