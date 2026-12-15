# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Workstream 5.1: anchor quality (category mix, top-15 AMC and global-allocator participation, lock-in expiry)."""
from __future__ import annotations

import json
import pathlib
from decimal import Decimal as D

import pytest
import yaml

from tathya.analysis.anchors import anchor_quality

ROOT = pathlib.Path(__file__).resolve().parents[2]
LATEST = ROOT / "var" / "runs" / "latest.json"


def fact(fid, value, name=None, page=1, snippet="x"):
    return {"field_id": fid, "field_name": name or fid, "value": value,
            "source": {"file": "rhp.pdf", "page": page, "snippet": snippet}}


def synthetic_run():
    rows = [("SBI INFRASTRUCTURE FUND", 400), ("HDFC LIFE INSURANCE COMPANY LIMITED", 100),
            ("HDFC MUTUAL FUND - HDFC DEFENCE FUND", 200), ("BLACKROCK GLOBAL FUNDS - INDIA FUND", 150),
            ("PUBLIC SECTOR PENSION INVESTMENT BOARD", 50), ("KOTAK MAHINDRA LIFE INSURANCE COMPANY LTD.", 100)]
    f = {f"anchor_row_{i:02d}": fact(f"anchor_row_{i:02d}", str(sh), f"Anchor #{i}: {n}") for i, (n, sh) in enumerate(rows, 1)}
    f.update({"anchor_shares": fact("anchor_shares", "1000"), "post_offer_shares": fact("post_offer_shares", "20000"),
              "anchor_lockin_a_pct": fact("anchor_lockin_a_pct", "50", page=126),
              "anchor_lockin_a_days": fact("anchor_lockin_a_days", "90", page=126),
              "anchor_lockin_b_pct": fact("anchor_lockin_b_pct", "50", page=126),
              "anchor_lockin_b_days": fact("anchor_lockin_b_days", "30", page=126),
              "allotment_date_indicative": fact("allotment_date_indicative", "Wednesday, October 21, 2026", page=478)})
    return {"facts": f}


def test_reference_lists_are_sourced():
    for p in (ROOT / "config" / "reference").glob("*.yaml"):
        d = yaml.safe_load(p.read_text())
        assert d.get("retrieved_at"), p.name
        urls = [s["url"] for s in d.get("sources", [])] + [x["url"] for x in (d.get("lists") or {}).values()]
        assert urls and all(u.startswith("https://") for u in urls), p.name


def test_categories_amcs_allocators_and_group_insurers_kept_apart():
    q = anchor_quality(synthetic_run())
    cats = {c["category"]: D(c["pct"]) for c in q["categories"]}
    assert cats == {"mutual_fund": 60, "insurer": 20, "fpi_other": 15, "pension": 5}
    amcs = {a["name"]: D(a["pct"]) for a in q["top_amc"]["amcs"]}
    assert amcs == {"SBI Mutual Fund": 40, "HDFC Mutual Fund": 20}  # HDFC Life / Kotak Life never counted as AMCs
    assert [g["name"] for g in q["global_allocators"]["matches"]] == ["BlackRock"]
    assert 2 <= len(q["lines"]) <= 3 and all(x["citations"] for x in q["lines"])


def test_lockin_expiry_from_allotment_date():
    lk = anchor_quality(synthetic_run())["lockin"]
    assert lk["allotment_date"] == "2026-10-21" and "indicative" in lk["allotment_basis"]
    assert [(t["days"], t["release_date"], t["shares"], t["pct_post_issue"]) for t in lk["tranches"]] == \
        [(30, "2026-11-20", "500", "2.50"), (90, "2027-01-19", "500", "2.50")]
    assert {c["page"] for c in lk["citations"]} >= {126, 478}


def test_actual_allotment_date_wins_over_indicative():
    r = synthetic_run()
    r["facts"]["allotment_date"] = fact("allotment_date", "October 22, 2026", page=1)
    lk = anchor_quality(r)["lockin"]
    assert lk["allotment_date"] == "2026-10-22" and lk["allotment_basis"] == "actual allotment date"


def test_no_allotment_date_gives_no_release_date():
    r = synthetic_run()
    del r["facts"]["allotment_date_indicative"]
    lk = anchor_quality(r)["lockin"]
    assert all(t["release_date"] is None for t in lk["tranches"]) and lk["allotment_basis"] == "allotment date not found"


@pytest.mark.skipif(not LATEST.exists(), reason="needs a pipeline run")
def test_tonbo_golden():
    run = json.loads(LATEST.read_text())
    if "anchor_lockin_a_days" not in run["facts"]:
        pytest.skip("latest run predates the lock-in fields")
    q = anchor_quality(run)
    assert {c["category"]: c["pct"] for c in q["categories"]}["mutual_fund"] == run["facts"]["anchor_mf_pct_stated"]["value"]
    assert q["top_amc"]["pct"] == "53.41" and len(q["top_amc"]["amcs"]) == 10
    assert [t["release_date"] for t in q["lockin"]["tranches"]] == ["2026-11-20", "2027-01-19"]
