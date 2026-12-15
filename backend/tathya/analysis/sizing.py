# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Sizing calculator at the upper band (brief 5.5; AU session 08:27–09:08).

For each limit the bank applies (internal exposure limits, board-policy holding cap, RBI ceilings), the headroom
before this application is turned into the most whole lots it allows at the upper band; the smallest is the binding
constraint. For an amount the reviewer types, the calculator shows the lots it buys and the position against every
limit afterwards. TATHYA never proposes a size: the ceiling is arithmetic on the limits, and the final size is entered
by a person (reviewer/approver) and audited. Internal data: Restricted roles only."""
from __future__ import annotations

import pathlib
from decimal import ROUND_FLOOR, Decimal
from typing import Any

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]


def _d(x: Any) -> Decimal | None:
    try:
        return None if x is None or x == "" else Decimal(str(x))
    except ArithmeticError:
        return None


def _fact(run: dict, fid: str) -> Decimal | None:
    f = (run.get("facts") or {}).get(fid)
    return _d(f.get("value")) if f and f.get("validation_status") not in ("conflict", "rejected", "not_found") else None


def _rule_threshold(run: dict, path: str, rid: str) -> Decimal | None:
    over = ((run.get("proposal") or {}).get("policy_limits") or {}).get(rid)
    if over and _d(over.get("threshold")) is not None:
        return _d(over["threshold"])
    p = ROOT / path
    if not p.exists():
        return None
    r = next((x for x in yaml.safe_load(p.read_text()).get("rules", []) if x["id"] == rid), None)
    return _d(r.get("threshold")) if r else None


def sizing(run: dict[str, Any], amount: Decimal | None = None) -> dict[str, Any]:
    price, lot = _fact(run, "price_band_high"), _fact(run, "lot_size")
    post, fv = _fact(run, "post_offer_shares"), _fact(run, "face_value")
    prop = run.get("proposal") or {}
    g = lambda k: _d(prop.get(k))  # noqa: E731
    syn = bool(prop.get("synthetic"))
    if not price or not lot:
        return {"status": "NOT COMPUTABLE", "reason": "upper band price or bid lot not found", "constraints": []}
    lot_value = price * lot
    cons: list[dict[str, Any]] = []

    def amount_limit(cid: str, label: str, source: str, limit: Decimal | None, used: Decimal | None) -> None:
        if limit is None or used is None:
            cons.append({"id": cid, "label": label, "source": source, "status": "DATA MISSING", "max_lots": None})
            return
        head = limit - used
        lots = max(Decimal(0), (head / lot_value).to_integral_value(rounding=ROUND_FLOOR))
        cons.append({"id": cid, "label": label, "source": source, "limit_inr": str(limit), "used_inr": str(used),
                     "headroom_inr": str(head), "max_lots": int(lots), "basis": "amount at cost"})

    def share_limit(cid: str, label: str, source: str, max_shares: Decimal | None, strict: bool = False) -> None:
        if max_shares is None:
            cons.append({"id": cid, "label": label, "source": source, "status": "DATA MISSING", "max_lots": None})
            return
        held = g("issuer_holding_shares") or Decimal(0)
        room = max_shares - held
        lots = (room / lot).to_integral_value(rounding=ROUND_FLOOR)
        if strict and lots * lot == room:  # a "below X%" cap: exactly X% is not allowed
            lots -= 1
        lots = max(Decimal(0), lots)
        cons.append({"id": cid, "label": label, "source": source, "max_shares": str(max_shares), "held_shares": str(held),
                     "headroom_inr": str((room * price).quantize(Decimal(1))), "max_lots": int(lots),
                     "basis": "shares at the upper band"})

    amount_limit("L1_ISSUER_LIMIT", "Single-issuer limit", "internal data (Exposures)", g("issuer_limit"), g("issuer_existing"))
    amount_limit("R6_GROUP_CONC", "Industry / group limit", "internal data (Exposures)", g("industry_limit"),
                 g("industry_existing"))
    amount_limit("L2_ANNUAL_IPO_LIMIT", "Annual IPO investment limit", "internal data (CME_Position)", g("annual_ipo_limit"),
                 g("annual_ipo_utilised"))
    amount_limit("L3_CME_LIMIT", "Board CME limit", "internal data (CME_Position)", g("cme_limit"), g("cme_utilised"))
    rbi = (run.get("config") or {}).get("rbi") or {}
    rbi_doc = yaml.safe_load((ROOT / rbi["rules"]).read_text()) if rbi.get("rules") and (ROOT / rbi["rules"]).exists() else {}
    cat = rbi.get("bank_category", "sfb")
    for r in rbi_doc.get("rules", []):
        cats = r.get("applies_to_category")
        if cat not in ([cats] if isinstance(cats, str) else cats or []):
            continue
        t = _d(r["threshold"])
        if r["operator"] == "ratio_lte" and r["inputs"][0] in ("cme_utilised_after", "direct_cme_after"):
            base = g("tier1_capital") if r["inputs"][1] == "tier1_capital" else g("eligible_capital_base")
            used = g("cme_utilised") if r["inputs"][0] == "cme_utilised_after" else g("direct_cme_utilised")
            amount_limit(r["id"], r["title"], r["clause_ref"].split(";")[0], None if base is None else base * t / 100, used)
            if r.get("verification") != "verified":
                cons[-1]["note"] = f"rule text {r['verification']}: confirm before relying on this ceiling"
        elif r["operator"] == "lesser_of_pct_lte" and fv and post:
            pr = g("paid_up_and_reserves")
            cap_inr = None if pr is None else min(post * fv, pr) * t / 100
            share_limit(r["id"], r["title"], r["clause_ref"].split(";")[0], None if cap_inr is None else
                        (cap_inr / fv).to_integral_value(rounding=ROUND_FLOOR))
    r5 = _rule_threshold(run, ((run.get("config") or {}).get("policy") or {}).get("file", ""), "R5_BANK_HOLDING")
    share_limit("R5_BANK_HOLDING", f"Bank holding below {r5}% of post-issue shares (board policy)", "board policy R5",
                None if r5 is None or post is None else post * r5 / 100, strict=True)
    known = [c for c in cons if c.get("max_lots") is not None]
    bind = min(known, key=lambda c: c["max_lots"]) if known else None
    out: dict[str, Any] = {
        "price_upper_band": str(price), "lot_size": str(lot), "lot_value": str(lot_value), "synthetic_limits": syn,
        "limits_source": prop.get("source"), "constraints": cons,
        "binding": bind and {"id": bind["id"], "label": bind["label"]},
        "ceiling_lots": bind and bind["max_lots"],
        "ceiling_amount_inr": bind and str(bind["max_lots"] * lot_value),
        "ceiling_shares": bind and str(bind["max_lots"] * lot),
        "incomplete": [c["id"] for c in cons if c.get("max_lots") is None],
        "note": "The ceiling is the most whole lots every limit allows; it is not a recommended size. The final size "
                "is entered by a reviewer or approver and audited." + (" Limits are SYNTHETIC." if syn else ""),
    }
    amt = amount if amount is not None else g("application_amount")
    if amt is not None and amt > 0:
        lots = (amt / lot_value).to_integral_value(rounding=ROUND_FLOOR)
        shares, used = lots * lot, lots * lot_value
        out["application"] = {
            "amount_entered_inr": str(amt), "source": "entered" if amount is not None else "internal data (Proposal)",
            "lots": int(lots), "shares": str(shares), "amount_applied_inr": str(used), "unused_inr": str(amt - used),
            "holding_post_pct": (str(((shares + (g("issuer_holding_shares") or 0)) / post * 100).quantize(Decimal("0.0001")))
                                 if post else None),
            "within": {c["id"]: (None if c.get("max_lots") is None else lots <= c["max_lots"]) for c in cons},
            "breaches": [c["id"] for c in cons if c.get("max_lots") is not None and lots > c["max_lots"]],
        }
    return out
