# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Relative valuation at the upper band (brief 5.4): the issue P/E against the RHP's listed peers, banded by
config/valuation_indicator.yaml. An INDICATOR with stated thresholds, never a recommendation."""
from __future__ import annotations

import pathlib
from decimal import Decimal
from typing import Any

import yaml

CFG = pathlib.Path(__file__).resolve().parents[3] / "config" / "valuation_indicator.yaml"


def _d(x: Any) -> Decimal | None:
    try:
        return None if x is None or x == "" else Decimal(str(x))
    except ArithmeticError:
        return None


def _median(xs: list[Decimal]) -> Decimal:
    s = sorted(xs)
    n = len(s)
    return s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2


def valuation_indicator(run: dict[str, Any], cfg_path: pathlib.Path = CFG) -> dict[str, Any] | None:
    cfg = yaml.safe_load(cfg_path.read_text())
    facts = run.get("facts") or {}
    mets = {m["metric_id"]: m for m in run.get("metrics") or []}
    pe_hi, pe_lo = (_d((mets.get(k) or {}).get("result")) for k in ("pe_high", "pe_low"))
    peers = [(k, facts[k]["field_name"].split(": ", 1)[-1], _d(facts[k]["value"])) for k in sorted(facts)
             if k.startswith("peer_pe_row_") and _d(facts[k].get("value")) is not None]
    peers = [p for p in peers if p[2] > 0]  # loss-making peers print "NA"/negative P/E: not meaningful
    if pe_hi is None or not peers:
        return {"indicator": "NOT COMPUTABLE", "reason": "issue P/E at the upper band or listed-peer P/Es not available",
                "version": cfg["version"], "disclaimer": cfg["disclaimer"]}
    vals = [p[2] for p in peers]
    avg, med = sum(vals) / len(vals), _median(vals)
    base = med if cfg["basis"] == "pe_vs_peer_median" else avg

    def prem(pe: Decimal | None) -> Decimal | None:
        return None if pe is None else ((pe / base - 1) * 100).quantize(Decimal("0.01"))

    def band(p: Decimal) -> str:
        for b in cfg["bands"]:
            if ("min" not in b or p >= Decimal(str(b["min"]))) and ("max" not in b or p < Decimal(str(b["max"]))):
                return b["label"]
        return "unbanded"
    p_hi, p_lo = prem(pe_hi), prem(pe_lo)
    below = sum(1 for v in vals if v < pe_hi)
    caveats = []
    fys = sorted({k.split("@")[1] for k in facts if k.startswith("pat@FY")})
    g = _d((mets.get(f"pat_growth@{fys[-1]}") or {}).get("result")) if fys else None
    if g is not None and g < 0:
        caveats.append(cfg["caveats"]["negative_latest_growth"])
    stubs = sorted(k for k in facts if k.startswith("pat@") and "M-" in k)
    if stubs and (_d(facts[stubs[-1]]["value"]) or 0) < 0:
        caveats.append(cfg["caveats"]["stub_loss"])
    if max(vals) > 2 * min(vals):
        caveats.append(cfg["caveats"]["peer_dispersion"])
    low_conf = len(peers) < cfg["min_peers"]
    return {
        "indicator": band(p_hi) + (f" (LOW CONFIDENCE: fewer than {cfg['min_peers']} peers)" if low_conf else ""),
        "basis": cfg["basis"], "version": cfg["version"],
        "issue_pe_upper": str(pe_hi), "issue_pe_lower": None if pe_lo is None else str(pe_lo),
        "peer_median": str(med.quantize(Decimal("0.01"))), "peer_average": str(avg.quantize(Decimal("0.01"))),
        "peer_low": str(min(vals)), "peer_high": str(max(vals)),
        "peers": [{"fact": k, "name": n, "pe": str(v)} for k, n, v in peers],
        "premium_pct_upper": str(p_hi), "premium_pct_lower": None if p_lo is None else str(p_lo),
        "band_at_lower": band(p_lo) if p_lo is not None else None,
        "rank": f"above {below} of {len(vals)} peers",
        "thresholds": cfg["bands"], "caveats": caveats, "disclaimer": cfg["disclaimer"],
        "line": (f"Relative valuation indicator ({cfg['version']}): {band(p_hi)} – P/E {pe_hi.quantize(Decimal('0.01'))}x at "
                 f"the upper band is {p_hi:+}% vs the peer {'median' if cfg['basis'].endswith('median') else 'average'} of "
                 f"{base.quantize(Decimal('0.01'))}x ({len(vals)} listed peers named in the RHP, "
                 f"range {min(vals)}x–{max(vals)}x; "
                 f"above {below} of {len(vals)})"
                 + (f"; {p_lo:+}% at the lower band" if p_lo is not None else "") + ". " + cfg["disclaimer"]),
    }
