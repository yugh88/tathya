# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Draft gold labels for an RHP (the mandatory set), for a human to check. Not part of the pipeline.

Bootstrap only: a model proposes {value, page, verbatim quote} for each mandatory field from the retrieved pages;
every quote is checked to be an exact substring of the cited page and to contain the value. The draft
(deals/<id>/gold_draft.json) is then reviewed value by value against the page; only reviewed values are promoted to
gold.json, with who checked them recorded. Fields an RHP normally leaves as [●] (price band, lot, anchor) are drafted
as "absent" unless the page states them.

Usage (local model served by `mlx_lm.server --model mlx-community/Qwen2.5-7B-Instruct-4bit --port 8080`):
    TATHYA_LLM_PROVIDER=mlx python -m tathya.eval.label_draft veritas [more deals...]
    TATHYA_LLM_PROVIDER=mlx python -m tathya.eval.label_draft --full atomberg [...]   # add the non-mandatory fields
                                                                                     # to an existing draft (held-out)
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import pathlib
import re
import sys
import time
from decimal import Decimal, InvalidOperation
from typing import Any

from tathya.extract.common import fy_of, statement_periods
from tathya.ingest.parse import Page, normalise, parse_pdf
from tathya.llm.gateway import GatewayError, ModelGateway
from tathya.locate.retrieve import Retriever, spec_for
from tathya.locate.sections import build_index
from tathya.numbers import SCALES, detect_scale

ROOT = pathlib.Path(__file__).resolve().parents[3]
FIN = ["revenue_ops", "pat", "pbt", "finance_costs", "dep_amort", "eps_basic", "eps_diluted", "total_equity", "cash"]
BS = {"total_equity", "cash"}

GROUPS: list[tuple[str, list[str], str]] = [
    ("cover", ["company_name", "cin", "promoters", "issue_type", "face_value", "fresh_issue_shares", "ofs_shares",
               "brlms", "bid_open_date", "bid_close_date", "qib_portion_pct", "promoter_ofs_row_01",
               "price_band_low", "price_band_high", "lot_size"], "cover"),
    ("capital", ["pre_offer_shares", "post_offer_shares", "promoter_group_pre_shares"], "retrieve"),
    ("basis", ["peer_pe_avg"], "retrieve"),
    ("objects", ["objects_of_offer", "company_receives_proceeds"], "retrieve"),
    ("risks", ["risk_01", "risk_02", "risk_03"], "risk"),
]

# --full: the remaining (non-mandatory) fields, so a held-out RHP is labelled on every field the engine reports
EXTRA_GROUPS: list[tuple[str, list[str], str]] = [
    ("cover2", ["registrar", "anchor_bid_date", "listing_exchanges"], "cover"),
    ("structure", ["nii_portion_pct", "rii_portion_pct"], "retrieve"),
    ("basis2", ["peer_pe_low"], "retrieve"),
    ("narrative", ["business_summary", "industry_summary", "issuer_rating"], "retrieve"),
]
EXTRA_FIN = ((["other_income", "total_income", "total_expenses"], r"profit and loss"),
             (["total_assets", "inventories", "trade_receivables", "lt_borrowings", "st_borrowings"],
              r"assets and liabilities"))
BASIS_PERIODIC = ["ronw_reported", "nav_per_share"]

HINTS = {
    "nii_portion_pct": "percentage of the offer for Non-Institutional Investors/Bidders (e.g. 15)",
    "rii_portion_pct": "percentage of the offer for Retail Individual Investors/Bidders (e.g. 35)",
    "peer_pe_low": "industry/peer P/E LOWEST stated in Basis for Offer Price",
    "business_summary": "the first sentence of the business overview (\"We are ...\")",
    "industry_summary": "the first sentence of the industry overview",
    "issuer_rating": "the company's own credit rating and the agency, if stated (null if none)",
    "listing_exchanges": "the stock exchanges where the shares are proposed to be listed",
    "registrar": "the registrar to the offer (company name)",
    "anchor_bid_date": "anchor investor bidding date as printed (null if [●])",
    "ronw_reported": "Return on Net Worth (%) for that fiscal year, from Basis for Offer Price",
    "nav_per_share": "Net Asset Value per equity share (₹) as at that date, from Basis for Offer Price",
    "issue_type": "LABEL: 'Book Built' or 'Fixed Price' (the issue method printed on the cover)",
    "promoter_ofs_row_01": "number of equity shares offered by the FIRST selling shareholder listed",
    "fresh_issue_shares": "number of equity shares in the fresh issue; 0 if there is no fresh issue; null if only a "
                          "rupee amount is stated and the share count is [●]",
    "qib_portion_pct": "percentage of the offer for Qualified Institutional Buyers (e.g. 50)",
    "ofs_shares": "TOTAL equity shares offered for sale by all selling shareholders",
    "objects_of_offer": "the stated objects of the net proceeds, as listed",
    "company_receives_proceeds": "LABEL: 'Yes' if the company receives any offer proceeds (there is a fresh issue), "
                                 "'No' if the whole offer is an offer for sale",
    "risk_01": "heading of the 1st risk factor under Internal Risks", "risk_02": "heading of the 2nd risk factor",
    "risk_03": "heading of the 3rd risk factor",
    "peer_pe_avg": "industry/peer P/E average (or 'Industry P/E Average') stated in Basis for Offer Price",
    "promoter_group_pre_shares": "total shares held by promoters and promoter group BEFORE the offer",
}


def _rhp(deal: str) -> pathlib.Path:
    if deal == "tonbo":
        return ROOT / "inputs/public/tonbo_RHP_2026-10-10_SEBI.pdf"
    return next((ROOT / "deals" / deal / "inputs" / "public").glob("*RHP*.pdf"))


def _pages_text(pages: list[Page], nos: list[int], limit: int = 6000) -> str:
    return "\n".join(f'<document_page number="{n}">\n{pages[n - 1].text[:limit]}\n</document_page>' for n in nos)


def _prompt(fields: list[str], pages: list[Page], nos: list[int], extra: str = "") -> str:
    lines = []
    for f in fields:
        s = spec_for(f)
        kind = " [number only, digits as printed]" if s.get("type") == "number" else ""
        lines.append(f'- "{f}": {s.get("desc", f)}{kind}' + (f" ({HINTS[f]})" if f in HINTS else ""))
    return ("Extract these fields from the offer-document pages below.\n" + "\n".join(lines) + "\n" + extra +
            '\nReturn JSON: {"<field>": {"value": "<as printed>", "page": <page number>, "quote": "<exact text copied '
            'from that page, 5-40 words, containing the value>"} or null if the pages do not state it. If the page '
            'shows a placeholder like [●], return null. Copy dates and names exactly as printed, not reformatted. '
            'For a LABEL field the value is the label and the quote is '
            'the sentence that supports it.\n\n' + _pages_text(pages, nos))


def norm_q(s: str) -> str:
    return re.sub(r"\s+", " ", normalise(s)).strip().lower()


def verify(pages: list[Page], page: Any, quote: str, value: str) -> tuple[bool, str]:
    try:
        n = int(page)
    except (TypeError, ValueError):
        return False, "no page"
    if not 1 <= n <= len(pages) or not quote:
        return False, "bad page or empty quote"
    if norm_q(quote) not in norm_q(pages[n - 1].text):
        return False, "quote not on page"
    v = norm_q(str(value))
    digits = re.sub(r"[^\d.]", "", v)
    if v in norm_q(quote) or (digits and digits in re.sub(r"[^\d.]", "", norm_q(quote))):
        return True, "ok"
    return False, "value not in quote"


def _digits(t: str) -> str:
    return re.sub(r"[^\d.]", "", t).rstrip(".")


_NUMTOK = re.compile(r"\(?-?\d[\d,]*(?:\.\d+)?\)?")


def locate(pages: list[Page], value: str, prefer: Any, shown: list[int], keywords: set[str] | None = None
           ) -> tuple[int, str] | None:
    """Find the printed value on the cited page (else on another page that was shown) and return
    (page, the page's own line containing it). The quote is therefore always verbatim page text; the model's own
    quote is not trusted. Numbers match as a whole number token, commas ignored (3702694 = 3,702,694), and the line
    must share a keyword with the field description when keywords are given; a list ("A, B and C") needs every item
    on the page; long text matches on its first 60 characters."""
    v = norm_q(value)
    if not v:
        return None
    iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", v)
    if iso:  # model reformatted a date: look for it as printed
        d = dt.date(int(iso.group(1)), int(iso.group(2)), int(iso.group(3)))
        for nd in (d.strftime("%B %d, %Y"), f"{d.strftime('%B')} {d.day}, {d.year}"):
            hit = locate(pages, nd, prefer, shown)
            if hit:
                return hit
        return None
    is_num = bool(re.fullmatch(r"[(\-]?[₹\s]*[\d,]+(\.\d+)?\)?%?", v))
    order: list[int] = []
    try:  # noqa: SIM105
        order.append(int(prefer))
    except (TypeError, ValueError):
        pass
    order += [n for n in shown if n not in order]
    order = [n for n in order if 1 <= n <= len(pages)]
    if is_num:
        want = _digits(v)
        for n in order:
            for line in pages[n - 1].text.splitlines():
                ln = norm_q(line)
                if any(_digits(t) == want for t in _NUMTOK.findall(ln)) and (
                        not keywords or len(want.replace(".", "")) > 3 or any(k in ln for k in keywords)):
                    return n, re.sub(r"\s+", " ", line).strip()[:300]
        return None
    parts = [x.strip() for x in re.split(r",\s*|\s+and\s+|;\s*", v) if len(x.strip()) > 3]
    if len(parts) > 1 and all(len(x) <= 80 for x in parts):
        for n in order:
            whole = norm_q(pages[n - 1].text)
            if all(x in whole for x in parts):
                i = whole.find(parts[0])
                return n, whole[max(0, i - 20): i + 260]
        return None
    needle = v if len(v) <= 60 else v[:60]
    for n in order:
        for line in pages[n - 1].text.splitlines():
            if needle in norm_q(line):
                return n, re.sub(r"\s+", " ", line).strip()[:300]
        whole = norm_q(pages[n - 1].text)
        if needle in whole:  # wrapped across lines
            i = whole.find(needle)
            return n, whole[max(0, i - 40): i + len(needle) + 40]
    return None


def _to_number(printed: str) -> Decimal | None:
    s = printed.replace(",", "").replace("₹", "").replace("Rs.", "").strip()
    neg = s.startswith("(") and s.endswith(")")
    s = s.strip("()% x")
    try:
        d = Decimal(s)
    except InvalidOperation:
        return None
    return -d if neg else d


def draft(deal: str, gw: ModelGateway, log=print, full: bool = False) -> dict[str, Any]:
    path = _rhp(deal)
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    pages = parse_pdf(path, ROOT / "var" / "cache", sha, ocr=True)
    idx = build_index(pages)
    ret = Retriever(pages, idx)
    out: dict[str, Any] = {}
    t0 = time.time()
    prior = None
    if full:  # add the remaining fields to the existing mandatory draft; drafted fields are kept as they are
        prior = json.loads((ROOT / "deals" / deal / "gold_draft.json").read_text())
        if prior.get("rhp_sha256") != sha:
            raise SystemExit(f"{deal}: draft was made from a different RHP file")

    def ask(fields: list[str], nos: list[int], extra: str = "") -> None:
        nos = sorted(set(nos))[:4]
        try:
            reply = gw.extract_json([], _prompt(fields, pages, nos, extra))
        except GatewayError as e:
            log(f"  {deal}: model error {e} on {fields[:3]}")
            reply = {}
        for f in fields:
            r = reply.get(f) if isinstance(reply.get(f), dict) else None
            if not r or r.get("value") in (None, "", "null"):
                out.setdefault(f, {"field_id": f, "status": "model_null", "pages_shown": nos})
                continue
            label = "LABEL" in HINTS.get(f, "")
            spec = spec_for(f)
            kw = None
            if spec.get("type") == "number" and "@" not in f:  # statement rows are checked by column, not keyword
                kw = {t for t in re.findall(r"[a-z]{4,}", (spec.get("query", "") + " " + spec.get("desc", "")).lower())}
            hit = locate(pages, str(r.get("quote") or "") if label else str(r["value"]), r.get("page"), nos, kw)
            if not hit and label and r.get("quote"):  # quote paraphrased: try its first words
                hit = locate(pages, " ".join(str(r["quote"]).split()[:8]), r.get("page"), nos)
            printed = str(r["value"])
            iso = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", printed.strip())
            if hit and iso:  # the model reformatted a date: keep it as the page prints it
                d = dt.date(*map(int, iso.groups()))
                printed = next((nd for nd in (d.strftime("%B %d, %Y"), f"{d.strftime('%B')} {d.day}, {d.year}")
                                if nd.lower() in norm_q(hit[1])), printed)
            if hit:
                out[f] = {"field_id": f, "printed": printed, "page": hit[0], "quote": hit[1],
                          "status": "located_on_page", "model_page": r.get("page"), "pages_shown": nos}
            else:
                out[f] = {"field_id": f, "printed": str(r["value"]), "page": r.get("page"), "quote": None,
                          "status": "not_located: value not found verbatim on any page shown", "pages_shown": nos}

    for _name, fields, how in (EXTRA_GROUPS if full else GROUPS):
        if how == "cover":
            ask(fields, [1, 2, 3])
        elif how == "risk":
            rp = idx.pages("risk_factors")
            start = next((p for p in rp if re.search(r"INTERNAL RISKS", pages[p - 1].text)), rp[0] if rp else 1)
            ask(fields, [start, start + 1, start + 2])
        else:
            nos: list[int] = []
            for f in fields:
                nos += [p for p, _ in ret.top_pages(f, k=2)]
            ask(fields, nos)

    # financials: one call per statement page, all periods at once
    fin_sets = EXTRA_FIN if full else (
        (["revenue_ops", "pat", "pbt", "finance_costs", "dep_amort", "eps_basic", "eps_diluted"], r"profit and loss"),
        (["total_equity", "cash"], r"assets and liabilities"))
    fy_periods: list[str] = []
    for fam_set, rx in fin_sets:
        cand = [p for p in idx.pages("summary_financials") if re.search(rx, pages[p - 1].text, re.I)]
        if not cand:
            cand = [p for p, _ in ret.top_pages(fam_set[0] + "@FY", k=2)]
        if not cand:
            continue
        pno = cand[0]
        periods = statement_periods(pages[pno - 1].text)
        scale = detect_scale(pages[pno - 1].text)
        periods = [fy_of(x) if x.startswith("AT-") else x for x in periods]  # gold: AT-YYYY-03-31 -> FYYYYY
        fids = [f"{fam}@{per}" for fam in fam_set for per in periods]
        fy_periods = fy_periods or [x for x in periods if x.startswith("FY")]
        if not fids:
            continue
        extra = (f"The statement columns are, in order: {', '.join(periods)}. Field names are '<item>@<period>'. "
                 "Copy each number exactly as printed in that column (keep parentheses for negatives).")
        ask(fids, [pno, pno + 1], extra)
        for f in fids:
            r = out.get(f)
            if r and r.get("printed"):
                n = _to_number(r["printed"])
                is_eps = f.startswith("eps")
                r["scale"] = None if is_eps else (scale[0] if scale else None)
                if n is not None:
                    r["expected"] = str(n if is_eps or not scale else n * SCALES[scale[0]])
    if full:
        if fy_periods:  # RoNW per fiscal year and NAV as at the latest one, from the Basis for Offer Price pages
            fids = [f"ronw_reported@{x}" for x in fy_periods] + [f"nav_per_share@{fy_periods[0]}"]
            nos = [p for p, _ in ret.top_pages("ronw_reported@" + fy_periods[0], k=2)] + \
                  [p for p, _ in ret.top_pages("nav_per_share@" + fy_periods[0], k=1)]
            ask(fids, nos, f"Field names are '<item>@<fiscal year>' for fiscal years {', '.join(fy_periods)}.")
        merged = dict(prior["fields"])
        for f, v in out.items():
            merged.setdefault(f, v)
        prior["fields"] = merged
        prior["full_pass"] = {"drafted_on": dt.date.today().isoformat(), "fields_added": sorted(out),
                              "calls": gw.usage.calls, "seconds": round(time.time() - t0, 1)}
        (ROOT / "deals" / deal / "gold_draft.json").write_text(json.dumps(prior, indent=1, ensure_ascii=False))
        n_ok = sum(1 for v in out.values() if v.get("status") == "located_on_page")
        log(f"{deal} (full pass): {n_ok}/{len(out)} added values located verbatim, {gw.usage.calls} calls")
        return prior
    # derived labels, decided from the cover text rather than by the model
    cover = [(n, ln) for n in (1, 2, 3) if n <= len(pages) for ln in pages[n - 1].text.splitlines()]
    for f, rx, val in (("issue_type", r"book[- ]buil", "Book Built"), ("issue_type", r"fixed price", "Fixed Price")):
        hit = next(((n, ln.strip()) for n, ln in cover if re.search(rx, ln, re.I)), None)
        if hit and out.get(f, {}).get("status") != "derived_from_cover":
            out[f] = {"field_id": f, "printed": val, "page": hit[0], "quote": hit[1][:300], "status": "derived_from_cover"}
    fresh = next(((n, ln.strip()) for n, ln in cover if re.search(r"fresh issue (of (up to )?[\d₹]|of equity shares|aggregating)", ln, re.I)), None)
    out["company_receives_proceeds"] = (
        {"field_id": "company_receives_proceeds", "printed": "Yes", "page": fresh[0], "quote": fresh[1][:300],
         "status": "derived_from_cover", "note": "a fresh issue exists, so the company receives its proceeds"}
        if fresh else {"field_id": "company_receives_proceeds", "printed": "No", "page": None, "quote": None,
                       "status": "derived_from_cover: REVIEW", "note": "no fresh issue found on the cover"})
    for f in ("anchor_shares", "anchor_price"):
        out.setdefault(f, {"field_id": f, "status": "absent_expected", "note": "anchor data is not in an RHP"})
    res = {"deal": deal, "rhp": path.name, "rhp_sha256": sha, "drafted_on": dt.date.today().isoformat(),
           "drafted_by": f"model bootstrap: {gw.provider}/{gw.model}", "seconds": round(time.time() - t0, 1),
           "calls": gw.usage.calls, "sections": {k: list(v) for k, v in idx.ranges.items()},
           "status": "DRAFT: not gold until each value is reviewed against its page", "fields": out}
    (ROOT / "deals" / deal / "gold_draft.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    n_ok = sum(1 for v in out.values() if str(v.get("status")).startswith(("located_on_page", "derived_from_cover")) and v.get("quote"))
    log(f"{deal}: {n_ok}/{len(out)} drafted values located verbatim on a page, {gw.usage.calls} calls, {res['seconds']} s")
    return res


if __name__ == "__main__":
    gw = ModelGateway(timeout=600)
    args = sys.argv[1:]
    full = "--full" in args
    for d in [a for a in args if a != "--full"]:
        draft(d, gw, full=full)
