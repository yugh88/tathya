# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Metric catalogue: financial, valuation, float, anchor and exposure metrics.

Each metric is computed by the deterministic primitives in `engine.py` from verified facts only.
Facts in CONFLICT (withheld) or missing produce MISSING_INPUT records with the reason, never a guess.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from decimal import ROUND_FLOOR, Decimal

from tathya.calc import band
from tathya.calc import engine as E
from tathya.models import (
    CalcStatus,
    CalculatedMetricRecord,
    ExtractedFieldRecord,
    MetricInput,
    ValidationStatus,
)

D = Decimal
BAND = {"high": "upper", "low": "lower"}
_CATS_FILE = __import__("pathlib").Path(__file__).resolve().parents[3] / "config" / "anchor_categories.yaml"
ANCHOR_CATS: dict[str, list[str]] = __import__("yaml").safe_load(_CATS_FILE.read_text()) if _CATS_FILE.exists() else {}


@dataclass
class Proposal:
    """Bank-side inputs (from the CME summary / IC proposal). Flagged synthetic when from the stand-in."""

    application_amount: Decimal | None = None
    industry_existing: Decimal | None = None
    industry_limit: Decimal | None = None
    issuer_existing: Decimal | None = None
    issuer_limit: Decimal | None = None
    annual_ipo_utilised: Decimal | None = None
    annual_ipo_limit: Decimal | None = None
    cme_utilised: Decimal | None = None
    cme_limit: Decimal | None = None
    synthetic: bool = True
    source: str = ""
    internal: dict = field(default_factory=dict)        # which internal data version (origin, sha256, synthetic)
    notes: list = field(default_factory=list)           # how issuer / group exposures were matched
    policy_limits: dict = field(default_factory=dict)   # rule_id → threshold override from the internal workbook
    tier1_capital: Decimal | None = None                # Bank_Capital sheet (RBI ceilings)
    eligible_capital_base: Decimal | None = None
    paid_up_and_reserves: Decimal | None = None
    direct_cme_utilised: Decimal | None = None
    issuer_holding_shares: Decimal | None = None        # shares of this issuer the bank already holds


@dataclass
class MetricSet:
    records: list[CalculatedMetricRecord] = field(default_factory=list)

    def add(self, r: CalculatedMetricRecord) -> CalculatedMetricRecord:
        self.records.append(r)
        return r

    def get(self, mid: str) -> CalculatedMetricRecord | None:
        return next((r for r in self.records if r.metric_id == mid), None)

    def as_input(self, mid: str, name: str | None = None) -> MetricInput | None:
        r = self.get(mid)
        if r is None or r.result is None or r.exception_status != CalcStatus.OK:
            return None
        return MetricInput(name=name or r.metric, field_id=mid, value=r.result, unit=r.unit, period=r.period)


def _fy_list(facts: dict[str, ExtractedFieldRecord]) -> list[str]:
    fys = sorted({f.period for f in facts.values() if f.period and re.fullmatch(r"FY\d{4}", f.period)})
    return fys


def _stub(facts: dict[str, ExtractedFieldRecord]) -> str | None:
    s = sorted({f.period for f in facts.values() if f.period and re.fullmatch(r"\d+M-.*", f.period)})
    return s[-1] if s else None



def anchor_category(name: str, mf_names: set[str] | None = None) -> str:
    """Classify an anchor allottee. The letter's scheme-wise MF schedule is authoritative when present;
    config keyword rules (checked insurer → pension → mutual_fund → fpi_other) cover the rest."""
    if mf_names and name in mf_names:
        return "mutual_fund"
    n = name.upper()
    for c in ("insurer", "pension", "mutual_fund", "fpi_other"):
        if any(re.search(rx, n) for rx in ANCHOR_CATS.get(c, [])):
            return "fpi_other" if (c == "mutual_fund" and mf_names) else c
    return "fpi_other"

def compute_metrics(facts: dict[str, ExtractedFieldRecord], proposal: Proposal | None = None) -> MetricSet:
    ms = MetricSet()

    def inp(fid: str, name: str | None = None) -> MetricInput | None:
        f = facts.get(fid)
        if f is None or f.value is None or not isinstance(f.value, Decimal):
            return None
        if f.validation_status in (ValidationStatus.CONFLICT, ValidationStatus.REJECTED, ValidationStatus.NOT_FOUND):
            return None
        return MetricInput(name=name or f.field_name, field_id=fid, value=f.value, unit=f.unit or "",
                           period=f.period, source=f.source)

    def need(mid, metric, unit, formula, period, **named):
        miss = [k for k, v in named.items() if v is None]
        if miss:
            ms.add(E.missing(mid, metric, unit, formula, period, miss))
            return None
        return named

    fys = _fy_list(facts)
    stub = _stub(facts)

    # ---------------------------------------------------------------- financial analysis per FY
    for i, fy in enumerate(fys):
        rev, pat, pbt = inp(f"revenue_ops@{fy}", "Revenue"), inp(f"pat@{fy}", "PAT"), inp(f"pbt@{fy}", "PBT")
        fin, dep, oth = inp(f"finance_costs@{fy}", "Finance costs"), inp(f"dep_amort@{fy}", "D&A"), \
            inp(f"other_income@{fy}", "Other income")
        f_ebitda = "PBT + Finance costs + D&A − Other income"
        if need(f"ebitda@{fy}", f"EBITDA {fy}", "INR", f_ebitda, fy, pbt=pbt, fin=fin, dep=dep, oth=oth):
            ms.add(E.linear(f"ebitda@{fy}", f"EBITDA {fy}", [(1, pbt), (1, fin), (1, dep), (-1, oth)], "INR",
                            f_ebitda + " (RHP KPI definition: before finance costs and D&A, excluding other income)"))
        if need(f"ebit@{fy}", f"EBIT {fy}", "INR", "PBT + Finance costs", fy, pbt=pbt, fin=fin):
            ms.add(E.linear(f"ebit@{fy}", f"EBIT {fy}", [(1, pbt), (1, fin)], "INR", "PBT + Finance costs"))
        eb = ms.as_input(f"ebitda@{fy}", "EBITDA")
        if need(f"ebitda_margin@{fy}", f"EBITDA margin {fy}", "%", "EBITDA / Revenue × 100", fy, eb=eb, rev=rev):
            ms.add(E.ratio(f"ebitda_margin@{fy}", f"EBITDA margin {fy}", eb, rev, as_percent=True))
        if need(f"pat_margin@{fy}", f"PAT margin {fy}", "%", "PAT / Revenue × 100", fy, pat=pat, rev=rev):
            ms.add(E.ratio(f"pat_margin@{fy}", f"PAT margin {fy}", pat, rev, as_percent=True))
        if need(f"interest_cover@{fy}", f"Interest coverage {fy}", "x", "EBIT / Finance costs", fy,
                eb=ms.as_input(f"ebit@{fy}"), fin=fin):
            ms.add(E.ratio(f"interest_cover@{fy}", f"Interest coverage {fy}", ms.as_input(f"ebit@{fy}", "EBIT"), fin))
        eq = inp(f"total_equity@{fy}", "Total equity")
        lt, st = inp(f"lt_borrowings@{fy}", "LT borrowings"), inp(f"st_borrowings@{fy}", "ST borrowings")
        cash = inp(f"cash@{fy}", "Cash and bank balances")
        if need(f"borrowings@{fy}", f"Total borrowings {fy}", "INR", "LT + ST borrowings", fy, lt=lt, st=st):
            ms.add(E.linear(f"borrowings@{fy}", f"Total borrowings {fy}", [(1, lt), (1, st)], "INR",
                            "Long-term + Short-term borrowings"))
        debt = ms.as_input(f"borrowings@{fy}", "Total borrowings")
        if need(f"de_ratio@{fy}", f"Debt / Equity {fy}", "x", "Total borrowings / Total equity", fy, debt=debt, eq=eq):
            ms.add(E.ratio(f"de_ratio@{fy}", f"Debt / Equity {fy}", debt, eq))
        if need(f"net_debt@{fy}", f"Net debt {fy}", "INR", "Borrowings − Cash", fy, debt=debt, cash=cash):
            ms.add(E.linear(f"net_debt@{fy}", f"Net debt {fy}", [(1, debt), (-1, cash)], "INR",
                            "Total borrowings − Cash and bank balances"))
        ebit = ms.as_input(f"ebit@{fy}", "EBIT")
        if need(f"roce@{fy}", f"RoCE {fy}", "%", "EBIT / (Equity + Borrowings) × 100", fy, ebit=ebit, eq=eq, debt=debt):
            ce = E.linear(f"cap_employed@{fy}", f"Capital employed {fy}", [(1, eq), (1, debt)], "INR",
                          "Total equity + Total borrowings (closing)")
            ms.add(ce)
            ms.add(E.ratio(f"roce@{fy}", f"RoCE {fy}", ebit, ms.as_input(f"cap_employed@{fy}", "Capital employed"),
                           as_percent=True))
        rec_, inv = inp(f"trade_receivables@{fy}", "Trade receivables"), inp(f"inventories@{fy}", "Inventories")
        days = MetricInput(name="Days in year", value=D(365), unit="days", period=fy)
        if need(f"receivable_days@{fy}", f"Receivable days {fy}", "days", "Receivables / Revenue × 365", fy,
                rec_=rec_, rev=rev):
            r = E.ratio(f"receivable_days@{fy}", f"Receivable days {fy}", rec_, rev, unit="days")
            ms.add(E.from_value(r.metric_id, r.metric, r.result * 365, "days", "Trade receivables / Revenue × 365",
                                [rec_, rev, days], fy))
        if need(f"inventory_days@{fy}", f"Inventory days (on revenue) {fy}", "days", "Inventories / Revenue × 365",
                fy, inv=inv, rev=rev):
            r = E.ratio(f"inventory_days@{fy}", "x", inv, rev, unit="days")
            ms.add(E.from_value(f"inventory_days@{fy}", f"Inventory days (on revenue) {fy}", r.result * 365, "days",
                                "Inventories / Revenue × 365 (revenue basis; COGS not extracted)", [inv, rev, days], fy))
        # cash flow and capital allocation (summary cash-flow statement; capex rows are printed as negatives)
        cfo = inp(f"cfo@{fy}", "Net cash from operating activities")
        cx1, cx2 = inp(f"capex_ppe@{fy}", "Purchase of PPE"), inp(f"capex_intangible@{fy}", "Purchase of intangibles")
        cx_terms = [(-1, x) for x in (cx1, cx2) if x is not None]
        if cx_terms:
            ms.add(E.linear(f"capex@{fy}", f"Capital expenditure {fy}", cx_terms, "INR",
                            "−(Purchase of PPE + Purchase of intangible assets/CWIP) (cash-flow statement)"
                            + ("" if len(cx_terms) == 2 else "; only one capex line printed")))
        capex = ms.as_input(f"capex@{fy}", "Capital expenditure")
        if need(f"fcf@{fy}", f"Free cash flow {fy}", "INR", "CFO − Capex", fy, cfo=cfo, capex=capex):
            ms.add(E.linear(f"fcf@{fy}", f"Free cash flow {fy}", [(1, cfo), (-1, capex)], "INR",
                            "Net cash from operating activities − Capital expenditure"))
        if need(f"cash_conversion@{fy}", f"Cash conversion (CFO / EBITDA) {fy}", "%", "CFO / EBITDA × 100", fy,
                cfo=cfo, eb=eb):
            ms.add(E.ratio(f"cash_conversion@{fy}", f"Cash conversion (CFO / EBITDA) {fy}", cfo, eb, as_percent=True))
        if need(f"capex_intensity@{fy}", f"Capex / Revenue {fy}", "%", "Capex / Revenue × 100", fy, capex=capex, rev=rev):
            ms.add(E.ratio(f"capex_intensity@{fy}", f"Capex / Revenue {fy}", capex, rev, as_percent=True))
        if i > 0:
            prev = fys[i - 1]
            eq_prev = inp(f"total_equity@{prev}", "Total equity (prior)")
            if need(f"roe@{fy}", f"RoE {fy}", "%", "PAT / Average equity × 100", fy, pat=pat, eq=eq, eq_prev=eq_prev):
                ms.add(E.from_value(f"avg_equity@{fy}", f"Average equity {fy}", (eq.value + eq_prev.value) / 2, "INR",
                                    "(Equity_t + Equity_t−1) / 2", [eq, eq_prev], fy))
                ms.add(E.ratio(f"roe@{fy}", f"RoE {fy}", pat, ms.as_input(f"avg_equity@{fy}", "Average equity"),
                               as_percent=True))
            for base, label in (("revenue_ops", "Revenue"), ("pat", "PAT")):
                c, p = inp(f"{base}@{fy}", f"{label} {fy}"), inp(f"{base}@{prev}", f"{label} {prev}")
                if need(f"{base}_growth@{fy}", f"{label} growth {fy}", "%", "YoY", fy, c=c, p=p):
                    ms.add(E.growth(f"{base}_growth@{fy}", f"{label} growth {fy}", c, p))
            c, p = ms.as_input(f"ebitda@{fy}", f"EBITDA {fy}"), ms.as_input(f"ebitda@{prev}", f"EBITDA {prev}")
            if c and p:
                ms.add(E.growth(f"ebitda_growth@{fy}", f"EBITDA growth {fy}", c, p))
    ob = inp("order_book", "Order book")
    if fys and ob is not None:  # stated order book against the last full year's revenue (a stock vs a flow: not a ratio of like periods)
        rv = inp(f"revenue_ops@{fys[-1]}", f"Revenue {fys[-1]}")
        if need("order_book_cover", f"Order book / Revenue {fys[-1]}", "x", "Order book / Revenue", ob.period, ob=ob, rv=rv):
            ms.add(E.ratio("order_book_cover", f"Order book / Revenue {fys[-1]}", ob, rv, require_same_period=False,
                           formula=f"Order book ({ob.period}) / Revenue from operations {fys[-1]}"))
    for base, label in (("cfo", "Cumulative CFO"), ("fcf", "Cumulative free cash flow"), ("pat", "Cumulative PAT")):
        xs = [ms.as_input(f"{base}@{fy}", f"{base.upper()} {fy}") if base == "fcf" else inp(f"{base}@{fy}", f"{base.upper()} {fy}")
              for fy in fys]
        if fys and all(x is not None for x in xs):
            ms.add(E.linear(f"{base}_cum", f"{label} {fys[0]}–{fys[-1]}", [(1, x) for x in xs], "INR",
                            " + ".join(x.name for x in xs), period=f"{fys[0]}→{fys[-1]}"))
    if len(fys) >= 3:
        a, b = inp(f"revenue_ops@{fys[-1]}", f"Revenue {fys[-1]}"), inp(f"revenue_ops@{fys[0]}", f"Revenue {fys[0]}")
        if a and b:
            ms.add(E.cagr("revenue_cagr", f"Revenue CAGR {fys[0]}→{fys[-1]}", a, b, len(fys) - 1))
        a, b = inp(f"pat@{fys[-1]}", f"PAT {fys[-1]}"), inp(f"pat@{fys[0]}", f"PAT {fys[0]}")
        if a and b:
            ms.add(E.cagr("pat_cagr", f"PAT CAGR {fys[0]}→{fys[-1]}", a, b, len(fys) - 1))
    if stub:
        rev, pat = inp(f"revenue_ops@{stub}", "Revenue (stub)"), inp(f"pat@{stub}", "PAT (stub)")
        if rev and pat:
            ms.add(E.ratio(f"pat_margin@{stub}", f"PAT margin {stub} (not annualised)", pat, rev, as_percent=True))
        if fys and pat and inp(f"pat@{fys[-1]}"):
            # requested 'latest period vs last FY' comparison: must be flagged, never annualised silently
            ms.add(E.growth("pat_stub_vs_fy", f"PAT {stub} vs {fys[-1]}", pat, inp(f"pat@{fys[-1]}", f"PAT {fys[-1]}")))

    # ---------------------------------------------------------------- offer & valuation
    # Upper band first: the bank evaluates at the upper band (AU Treasury, 14-Dec 20:21); the lower band is shown
    # alongside. Ids keep _high / _low; labels say upper / lower.
    lo, hi = inp("price_band_low", "Lower band price"), inp("price_band_high", "Upper band price")
    post, ofs = inp("post_offer_shares", "Post-offer shares"), inp("ofs_shares", "OFS shares")
    fresh = inp("fresh_issue_shares", "Fresh issue shares")
    pre, fresh_amt = inp("pre_offer_shares", "Pre-offer shares"), inp("fresh_issue_amount", "Fresh issue amount")
    latest = fys[-1] if fys else None
    post_at: dict[str, MetricInput | None] = {"low": post, "high": post}
    fresh_at: dict[str, MetricInput | None] = {"low": fresh, "high": fresh}
    if fresh is None and fresh_amt is not None:
        # a fresh issue stated in rupees: the share count, and so post-issue shares and market cap, depend on the band
        for tag, px in (("high", hi), ("low", lo)):
            if px is None:
                continue
            ms.add(band.shares_for_amount(f"fresh_shares_{tag}", f"Fresh issue shares @ {BAND[tag]} band",
                                          fresh_amt, px))
            fresh_at[tag] = ms.as_input(f"fresh_shares_{tag}", f"Fresh issue shares @ {BAND[tag]} band")
            if post is None and pre is not None:
                ms.add(E.linear(f"post_shares_{tag}", f"Post-offer shares @ {BAND[tag]} band",
                                [(1, pre), (1, fresh_at[tag])], "shares", "Pre-offer shares + Fresh issue shares",
                                period="OFFER", require_same_period=False))
                post_at[tag] = ms.as_input(f"post_shares_{tag}", f"Post-offer shares @ {BAND[tag]} band")
    for tag, px in (("high", hi), ("low", lo)):
        post, fresh = post_at[tag], fresh_at[tag]
        if need(f"mcap_{tag}", f"Post-issue market cap @ {BAND[tag]} band", "INR", "Price × Post-offer shares",
                "OFFER", px=px, post=post):
            ms.add(E.product(f"mcap_{tag}", f"Post-issue market cap @ {BAND[tag]} band", px, post, "INR",
                             period="OFFER"))
        if need(f"issue_size_{tag}", f"Issue size @ {BAND[tag]} band", "INR", "Price × (OFS + Fresh)", "OFFER",
                px=px, ofs=ofs, fresh=fresh):
            # one share total when the fresh issue is in shares; per band when it is a rupee amount
            tid = "offer_shares_total" if fresh_at["high"] is fresh_at["low"] else f"offer_shares_total_{tag}"
            tot = E.linear(tid, "Total offer shares" + ("" if tid == "offer_shares_total" else f" @ {BAND[tag]} band"),
                           [(1, ofs), (1, fresh)], "shares", "OFS shares + Fresh issue shares", period="OFFER",
                           require_same_period=False)
            if ms.get(tid) is None:
                ms.add(tot)
            if tid != "offer_shares_total" and tag == "high" and ms.get("offer_shares_total") is None:
                ms.add(tot.model_copy(update={"metric_id": "offer_shares_total",
                                               "metric": "Total offer shares (upper band)"}))
            ms.add(E.product(f"issue_size_{tag}", f"Issue size @ {BAND[tag]} band", px,
                             ms.as_input(tid, "Total offer shares"), "INR", period="OFFER"))
        eps = inp(f"eps_diluted@{latest}", f"Diluted EPS {latest}")
        if need(f"pe_{tag}", f"P/E @ {BAND[tag]} band (diluted {latest})", "x", "Price / Diluted EPS", "OFFER", px=px, eps=eps):
            ms.add(E.ratio(f"pe_{tag}", f"P/E @ {BAND[tag]} band (diluted EPS {latest})", px, eps, require_same_period=False))
        mc = ms.as_input(f"mcap_{tag}", "Market cap")
        rev = inp(f"revenue_ops@{latest}", f"Revenue {latest}")
        if need(f"ps_{tag}", f"Market cap / Revenue @ {BAND[tag]} band", "x", "Mcap / Revenue", "OFFER", mc=mc, rev=rev):
            ms.add(E.ratio(f"ps_{tag}", f"Market cap / Revenue @ {BAND[tag]} band ({latest})", mc, rev,
                           require_same_period=False))
        debt, cash = ms.as_input(f"borrowings@{latest}", "Borrowings"), inp(f"cash@{latest}", "Cash")
        eb = ms.as_input(f"ebitda@{latest}", f"EBITDA {latest}")
        if need(f"ev_ebitda_{tag}", f"EV/EBITDA @ {BAND[tag]} band", "x", "(Mcap + Debt − Cash) / EBITDA", "OFFER",
                mc=mc, debt=debt, cash=cash, eb=eb):
            ev = E.linear(f"ev_{tag}", f"Enterprise value @ {BAND[tag]} band", [(1, mc), (1, debt), (-1, cash)], "INR",
                          "Market cap + Borrowings − Cash", period="OFFER", require_same_period=False)
            ms.add(ev)
            ms.add(E.ratio(f"ev_ebitda_{tag}", f"EV/EBITDA @ {BAND[tag]} band ({latest})", ms.as_input(f"ev_{tag}", "EV"), eb,
                           require_same_period=False))
        nav = inp(f"nav_per_share@{latest}", f"NAV per share {latest}")
        if need(f"pb_{tag}", f"P/B @ {BAND[tag]} band", "x", "Price / NAV per share", "OFFER", px=px, nav=nav):
            ms.add(E.ratio(f"pb_{tag}", f"P/B @ {BAND[tag]} band (NAV {latest})", px, nav, require_same_period=False))
    post, fresh = inp("post_offer_shares", "Post-offer shares"), fresh_at["high"]
    band.convert_lower_band_facts(inp, ms)
    pe_hi, peer = ms.as_input("pe_high", "P/E @ upper band"), inp("peer_pe_avg", "Peer average P/E")
    if need("pe_vs_peers", "P/E premium/(discount) vs peer average", "%", "(P/E @ upper band / Peer avg P/E − 1) × 100",
            "OFFER", pe_hi=pe_hi, peer=peer):
        r = E.ratio("pe_vs_peers", "x", pe_hi, peer, require_same_period=False)
        ms.add(E.from_value("pe_vs_peers", "P/E premium/(discount) vs peer average", (r.result - 1) * 100, "%",
                            "(P/E @ upper band / Peer average P/E − 1) × 100", [pe_hi, peer], "OFFER"))
    peer_rows = [inp(k) for k in sorted(facts) if k.startswith("peer_pe_row_")]
    peer_rows = [x for x in peer_rows if x is not None]
    if peer_rows:
        ms.add(E.from_value("peer_pe_avg_computed", "Peer average P/E (recomputed from peer rows)",
                            sum((x.value for x in peer_rows), D(0)) / len(peer_rows), "x",
                            "Σ peer P/E / number of peers (arithmetic mean, as the RHP states)", peer_rows, "OFFER"))
    if need("ofs_pct", "OFS share of offer", "%", "OFS / (OFS + Fresh) × 100", "OFFER", ofs=ofs,
            tot=ms.as_input("offer_shares_total")):
        ms.add(E.ratio("ofs_pct", "OFS share of offer", ofs, ms.as_input("offer_shares_total", "Total offer shares"),
                       as_percent=True, require_same_period=False))
    if fresh is not None and hi is not None:
        ms.add(E.product("fresh_proceeds_high", "Proceeds to company (fresh issue) @ upper band", fresh, hi, "INR",
                         formula="Fresh issue shares × Cap price (0 for OFS-only offers)", period="OFFER"))
    lot = inp("lot_size", "Bid lot")
    if need("lot_value_high", "Minimum application value @ upper band", "INR", "Lot × Upper band", "OFFER", lot=lot, hi=hi):
        ms.add(E.product("lot_value_high", "Minimum application value @ upper band", lot, hi, "INR", period="OFFER"))
    if lot is not None and lo is not None:
        ms.add(E.product("lot_value_low", "Minimum application value @ lower band", lot, lo, "INR", period="OFFER"))

    # ---------------------------------------------------------------- shareholding & free float
    ppre, et = inp("promoter_group_pre_shares", "Promoter & group pre-offer"), \
        inp("employee_trust_shares", "Employee trust shares")
    ofs_rows = [inp(k) for k in sorted(facts) if k.startswith("promoter_ofs_row_")]
    ofs_rows = [r for r in ofs_rows if r is not None]
    pofs = None
    if ofs_rows:
        ms.add(E.linear("promoter_ofs_shares", "Shares offered by promoters & promoter group",
                        [(1, r) for r in ofs_rows], "shares", "Σ promoter / promoter-group selling-shareholder rows",
                        period="OFFER", require_same_period=False))
        pofs = ms.as_input("promoter_ofs_shares", "Promoter OFS")
    if need("promoter_post_shares", "Promoter & group shares post-offer", "shares", "Pre − Promoter OFS", "OFFER",
            ppre=ppre, pofs=pofs):
        ms.add(E.linear("promoter_post_shares", "Promoter & group shares post-offer", [(1, ppre), (-1, pofs)],
                        "shares", "Promoter & group pre-offer shares − Promoter OFS shares", period="OFFER",
                        require_same_period=False))
        pp = ms.as_input("promoter_post_shares", "Promoter post-offer shares")
        if post:
            ms.add(E.ratio("promoter_post_pct", "Promoter & group holding post-offer", pp, post, as_percent=True,
                           require_same_period=False))
        if need("free_float_post_pct", "Post-issue free float", "%", "(Post shares − Promoter post − Employee trust) / "
                "Post shares × 100", "OFFER", post=post, pp=pp, et=et):
            ff = E.linear("public_post_shares", "Public shares post-offer", [(1, post), (-1, pp), (-1, et)], "shares",
                          "Post-offer shares − Promoter & group post − Employee trust (non-public)", period="OFFER",
                          require_same_period=False)
            ms.add(ff)
            ms.add(E.ratio("free_float_post_pct", "Post-issue free float", ms.as_input("public_post_shares",
                           "Public shares post-offer"), post, as_percent=True, require_same_period=False))

    fv = inp("face_value", "Face value")
    if fv is not None and post_at["high"] is not None:
        ms.add(E.product("company_paidup_capital", "Issuer paid-up share capital post-issue (upper band)",
                         post_at["high"], fv, "INR", "Post-offer shares × Face value", "OFFER"))

    # ---------------------------------------------------------------- anchor analysis
    ash, apx = inp("anchor_shares", "Anchor shares"), inp("anchor_price", "Anchor price")
    if need("anchor_amount", "Anchor book size", "INR", "Anchor shares × Anchor price", "OFFER", ash=ash, apx=apx):
        ms.add(E.product("anchor_amount", "Anchor book size", ash, apx, "INR", period="OFFER"))
    if need("anchor_pct_offer", "Anchor share of total offer", "%", "Anchor / Offer shares × 100", "OFFER",
            ash=ash, tot=ms.as_input("offer_shares_total")):
        ms.add(E.ratio("anchor_pct_offer", "Anchor share of total offer", ash,
                       ms.as_input("offer_shares_total", "Total offer shares"), as_percent=True,
                       require_same_period=False))
    qib, emp = inp("qib_portion_pct", "QIB %"), inp("employee_reservation_shares", "Employee reservation")
    tot = ms.as_input("offer_shares_total", "Total offer shares")
    if need("anchor_pct_qib", "Anchor share of QIB portion", "%", "Anchor / ((Offer − Employee) × QIB%) × 100",
            "OFFER", ash=ash, qib=qib, emp=emp, tot=tot):
        net = E.linear("net_offer_shares", "Net offer shares", [(1, tot), (-1, emp)], "shares",
                       "Total offer − Employee reservation", period="OFFER", require_same_period=False)
        ms.add(net)
        q = E.from_value("qib_portion_shares", "QIB portion (shares)", net.result * qib.value / 100, "shares",
                         "Net offer × QIB %", [ms.as_input("net_offer_shares", "Net offer"), qib], "OFFER")
        ms.add(q)
        ms.add(E.ratio("anchor_pct_qib", "Anchor share of QIB portion", ash, ms.as_input("qib_portion_shares",
                       "QIB portion"), as_percent=True, require_same_period=False))
    rows = sorted([f for k, f in facts.items() if k.startswith("anchor_row_") and isinstance(f.value, Decimal)],
                  key=lambda f: f.value, reverse=True)
    if rows and ash:
        tot_rows = sum((f.value for f in rows), D(0))
        ins = [MetricInput(name=f.field_name, field_id=f.field_id, value=f.value, unit="shares", source=f.source)
               for f in rows]
        ms.add(E.from_value("anchor_rows_sum", "Sum of anchor table rows", tot_rows, "shares",
                            "Σ shares across anchor table rows (reconciles to letter total)", ins, "OFFER"))
        if tot_rows != ash.value:
            ms.records[-1].exception_status = CalcStatus.NOT_MEANINGFUL
            ms.records[-1].note = f"table sum {tot_rows} ≠ letter total {ash.value}"
        top5 = sum((f.value for f in rows[:5]), D(0))
        ms.add(E.from_value("anchor_top5_pct", "Top-5 anchor concentration", top5 / ash.value * 100, "%",
                            "Σ top-5 rows / Anchor shares × 100", ins[:5] + [ash], "OFFER"))
        ms.add(E.from_value("anchor_investor_rows", "Anchor allocation rows (schemes)", D(len(rows)), "count",
                            "count of scheme-level rows in the anchor allocation table", ins, "OFFER"))

        mf_rows = [inp(k) for k in sorted(facts) if k.startswith("anchor_mf_row_")]
        mf_rows = [r for r in mf_rows if r is not None]
        mf_names = {facts[r.field_id].field_name.split(": ", 1)[-1] for r in mf_rows}
        if mf_rows:
            s_mf = sum((r.value for r in mf_rows), D(0))
            ms.add(E.from_value("anchor_mf_shares", "Anchor shares to domestic MFs (Σ MF schedule)", s_mf, "shares",
                                "Σ shares in the scheme-wise MF schedule of the anchor letter", mf_rows, "OFFER"))
            ms.add(E.from_value("anchor_mf_schemes", "MF schemes in anchor book (counted)", D(len(mf_rows)), "count",
                                "count of rows in the MF schedule", mf_rows, "OFFER"))

        def cat(name: str) -> str:
            return anchor_category(name, mf_names)
        for c, label in (("mutual_fund", "Domestic MF share of anchor book"), ("insurer", "Insurer share of anchor book"),
                         ("pension", "Pension fund share of anchor book"), ("fpi_other", "FPI/other share of anchor book")):
            s = sum((f.value for f in rows if cat(f.field_name.split(": ", 1)[-1]) == c), D(0))
            ms.add(E.from_value(f"anchor_{c}_pct", label, s / ash.value * 100, "%",
                                "Σ rows in category / Anchor shares × 100 (category rules: config/anchor_categories.yaml; reviewer "
                                "to confirm)", [ash], "OFFER"))

    # ---------------------------------------------------------------- bank proposal, holding and limits
    if proposal and proposal.application_amount is not None:
        amt = MetricInput(name="Proposed application amount" + (" (SYNTHETIC)" if proposal.synthetic else ""),
                          value=proposal.application_amount, unit="INR", period="OFFER")
        for tag, px, sfx in (("high", hi, ""), ("low", lo, "_low")):  # upper band first; lower shown alongside
            pst = post_at[tag] or post
            if px and lot and pst:
                lots = (amt.value / (px.value * lot.value)).to_integral_value(rounding=ROUND_FLOOR)
                shares = lots * lot.value
                ms.add(E.from_value(f"bank_shares{sfx}", f"Bank shares applied (whole lots @ {BAND[tag]} band)", shares,
                                    "shares", f"floor(Amount / ({BAND[tag].capitalize()} band × Lot)) × Lot",
                                    [amt, px, lot], "OFFER"))
                ms.add(E.ratio(f"bank_holding_post_pct{sfx}", f"Bank holding post-issue @ {BAND[tag]} band (if fully "
                               "allotted)", ms.as_input(f"bank_shares{sfx}", "Bank shares"), pst, as_percent=True,
                               require_same_period=False))
        for mid, label, existing in (("industry_group_exposure_after", "Industry/group exposure after allotment",
                                      proposal.industry_existing),
                                     ("issuer_exposure_after", "Issuer exposure after allotment", proposal.issuer_existing),
                                     ("annual_ipo_utilised_after", "Annual IPO utilisation after", proposal.annual_ipo_utilised),
                                     ("cme_utilised_after", "CME utilisation after", proposal.cme_utilised)):
            if existing is None:
                ms.add(E.missing(mid, label, "INR", "Existing + Proposed", "OFFER", ["existing exposure"]))
                continue
            ex = MetricInput(name="Existing exposure" + (" (SYNTHETIC)" if proposal.synthetic else ""), value=existing,
                             unit="INR", period="OFFER")
            ms.add(E.linear(mid, label, [(1, ex), (1, amt)], "INR", "Existing exposure + Proposed application",
                            period="OFFER", require_same_period=False))
        syn = " (SYNTHETIC)" if proposal.synthetic else ""
        if proposal.direct_cme_utilised is not None:  # RBI direct CME: equity investments at cost
            ex = MetricInput(name="Direct CME utilised" + syn, value=proposal.direct_cme_utilised, unit="INR",
                             period="OFFER")
            ms.add(E.linear("direct_cme_after", "Direct CME after allotment", [(1, ex), (1, amt)], "INR",
                            "Direct CME utilised + Proposed application (at cost)", period="OFFER",
                            require_same_period=False))
        fv, bsh = inp("face_value", "Face value"), ms.as_input("bank_shares", "Bank shares applied @ upper band")
        if fv is not None and bsh is not None:  # BR Act s.19(2): share capital held, at face value
            held = MetricInput(name="Shares already held" + syn, value=proposal.issuer_holding_shares or D(0),
                               unit="shares", period="OFFER")
            tot_sh = E.linear("bank_holding_shares_after", "Bank shares held after allotment", [(1, held), (1, bsh)],
                              "shares", "Shares already held + Shares applied (upper band)", period="OFFER",
                              require_same_period=False)
            ms.add(tot_sh)
            ms.add(E.product("bank_holding_paidup_after", "Paid-up value of shares held after allotment",
                             ms.as_input("bank_holding_shares_after", "Shares held"), fv, "INR",
                             "Shares held × Face value", "OFFER"))
    return ms
