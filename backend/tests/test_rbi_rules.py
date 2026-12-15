# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Workstream 6: board policy + RBI rules in one compliance table (AU Treasury session 14-Dec-2026, 07:36–08:27).

Every RBI rule cites its direction, paragraph, reference and date with the URL it was read at; a rule whose text was
not fully verified (discrepancy / unverified) or that post-dates the appraisal can never PASS; the bank category picks
the rule set; anything uncertain blocks the conclusion."""
from __future__ import annotations

import pathlib
from decimal import Decimal as D

import pytest
import yaml
from hypothesis import given, settings
from hypothesis import strategies as st

from tathya.models import ComplianceStatus as S
from tathya.policy.engine import PolicyEngine, PolicyInput

ROOT = pathlib.Path(__file__).resolve().parents[2]
RBI = ROOT / "config" / "rbi_rules_v1.yaml"


def base_inputs(**kw):
    x = dict(cme_utilised_after=PolicyInput(D("10400000000")), tier1_capital=PolicyInput(D("150000000000")),
             eligible_capital_base=PolicyInput(D("150000000000")), direct_cme_after=PolicyInput(D("9200000000")),
             cme_limit=PolicyInput(D("15000000000")), bank_holding_paidup_after=PolicyInput(D("571410")),
             company_paidup_capital=PolicyInput(D("114564200")), bank_paidup_and_reserves=PolicyInput(D("170000000000")))
    x.update(kw)
    return x


def by_id(res):
    return {t.rule_id: t for t in res.tests}


def test_every_rbi_rule_is_cited_and_its_verification_recorded():
    doc = yaml.safe_load(RBI.read_text())
    for r in doc["rules"]:
        assert r["source_url"].startswith("https://www.rbi.org.in/"), r["id"]
        assert "RBI/2025-26/" in r["clause_ref"] and "para" in r["clause_ref"], r["id"]
        assert r["quote"] and r["verification"] in ("verified", "discrepancy", "unverified"), r["id"]
        assert r["effective_from"] and r["on_missing"] == "MANUAL_REVIEW", r["id"]
        if r["verification"] == "discrepancy":
            assert r.get("discrepancy_note"), r["id"]


def test_bank_category_selects_the_rule_set():
    e = PolicyEngine(RBI)
    sfb = set(by_id(e.evaluate(base_inputs(), category="sfb", as_of="2026-10-14")))
    cb = set(by_id(e.evaluate(base_inputs(), category="commercial", as_of="2026-10-14")))
    assert sfb == {"RBI_SFB_CME_AGG", "RBI_SFB_CME_DIRECT", "RBI_SFB_INTERNAL_CEILING", "RBI_BR_19_2"}
    assert cb == {"RBI_CB_CME_AGG", "RBI_CB_CME_DIRECT", "RBI_BR_19_2"}


def test_verified_rule_passes_and_fails_on_the_boundary():
    e = PolicyEngine(RBI)
    t = by_id(e.evaluate(base_inputs(cme_utilised_after=PolicyInput(D("60000000000"))), category="sfb",
                         as_of="2026-10-14"))["RBI_SFB_CME_AGG"]
    assert t.status == S.CONDITIONAL and t.regime == "rbi" and t.verification == "verified"  # exactly 40%: >90% used
    t = by_id(e.evaluate(base_inputs(cme_utilised_after=PolicyInput(D("60000000001"))), category="sfb",
                         as_of="2026-10-14"))["RBI_SFB_CME_AGG"]
    assert t.status == S.FAIL and t.headroom < 0
    t = by_id(e.evaluate(base_inputs(), category="sfb", as_of="2026-10-14"))["RBI_SFB_CME_AGG"]
    assert t.status == S.PASS and "6.93% of" in t.actual and t.source_url.startswith("https://www.rbi.org.in/")


@given(used=st.integers(min_value=0, max_value=10**12))
@settings(max_examples=100, deadline=None)
def test_a_rule_whose_text_is_not_verified_never_passes(used):
    e = PolicyEngine(RBI)
    res = e.evaluate(base_inputs(direct_cme_after=PolicyInput(D(used))), category="sfb", as_of="2026-10-14")
    t = by_id(res)["RBI_SFB_CME_DIRECT"]
    assert t.status != S.PASS and t.verification == "discrepancy"
    assert res.blocked or t.status == S.FAIL  # uncertain → blocked; over the ceiling under either reading → breach


def test_rule_not_yet_in_force_at_the_appraisal_date_goes_to_review():
    t = by_id(PolicyEngine(RBI).evaluate(base_inputs(), category="sfb", as_of="2026-03-01"))["RBI_SFB_CME_AGG"]
    assert t.status == S.MANUAL_REVIEW and "before this rule's effective date" in t.reason


def test_br_act_19_2_uses_the_lesser_base():
    e = PolicyEngine(RBI)
    t = by_id(e.evaluate(base_inputs(), category="sfb", as_of="2026-10-14"))["RBI_BR_19_2"]
    assert t.status == S.PASS and "company paidup capital" in t.reason  # 30% of ₹11.46 cr < 30% of the bank's
    over = base_inputs(bank_holding_paidup_after=PolicyInput(D("34369261")))  # just above 30% of 114,564,200
    assert by_id(e.evaluate(over, category="sfb", as_of="2026-10-14"))["RBI_BR_19_2"].status == S.FAIL


def test_missing_bank_capital_is_manual_review_and_blocks():
    x = base_inputs()
    del x["tier1_capital"]
    res = PolicyEngine(RBI).evaluate(x, category="sfb", as_of="2026-10-14")
    assert by_id(res)["RBI_SFB_CME_AGG"].status == S.MANUAL_REVIEW and res.blocked


@pytest.mark.skipif(not (ROOT / "var" / "runs" / "latest.json").exists(), reason="needs a pipeline run")
def test_pipeline_puts_both_regimes_in_one_table(tmp_path):
    from tathya.pipeline import run
    r = run(var=tmp_path, log=lambda *a: None, save_latest=False)
    regimes = {t.regime for t in r.policy.tests}
    assert regimes == {"board_policy", "rbi"} and r.policy.blocked and "rbi-v1" in r.policy.policy_version
