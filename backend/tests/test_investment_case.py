# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Workstream 5.2–5.5: business KPIs, cash flow and capital allocation, relative-valuation indicator, sizing."""
from __future__ import annotations

import json
import pathlib
import shutil
from decimal import Decimal as D

import pytest
import yaml
from hypothesis import given, settings
from hypothesis import strategies as st

from tathya.analysis.sizing import sizing
from tathya.analysis.valuation import valuation_indicator
from tathya.extract.deterministic import _stated_periods

ROOT = pathlib.Path(__file__).resolve().parents[2]
LATEST = ROOT / "var" / "runs" / "latest.json"
need_run = pytest.mark.skipif(not LATEST.exists(), reason="needs a pipeline run")


def _run():
    r = json.loads(LATEST.read_text())
    if "cfo@FY2026" not in r["facts"]:
        pytest.skip("latest run predates workstream 5")
    return r


def test_stated_period_order():
    assert _stated_periods("the three months ended June 30, 2026 and Fiscals 2026, 2025 and 2024") == \
        ["3M-2026-06-30", "FY2026", "FY2025", "FY2024"]
    assert _stated_periods("Fiscals 2025 and 2024") == ["FY2025", "FY2024"]
    assert _stated_periods("the period") == []


@need_run
def test_tonbo_business_and_cash_flow_golden():
    r = _run()
    f, m = r["facts"], {x["metric_id"]: x for x in r["metrics"]}
    # RHP p.29 customer table, p.255 exports and order book, p.95 summary cash-flow statement (₹ million)
    assert (f["cust_top10_pct@FY2026"]["value"], f["cust_top1_pct@FY2025"]["value"]) == ("77.83", "57.07")
    assert f["export_pct@FY2025"]["value"] == "65.52" and f["order_book"]["validation_status"] == "verified"
    assert D(f["order_book"]["value"]) == D("3142.40") * 10**6
    assert D(f["cfo@FY2024"]["value"]) == D("783.33") * 10**6
    assert D(m["capex@FY2024"]["result"]) == (D("26.85") + D("1845.86")) * 10**6
    assert D(m["fcf@FY2024"]["result"]) == (D("783.33") - D("26.85") - D("1845.86")) * 10**6
    assert D(m["cfo_cum"]["result"]) == (D("783.33") - D("1361.19") - D("632.16")) * 10**6


def _vi_run(pe_hi, peers, pat_growth=5):
    return {"facts": {**{f"peer_pe_row_{i:02d}": {"field_name": f"Peer P/E: P{i}", "value": str(p)}
                         for i, p in enumerate(peers, 1)}, "pat@FY2026": {"value": "1"}},
            "metrics": [{"metric_id": "pe_high", "result": str(pe_hi)},
                        {"metric_id": "pe_low", "result": str(D(str(pe_hi)) * D("0.95"))},
                        {"metric_id": "pat_growth@FY2026", "result": str(pat_growth)}]}


def test_valuation_indicator_bands_and_never_recommends():
    assert valuation_indicator(_vi_run(60, [100, 100, 100]))["indicator"] == "Discount to peers"
    assert valuation_indicator(_vi_run(100, [100, 90, 110]))["indicator"] == "In line with peers"
    v = valuation_indicator(_vi_run(140, [100, 100, 100]))
    assert v["indicator"] == "Premium to peers" and "not a recommendation" in v["line"]
    assert "LOW CONFIDENCE" in valuation_indicator(_vi_run(100, [100, 100]))["indicator"]
    assert valuation_indicator(_vi_run(100, [-5, "NA"]))["indicator"] == "NOT COMPUTABLE"
    for word in ("buy", "subscribe", "avoid", "invest in"):
        assert word not in v["line"].lower()


@given(pe=st.decimals(min_value=1, max_value=500, places=2))
@settings(max_examples=60, deadline=None)
def test_indicator_band_matches_thresholds(pe):
    v = valuation_indicator(_vi_run(pe, [50, 80, 120]))
    p = D(v["premium_pct_upper"])
    exp = "Discount to peers" if p < -15 else "Premium to peers" if p >= 15 else "In line with peers"
    assert v["indicator"] == exp


@need_run
def test_tonbo_valuation_indicator():
    v = valuation_indicator(_run())
    assert v["indicator"] == "In line with peers" and v["peer_median"] == "83.92" and v["premium_pct_upper"] == "-6.07"


@need_run
def test_sizing_ceiling_is_the_tightest_limit_and_matches_band_golden():
    s = sizing(_run())
    assert s["binding"]["id"] == "R6_GROUP_CONC" and s["ceiling_lots"] == 14965  # ₹22 cr headroom / ₹14,700 a lot
    assert s["application"]["lots"] == 13605 and s["application"]["amount_applied_inr"] == "199993500"
    assert not s["application"]["breaches"] and s["synthetic_limits"]
    big = sizing(_run(), D("300000000"))
    assert set(big["application"]["breaches"]) == {"L1_ISSUER_LIMIT", "R6_GROUP_CONC"}


@need_run
@given(amt=st.integers(min_value=14700, max_value=10**10))
@settings(max_examples=60, deadline=None)
def test_sizing_application_never_exceeds_the_amount(amt):
    a = sizing(_RUN, D(amt))["application"]
    assert D(a["amount_applied_inr"]) <= amt and D(a["unused_inr"]) < D(a["amount_applied_inr"]) / max(a["lots"], 1) + 1
    assert (a["lots"] <= 14965) == (not {"R6_GROUP_CONC"} & set(a["breaches"]))


_RUN = json.loads(LATEST.read_text()) if LATEST.exists() else {}


@need_run
def test_sizing_api_restricted_audited_and_final_size_human_only(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from tathya.api import app as A
    _run()
    (tmp_path / "runs").mkdir()
    shutil.copy(LATEST, tmp_path / "runs" / "latest.json")
    shutil.copy(LATEST, tmp_path / "runs" / (json.loads(LATEST.read_text())["run_id"] + ".json"))
    monkeypatch.setattr(A, "VAR", tmp_path)
    A.LIMITER.reset()
    c = TestClient(A.app)

    def tok(u):
        return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": "tathya-demo"}
                                                    ).json()["token"]}
    asha, ravi, meera, audit = tok("asha"), tok("ravi"), tok("meera"), tok("audit")
    assert c.get("/api/sizing", headers=asha).status_code == 403
    r = c.get("/api/sizing?amount=1,00,00,000", headers=audit)
    assert r.status_code == 200 and r.json()["application"]["lots"] == 680
    body = {"amount_inr": "10000000", "reason": "IC minute 7"}
    assert c.post("/api/sizing/final", json=body, headers=audit).status_code == 403  # auditor reads only
    assert c.post("/api/sizing/final", json={"amount_inr": "300000000", "reason": "IC minute 7"},
                  headers=meera).status_code == 422  # breaches the single-issuer and industry limits
    r = c.post("/api/sizing/final", json={"amount_inr": "10000000", "reason": "IC minute 7"}, headers=meera)  # ₹1 cr
    assert r.status_code == 200 and r.json()["after"]["lots"] == 680
    assert c.get("/api/sizing", headers=ravi).json()["final"]["after"]["amount_inr"] == "10000000"
    acts = [json.loads(x)["action"] for x in (tmp_path / "audit" / "audit.jsonl").read_text().splitlines()]
    assert {"sizing_viewed", "review:final_size"} <= set(acts)


def test_valuation_config_is_an_indicator():
    cfg = yaml.safe_load((ROOT / "config" / "valuation_indicator.yaml").read_text())
    assert "not a recommendation" in cfg["disclaimer"] and cfg["version"]
