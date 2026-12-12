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
            return (PASS, "") if rev + oi == ti else (FAIL, f"{rev} + {oi} ≠ {ti}")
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

    return out


def apply_checks(facts: dict[str, Any], checks: list[Check]) -> dict[str, list[str]]:
    """Field -> ids of failed checks it takes part in. Callers move those fields to needs_review."""
    failed: dict[str, list[str]] = {}
    for c in checks:
        if c.status == FAIL:
            for f in c.fields:
                if f in facts:
                    failed.setdefault(f, []).append(c.id)
    return failed
