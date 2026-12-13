# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Cross-field consistency checks: identities that must hold between extracted values of one RHP.

A check that fails does not pick a winner: every field it involves is sent to MANUAL REVIEW (needs_review) with the
check named in the note. A check that passes is recorded as corroboration (a ranker feature). A check whose inputs
are missing is "n/a" and changes nothing. All arithmetic is Decimal and exact unless a tolerance is stated.
"""
from __future__ import annotations

import datetime as dt
import re
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

PASS, FAIL, NA = "pass", "fail", "n/a"


@dataclass
class Check:
    id: str
    description: str
    fields: list[str]
    status: str
    detail: str = ""


def _num(facts: dict[str, Any], fid: str) -> Decimal | None:
    f = facts.get(fid)
    if f is None:
        return None
    v = f.get("value") if isinstance(f, dict) else getattr(f, "value", None)
    st = f.get("validation_status") if isinstance(f, dict) else getattr(getattr(f, "validation_status", None),
                                                                         "value", None)
    if v is None or st in ("not_found", "rejected", "conflict"):
        return None
    try:
        return Decimal(str(v))
    except Exception:  # noqa: BLE001
        return None


def _ulp(facts: dict[str, Any], fid: str) -> Decimal:
    """One unit in the last printed digit, in base units: '9,974.85' (₹ lakh) -> 0.01 lakh = ₹1,000. Statements are
    printed rounded, so an identity between printed figures holds only to within the rounding of each figure."""
    f = facts.get(fid)
    if f is None:
        return Decimal(0)
    raw = f.get("raw_text") if isinstance(f, dict) else getattr(f, "raw_text", None)
    v = _num(facts, fid)
    m = re.fullmatch(r"\(?-?[\d,]+(?:\.(\d+))?\)?", (raw or "").strip())
    if not m or v is None:
        return Decimal(0)
    printed = Decimal(raw.strip().strip("()").replace(",", ""))
    if printed == 0:
        return Decimal(0)
    scale = abs(v / printed)
    return scale * Decimal(1).scaleb(-len(m.group(1) or ""))


def _date(facts: dict[str, Any], fid: str) -> dt.date | None:
    f = facts.get(fid)
    v = (f.get("value") if isinstance(f, dict) else getattr(f, "value", None)) if f is not None else None
    if not v:
        return None
    m = re.search(r"([A-Za-z]+)\s+(\d{1,2}),?\s+(\d{4})", str(v))
    if not m:
        return None
    try:
        return dt.datetime.strptime(f"{m.group(1)[:3]} {m.group(2)} {m.group(3)}", "%b %d %Y").date()
    except ValueError:
        return None


def _periods(facts: dict[str, Any], fam: str) -> list[str]:
    return sorted({k.split("@", 1)[1] for k in facts if k.startswith(fam + "@")})


def run_checks(facts: dict[str, Any]) -> list[Check]:
    out: list[Check] = []

    def add(cid: str, desc: str, fields: list[str], fn: Callable[[], tuple[str, str]]) -> None:
        status, detail = fn()
        out.append(Check(cid, desc, fields, status, detail))

    n = lambda f: _num(facts, f)  # noqa: E731

    def shares_bridge() -> tuple[str, str]:
        pre, post, fresh = n("pre_offer_shares"), n("post_offer_shares"), n("fresh_issue_shares")
        if None in (pre, post, fresh):
            return NA, ""
        return (PASS, "") if pre + fresh == post else (FAIL, f"{pre} + {fresh} ≠ {post}")
    add("C1", "pre-offer shares + fresh-issue shares = post-offer shares",
        ["pre_offer_shares", "fresh_issue_shares", "post_offer_shares"], shares_bridge)

    def ofs_within() -> tuple[str, str]:
        pre, ofs = n("pre_offer_shares"), n("ofs_shares")
        if None in (pre, ofs):
            return NA, ""
        return (PASS, "") if Decimal(0) <= ofs <= pre else (FAIL, f"OFS {ofs} > pre-offer {pre}")
    add("C2", "OFS shares ≤ pre-offer shares", ["ofs_shares", "pre_offer_shares"], ofs_within)

    def promoter_within() -> tuple[str, str]:
        pre, pg = n("pre_offer_shares"), n("promoter_group_pre_shares")
        if None in (pre, pg):
            return NA, ""
        return (PASS, "") if Decimal(0) < pg <= pre else (FAIL, f"promoter group {pg} > pre-offer {pre}")
    add("C3", "promoter-group shares ≤ pre-offer shares", ["promoter_group_pre_shares", "pre_offer_shares"],
        promoter_within)

    def band() -> tuple[str, str]:
        lo, hi = n("price_band_low"), n("price_band_high")
        if None in (lo, hi):
            return NA, ""
        # SEBI: cap ≤ 120% of floor (and ≥ 105% of floor from 2022); outside that the numbers are misread
        return (PASS, "") if lo <= hi <= lo * Decimal("1.2") else (FAIL, f"band {lo}–{hi} outside SEBI 120% rule")
    add("C4", "price band floor ≤ cap ≤ 1.2 × floor", ["price_band_low", "price_band_high"], band)

    def alloc() -> tuple[str, str]:
        q, ni, r = n("qib_portion_pct"), n("nii_portion_pct"), n("rii_portion_pct")
        if None in (q, ni, r):
            return NA, ""
        return (PASS, "") if q + ni + r == 100 else (FAIL, f"{q}+{ni}+{r} ≠ 100")
    add("C5", "QIB % + NII % + retail % = 100", ["qib_portion_pct", "nii_portion_pct", "rii_portion_pct"], alloc)

    def dates() -> tuple[str, str]:
        a, o, c = _date(facts, "anchor_bid_date"), _date(facts, "bid_open_date"), _date(facts, "bid_close_date")
        if None in (o, c):
            return NA, ""
        if not o <= c or (a and not a < o):
            return FAIL, f"anchor {a}, open {o}, close {c} out of order"
        return (PASS, "") if (c - o).days <= 10 else (FAIL, f"bid window {(c - o).days} days")
    add("C6", "anchor date < bid open ≤ bid close (window ≤ 10 days)",
        ["anchor_bid_date", "bid_open_date", "bid_close_date"], dates)

    def face() -> tuple[str, str]:
        fv = n("face_value")
        if fv is None:
            return NA, ""
        return (PASS, "") if fv in (Decimal(1), Decimal(2), Decimal(5), Decimal(10)) else (FAIL, f"face value {fv}")
    add("C7", "face value is ₹1, 2, 5 or 10", ["face_value"], face)

    for per in _periods(facts, "total_income"):
        def income(per: str = per) -> tuple[str, str]:
            ti, rev, oi = n(f"total_income@{per}"), n(f"revenue_ops@{per}"), n(f"other_income@{per}")
            if None in (ti, rev, oi):
                return NA, ""
            tol = sum(_ulp(facts, f"{f}@{per}") for f in ("total_income", "revenue_ops", "other_income"))
            return (PASS, "") if abs(rev + oi - ti) <= tol else (FAIL, f"{rev} + {oi} ≠ {ti}")
        add(f"C8@{per}", f"revenue + other income = total income ({per})",
            [f"revenue_ops@{per}", f"other_income@{per}", f"total_income@{per}"], income)

    for per in _periods(facts, "pat"):
        def sign(per: str = per) -> tuple[str, str]:
            pat, eps = n(f"pat@{per}"), n(f"eps_basic@{per}")
            if None in (pat, eps) or pat == 0 or eps == 0:
                return NA, ""
            return (PASS, "") if (pat > 0) == (eps > 0) else (FAIL, f"PAT {pat} and EPS {eps} differ in sign")
        add(f"C9@{per}", f"profit and basic EPS have the same sign ({per})", [f"pat@{per}", f"eps_basic@{per}"], sign)

        def diluted(per: str = per) -> tuple[str, str]:
            b, d = n(f"eps_basic@{per}"), n(f"eps_diluted@{per}")
            if None in (b, d):
                return NA, ""
            return (PASS, "") if abs(d) <= abs(b) else (FAIL, f"|diluted {d}| > |basic {b}|")
        add(f"C10@{per}", f"|diluted EPS| ≤ |basic EPS| ({per})", [f"eps_basic@{per}", f"eps_diluted@{per}"], diluted)

    # ---- offer size (cover "Details of the Offer" table) ----
    def offer_shares() -> tuple[str, str]:
        tot, fresh, ofs = n("total_offer_shares"), n("fresh_issue_shares"), n("ofs_shares")
        if None in (tot, fresh, ofs):
            return NA, ""
        return (PASS, "") if fresh + ofs == tot else (FAIL, f"fresh {fresh} + OFS {ofs} ≠ total offer {tot}")
    add("C11", "fresh-issue shares + OFS shares = total offer shares",
        ["fresh_issue_shares", "ofs_shares", "total_offer_shares"], offer_shares)

    def offer_amount() -> tuple[str, str]:
        tot, fresh, ofs = n("total_offer_amount"), n("fresh_issue_amount"), n("ofs_amount")
        if None in (tot, fresh, ofs):
            return NA, ""
        # each amount is printed rounded (to 0.01 of its unit): allow 0.1%
        return (PASS, "") if abs(fresh + ofs - tot) <= tot * Decimal("0.001") else (
            FAIL, f"fresh ₹{fresh} + OFS ₹{ofs} ≠ total ₹{tot}")
    add("C12", "fresh-issue amount + OFS amount = issue size (printed amounts)",
        ["fresh_issue_amount", "ofs_amount", "total_offer_amount"], offer_amount)

    def band_size() -> tuple[str, str]:
        hi, sh, amt = n("price_band_high"), n("total_offer_shares"), n("total_offer_amount")
        if None in (hi, sh, amt) or amt == 0:
            return NA, ""
        implied = hi * sh
        return (PASS, "") if abs(implied - amt) <= amt * Decimal("0.005") else (
            FAIL, f"cap ₹{hi} × {sh} shares = ₹{implied}, issue size printed ₹{amt}")
    add("C13", "price-band cap × total offer shares ≈ issue size (±0.5%)",
        ["price_band_high", "total_offer_shares", "total_offer_amount"], band_size)

    # ---- balance sheet ties, per period ----
    for per in _periods(facts, "total_assets"):
        def tie(per: str = per) -> tuple[str, str]:
            ta, tel = n(f"total_assets@{per}"), n(f"total_equity_liabilities@{per}")
            if None in (ta, tel):
                return NA, ""
            return (PASS, "") if ta == tel else (FAIL, f"total assets {ta} ≠ total equity and liabilities {tel}")
        add(f"C14@{per}", f"total assets = total equity and liabilities ({per})",
            [f"total_assets@{per}", f"total_equity_liabilities@{per}"], tie)

        def parts(per: str = per) -> tuple[str, str]:
            ta = n(f"total_assets@{per}")
            if ta is None:
                return NA, ""
            got = {f: n(f"{f}@{per}") for f in BS_PARTS}
            got = {f: v for f, v in got.items() if v is not None}
            if not got:
                return NA, ""
            # asset-side items sit inside total assets; borrowings sit inside total liabilities (= assets − equity),
            # which can exceed total assets when equity is negative
            over = [f"{f} {got[f]}" for f in ASSET_PARTS + ("total_equity",) if f in got and got[f] > ta]
            cur = sum((got.get(f, Decimal(0)) for f in ASSET_PARTS), Decimal(0))
            if cur > ta:
                over.append(f"cash + inventories + receivables {cur}")
            te = got.get("total_equity")
            debt = sum((got.get(f, Decimal(0)) for f in ("lt_borrowings", "st_borrowings")), Decimal(0))
            if te is not None and debt > ta - te:
                over.append(f"borrowings {debt} > total liabilities {ta - te}")
            return (PASS, "") if not over else (FAIL, f"{'; '.join(over)} (total assets {ta})")
        add(f"C15@{per}", f"assets-side items ≤ total assets; borrowings ≤ total liabilities ({per})",
            [f"total_assets@{per}"] + [f"{f}@{per}" for f in BS_PARTS if f"{f}@{per}" in facts], parts)

    # ---- restated periods in order ----
    stmt = [k for k in facts if k.split("@")[0] in STATEMENT_FAMS and "@" in k and _num(facts, k) is not None]

    def years() -> tuple[str, str]:
        fys = sorted({int(k.split("@FY")[1]) for k in stmt if "@FY" in k})
        stubs = sorted({k.split("@", 1)[1] for k in stmt if re.search(r"@(?:\d{1,2}M|AT)-\d{4}-\d{2}-\d{2}$", k)})
        if not fys:
            return NA, ""
        if fys != list(range(fys[0], fys[-1] + 1)) or len(fys) > 5:
            return FAIL, f"restated fiscal years {fys} are not consecutive"
        latest_fy_end = dt.date(fys[-1], 3, 31)
        for sp in stubs:
            y, mth, d = (int(x) for x in sp.split("-", 1)[1].split("-"))
            end = dt.date(y, mth, d)
            if sp.startswith("AT-") and end == latest_fy_end:
                continue
            # a stub ends after the latest full year (current stub) or a year earlier (its comparative)
            if not (latest_fy_end - dt.timedelta(days=366) < end <= latest_fy_end + dt.timedelta(days=366)):
                return FAIL, f"stub period {sp} does not follow FY{fys[-1]}"
        return PASS, ""
    add("C16", "restated periods are consecutive fiscal years with stubs after the latest year", stmt, years)

    # ---- per-share figures against totals (latest fiscal year only: share counts move with issues and bonuses,
    # and restated EPS of earlier years uses older weighted counts). The band catches scale slips (×10, ×100). ----
    fys = sorted(k.split("@")[1] for k in facts if k.startswith("pat@FY"))
    if fys:
        fy = fys[-1]

        def eps_vs_pat(fy: str = fy) -> tuple[str, str]:
            pat, eps, pre = n(f"pat@{fy}"), n(f"eps_basic@{fy}"), n("pre_offer_shares")
            if None in (pat, eps, pre) or eps == 0 or pre == 0 or pat == 0:
                return NA, ""
            r = pat / eps / pre
            return (PASS, "") if Decimal("0.5") <= r <= Decimal("1.2") else (
                FAIL, f"PAT / basic EPS = {pat / eps:.0f} shares, {r:.2f}× the pre-offer {pre}")
        add(f"C17@{fy}", f"PAT / basic EPS within 0.5–1.2× pre-offer shares ({fy})",
            [f"pat@{fy}", f"eps_basic@{fy}", "pre_offer_shares"], eps_vs_pat)

        def nav(fy: str = fy) -> tuple[str, str]:
            te, nv, pre = n(f"total_equity@{fy}"), n(f"nav_per_share@{fy}"), n("pre_offer_shares")
            if None in (te, nv, pre) or nv <= 0 or pre == 0:
                return NA, ""
            r = te / nv / pre
            return (PASS, "") if Decimal("0.4") <= r <= Decimal("1.25") else (
                FAIL, f"total equity / NAV per share = {te / nv:.0f} shares, {r:.2f}× the pre-offer {pre}")
        add(f"C18@{fy}", f"total equity / NAV per share within 0.4–1.25× pre-offer shares ({fy})",
            [f"total_equity@{fy}", f"nav_per_share@{fy}", "pre_offer_shares"], nav)

    return out


BS_PARTS = ("total_equity", "cash", "inventories", "trade_receivables", "lt_borrowings", "st_borrowings")
ASSET_PARTS = ("cash", "inventories", "trade_receivables")
STATEMENT_FAMS = {"revenue_ops", "other_income", "total_income", "total_expenses", "finance_costs", "dep_amort", "pbt",
                  "pat", "eps_basic", "eps_diluted", "total_equity", "cash", "total_assets", "inventories",
                  "trade_receivables", "lt_borrowings", "st_borrowings", "total_equity_liabilities"}


def apply_checks(facts: dict[str, Any], checks: list[Check]) -> dict[str, list[str]]:
    """Field -> ids of failed checks it takes part in. Callers move those fields to needs_review."""
    failed: dict[str, list[str]] = {}
    for c in checks:
        if c.status == FAIL:
            for f in c.fields:
                if f in facts:
                    failed.setdefault(f, []).append(c.id)
    return failed
