# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
from tathya.validate.consistency import FAIL, NA, PASS, apply_checks, run_checks


def F(v, st="verified"):
    return {"value": v, "validation_status": st}


def by_id(checks):
    return {c.id: c for c in checks}


def test_consistent_offer_passes_and_missing_inputs_are_na():
    facts = {"pre_offer_shares": F("1000"), "fresh_issue_shares": F("200"), "post_offer_shares": F("1200"),
             "ofs_shares": F("300"), "promoter_group_pre_shares": F("700"), "face_value": F("10"),
             "qib_portion_pct": F("50"), "nii_portion_pct": F("15"), "rii_portion_pct": F("35"),
             "bid_open_date": F("December 15, 2026"), "bid_close_date": F("December 17, 2026"),
             "anchor_bid_date": F("December 12, 2026"),
             "revenue_ops@FY2026": F("100"), "other_income@FY2026": F("5"), "total_income@FY2026": F("105"),
             "pat@FY2026": F("2500"), "eps_basic@FY2026": F("2.5"), "eps_diluted@FY2026": F("2.4")}  # 1000 shares
    c = by_id(run_checks(facts))
    assert all(c[k].status == PASS for k in ("C1", "C2", "C3", "C5", "C6", "C7", "C8@FY2026", "C9@FY2026",
                                             "C10@FY2026"))
    assert c["C4"].status == NA  # price band not in the RHP
    assert apply_checks(facts, list(c.values())) == {}


def test_failed_identity_sends_every_involved_field_to_review_without_picking_a_winner():
    facts = {"pre_offer_shares": F("1000"), "fresh_issue_shares": F("200"), "post_offer_shares": F("1300"),
             "price_band_low": F("100"), "price_band_high": F("150")}
    checks = run_checks(facts)
    c = by_id(checks)
    assert c["C1"].status == FAIL and "≠" in c["C1"].detail
    assert c["C4"].status == FAIL
    failed = apply_checks(facts, checks)
    assert set(failed) == {"pre_offer_shares", "fresh_issue_shares", "post_offer_shares", "price_band_low",
                           "price_band_high"}


def test_not_found_values_are_ignored():
    facts = {"pre_offer_shares": F("1000"), "fresh_issue_shares": F(None, "not_found"),
             "post_offer_shares": F("1300")}
    assert by_id(run_checks(facts))["C1"].status == NA
