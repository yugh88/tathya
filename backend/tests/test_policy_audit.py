# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
import pathlib
from decimal import Decimal as D

from tathya.audit.chain import AuditChain
from tathya.models import ComplianceStatus as S
from tathya.policy.engine import PolicyEngine, PolicyInput

POL = pathlib.Path(__file__).resolve().parents[2] / "policies" / "ipo_equity_v0_placeholder.yaml"


def good_inputs(**over):
    base = dict(
        issuer_rating=PolicyInput("CRISIL BBB−"), issuer_rating_outlook=PolicyInput("Stable"),
        mcap_post_issue_upper=PolicyInput(D("40097470000")), mcap_post_issue_lower=PolicyInput(D("38094800000")),
        pat_fy_minus_1=PolicyInput(D("508.80")), pat_fy_minus_2=PolicyInput(D("727.57")),
        pat_fy_minus_3=PolicyInput(D("685.43")), free_float_post_pct=PolicyInput(D("21.25")),
        bank_holding_post_pct=PolicyInput(D("0.40")), industry_group_exposure_after=PolicyInput(D("300000000")),
        acquisition_price=PolicyInput(D("700")),
        issuer_exposure_after=PolicyInput(D(1)), issuer_limit=PolicyInput(D(10)),
        annual_ipo_utilised_after=PolicyInput(D(1)), annual_ipo_limit=PolicyInput(D(10)),
        cme_utilised_after=PolicyInput(D(1)), cme_limit=PolicyInput(D(10)),
    )
    base.update(over)
    return base


def by_id(res):
    return {t.rule_id: t for t in res.tests}


def test_placeholder_policy_always_blocks():
    res = PolicyEngine(POL).evaluate(good_inputs())
    assert res.blocked and res.conclusion == "BLOCKED"
    assert "placeholder" in res.block_reasons[0]
    t = by_id(res)
    assert all(x.policy_clause.startswith("PENDING") for x in res.tests)
    assert t["R2_MCAP"].status == S.PASS and t["R5_BANK_HOLDING"].status == S.PASS


def test_seven_mandatory_checks_present():
    ids = {r["id"] for r in PolicyEngine(POL).rules}
    assert {"R1_RATING", "R2_MCAP", "R3_PROFIT_3Y", "R4_FREE_FLOAT", "R5_BANK_HOLDING", "R6_GROUP_CONC",
            "R7_STOP_LOSS"} <= ids


def test_missing_rating_is_manual_review_never_pass():
    inp = good_inputs()
    inp.pop("issuer_rating")
    t = by_id(PolicyEngine(POL).evaluate(inp))["R1_RATING"]
    assert t.status == S.MANUAL_REVIEW and "unrated" in t.reason


def test_rating_variants():
    e = PolicyEngine(POL)
    assert by_id(e.evaluate(good_inputs(issuer_rating=PolicyInput("ICRA BB+"))))["R1_RATING"].status == S.FAIL
    neg = good_inputs(issuer_rating_outlook=PolicyInput("Negative"))
    assert by_id(e.evaluate(neg))["R1_RATING"].status == S.CONDITIONAL
    assert by_id(e.evaluate(good_inputs(issuer_rating=PolicyInput("A+"))))["R1_RATING"].status == S.PASS


def test_thresholds_and_boundaries():
    e = PolicyEngine(POL)
    both = lambda u, lo: good_inputs(mcap_post_issue_upper=PolicyInput(D(u)), mcap_post_issue_lower=PolicyInput(D(lo)))  # noqa: E731
    assert by_id(e.evaluate(both("20000000000", "20000000000")))["R2_MCAP"].status == S.PASS
    assert by_id(e.evaluate(both("19999999999", "19000000000")))["R2_MCAP"].status == S.FAIL
    # tested at the upper band (AU evaluates there); a different outcome at the lower band is band-sensitive
    t = by_id(e.evaluate(both("20500000000", "19500000000")))["R2_MCAP"]
    assert t.status == S.CONDITIONAL and "band-sensitive" in t.reason and "@ lower band" in t.actual
    assert by_id(e.evaluate(good_inputs(bank_holding_post_pct=PolicyInput(D("1")))))["R5_BANK_HOLDING"].status == S.FAIL
    g = by_id(e.evaluate(good_inputs(industry_group_exposure_after=PolicyInput(D("500000001")))))["R6_GROUP_CONC"]
    assert g.status == S.FAIL and g.headroom < 0


def test_profit_rule_stub_loss_conditional_and_fail():
    e = PolicyEngine(POL)
    t = by_id(e.evaluate(good_inputs(pat_stub=PolicyInput(D("-177.37")))))["R3_PROFIT_3Y"]
    assert t.status == S.CONDITIONAL
    t = by_id(e.evaluate(good_inputs(pat_fy_minus_3=PolicyInput(D("-1")))))["R3_PROFIT_3Y"]
    assert t.status == S.FAIL


def test_stop_loss_trigger_is_monitoring_only():
    t = by_id(PolicyEngine(POL).evaluate(good_inputs()))["R7_STOP_LOSS"]
    assert t.status == S.CONDITIONAL and "665.00" in t.reason and "not a decision" in t.reason


def test_uncertain_input_downgrades_pass():
    t = by_id(PolicyEngine(POL).evaluate(good_inputs(free_float_post_pct=PolicyInput(D(25), uncertain=True))))
    assert t["R4_FREE_FLOAT"].status == S.MANUAL_REVIEW


def test_limits_utilisation_headroom():
    t = by_id(PolicyEngine(POL).evaluate(good_inputs(cme_utilised_after=PolicyInput(D(95)),
                                                     cme_limit=PolicyInput(D(100)))))["L3_CME_LIMIT"]
    assert t.status == S.CONDITIONAL and t.utilisation == D("0.95") and t.headroom == D(5)


def test_approved_policy_unblocks(tmp_path):
    p = tmp_path / "v1.yaml"
    p.write_text(POL.read_text().replace("status: placeholder", "status: approved"))
    res = PolicyEngine(p).evaluate(good_inputs())
    assert not res.blocked and res.conclusion == "REVIEW_REQUIRED"  # stop-loss is CONDITIONAL by design
    low = PolicyEngine(p, clause_confidence={"R2_MCAP": 0.5}).evaluate(good_inputs())
    assert low.blocked and "OCR confidence" in low.block_reasons[0]


def test_audit_chain_detects_tampering(tmp_path):
    ch = AuditChain(tmp_path / "audit.jsonl")
    ch.append(actor="system:ingest", action="ingest", subject="rhp", after={"sha256": "85e1"})
    ch.append(actor="analyst1", action="correct", subject="pat_fy2026", before="508.8", after="508.80",
              reason="scale", version=2)
    ch.append(actor="approver1", action="approve", subject="ic_note", version=2)
    ok, _, _ = AuditChain.verify(AuditChain(tmp_path / "audit.jsonl").events)
    assert ok
    evs = AuditChain(tmp_path / "audit.jsonl").events
    evs[1].after = "999"
    ok, at, msg = AuditChain.verify(evs)
    assert not ok and at == 2 and "altered" in msg
    evs = AuditChain(tmp_path / "audit.jsonl").events
    del evs[0]
    assert not AuditChain.verify(evs)[0]
