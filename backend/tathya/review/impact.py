# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""What a value change makes stale: calculations, policy checks, IC-note sections and IPO Working tabs.

The server answers this once, for every screen: a correction or a conflict resolution returns the impact, and
`/api/summary` reports it for the version on screen, so the UI marks exactly these items STALE.
"""
from __future__ import annotations

from tathya.review.state import stale_items

# IPO Working tabs (outputs/build.py) fed by each fact group / metric family
FACT_TABS = {"financials": "Financials", "valuation": "Valuation", "issue": "Valuation", "capital": "Shareholding",
             "anchor": "Anchor", "anchor_table": "Anchor", "issuer": "Cover", "objects": "Cover", "risk": "Cover"}
METRIC_TABS = (
    (("anchor_",), "Anchor"),
    (("pe_", "pb_", "ps_", "ev_", "mcap_", "issue_size_", "lot_value_", "peer_pe_", "fresh_proceeds_"), "Valuation"),
    (("promoter_", "public_post_", "free_float_", "offer_shares_", "net_offer_", "ofs_", "qib_", "bank_shares",
      "bank_holding_"), "Shareholding"),
    (("issuer_exposure_", "annual_ipo_", "cme_utilised_", "industry_group_"), "Limits_Policy"),
)


def metric_tab(metric_id: str) -> str:
    base = metric_id.split("@")[0]
    for prefixes, tab in METRIC_TABS:
        if base.startswith(prefixes):
            return tab
    return "Financials"


def impact(run: dict, changed: set[str], sections: list[dict] | None = None) -> dict:
    """Items made stale by changing `changed` (field IDs). `sections` is the IC-note section model of the run
    (outputs.build._sections); without it, note sections are not reported."""
    metrics, rules = stale_items(run, changed)
    ms = set(metrics)
    tabs: set[str] = set()
    for fid in changed:
        f = run["facts"].get(fid) or {}
        tabs.add("Extracted_Data")
        tabs.add(FACT_TABS.get(f.get("group", ""), "Extracted_Data"))
    for m in metrics:
        tabs.update({"Metrics", metric_tab(m)})
    if rules:
        tabs.update({"Limits_Policy", "Checks"})
    note: list[str] = []
    for s in sections or []:
        hit = any(x.get("fid") in changed for x in s.get("facts", [])) or any(x.get("mid") in ms for x in s.get("calcs", []))
        if not hit and rules and s.get("policy") is not None:
            hit = True
        if hit:
            note.append(s["name"])
    return {"fields": sorted(changed), "metrics": metrics, "rules": rules, "note_sections": note,
            "working_tabs": sorted(tabs)}
