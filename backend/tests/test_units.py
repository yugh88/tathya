# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Unit declarations from real public RHP pages (dev corpus), SME and mainboard; code does all scaling."""
from decimal import Decimal

import pytest

from tathya.units import declarations, governing, line_of, parse_unit

# text as printed on the pages (page numbers are the PDF's)
SHYAMDHANI_SME_PL_P74 = """SHYAM DHANI INDUSTRIES LIMITED
ANNEXURE 2: RESTATED FINANCIAL STATEMENT OF PROFIT AND LOSS
(Amount in Lakhs)
Particulars
Revenue from Operations
6,377.96
12,468.04"""
MATANGI_PL_P74 = """RESTATED CONSOLIDATED STATEMENT OF PROFIT & LOSS (INCLUDING OTHER
COMPREHENSIVE INCOME)
Rupees in lakhs
Particulars
Revenue from Operations
4,773.88"""
ICEL_SME_CRORE_TABLE_P187 = """increase gradually as the post-pandemic recovery continues.
Trends in passenger volumes (in Crores INR)
During the fiscal year 2023-24, Indian Railways reported a total passenger revenue of INR 75,807 crores"""
TMC_PL_P97 = """RESTATED CONSOLIDATED STATEMENT OF PROFIT AND LOSS
(All figures in ₹ million unless otherwise stated)
Particulars
Revenue from operations
1,505.18"""


@pytest.mark.parametrize("text,word", [
    ("(₹ in lakhs)", "lakh"), ("(Amount in Lakhs)", "lakh"), ("Rupees in lakhs", "lakh"),
    ("(All amounts in Indian Rupees Lakhs, unless otherwise stated)", "lakh"), ("(Rs. in Lacs)", "lakh"),
    ("(₹ in million, except per share data)", "million"), ("(in ₹ millions)", "million"),
    ("(All figures in ₹ million unless otherwise stated)", "million"), ("(% in million, unless otherwise stated)", "million"),
    ("(in Crores INR)", "crore"), ("(₹ in crore)", "crore"), ("INR 75,807 crores", None), ("₹ 500 crore", None),
    ("growth in revenue", None)])
def test_parse_unit(text, word):
    assert parse_unit(text) == word


@pytest.mark.parametrize("page,row,word,factor", [
    (SHYAMDHANI_SME_PL_P74, "6,377.96", "lakh", Decimal(10) ** 5),
    (MATANGI_PL_P74, "4,773.88", "lakh", Decimal(10) ** 5),
    (TMC_PL_P97, "1,505.18", "million", Decimal(10) ** 6)])
def test_row_is_governed_by_its_table_declaration(page, row, word, factor):
    lines = [ln for ln in page.splitlines() if ln.strip()]
    d = governing(lines, line_of(lines, row))
    assert d.word == word and d.factor == factor
    assert Decimal("12468.04") * d.factor == Decimal("12468.04") * factor  # code scales, never the model


def test_crore_table_declaration_but_not_the_amounts_in_its_text():
    lines = [ln for ln in ICEL_SME_CRORE_TABLE_P187.splitlines() if ln.strip()]
    ds = declarations(lines)
    assert [d.word for d in ds] == ["crore"] and ds[0].line == 1  # "INR 75,807 crores" is an amount


def test_nearest_declaration_above_wins_and_continuation_uses_previous_page():
    lines = ["(₹ in million)", "Table A", "Revenue 10", "(₹ in lakhs)", "Table B", "Revenue 20"]
    assert governing(lines, 2).word == "million" and governing(lines, 5).word == "lakh"
    assert governing(["Revenue 30"], 0, prev_page_lines=["(Amount in Lakhs)", "x"]).word == "lakh"
    assert governing(["Revenue 30"], 0) is None  # no declaration anywhere: the caller must not assume one


# ---- consistency gate: checks added this round (C11-C18), calibrated to pass on every dev gold value ----

def _status(facts, cid):
    from tathya.validate.consistency import run_checks
    return {c.id: c.status for c in run_checks(facts)}.get(cid)


def test_offer_identities():
    f = {"fresh_issue_shares": "100", "ofs_shares": "50", "total_offer_shares": "150"}
    facts = {k: {"value": v, "validation_status": "verified"} for k, v in f.items()}
    assert _status(facts, "C11") == "pass"
    facts["total_offer_shares"]["value"] = "1500"
    assert _status(facts, "C11") == "fail"
    facts = {k: {"value": v, "validation_status": "verified"} for k, v in
             {"price_band_high": "100", "total_offer_shares": "1000000", "total_offer_amount": "100000000"}.items()}
    assert _status(facts, "C13") == "pass"
    facts["total_offer_amount"]["value"] = "10000000"  # a lakh/million slip: 10x off
    assert _status(facts, "C13") == "fail"


def test_income_identity_allows_printed_rounding_only():  # ICEL FY2024 (₹ lakh): 9,924.92 + 49.94 printed as 9,974.85
    facts = {"revenue_ops@FY2024": {"value": "992492000", "raw_text": "9,924.92", "validation_status": "verified"},
             "other_income@FY2024": {"value": "4994000", "raw_text": "49.94", "validation_status": "verified"},
             "total_income@FY2024": {"value": "997485000", "raw_text": "9,974.85", "validation_status": "verified"}}
    assert _status(facts, "C8@FY2024") == "pass"
    facts["total_income@FY2024"].update(value="997385000", raw_text="9,973.85")  # off by 1.00 lakh, not rounding
    assert _status(facts, "C8@FY2024") == "fail"


def test_balance_sheet_with_negative_equity():  # Travelstack FY2024: borrowings above total assets are real
    v = {"total_assets@FY2024": "1990890000", "total_equity@FY2024": "-5728080000", "lt_borrowings@FY2024": "6992260000",
         "st_borrowings@FY2024": "162710000", "cash@FY2024": "26750000", "total_equity_liabilities@FY2024": "1990890000"}
    facts = {k: {"value": x, "validation_status": "verified"} for k, x in v.items()}
    assert _status(facts, "C15@FY2024") == "pass" and _status(facts, "C14@FY2024") == "pass"
    facts["cash@FY2024"]["value"] = "26750000000"  # cash x1000: impossible
    assert _status(facts, "C15@FY2024") == "fail"


def test_periods_in_order_and_per_share():
    base = {"revenue_ops@FY2026": "1", "revenue_ops@FY2025": "1", "revenue_ops@FY2024": "1",
            "revenue_ops@3M-2026-06-30": "1", "pat@FY2026": "100000000", "eps_basic@FY2026": "10",
            "pre_offer_shares": "10500000"}
    facts = {k: {"value": x, "validation_status": "verified"} for k, x in base.items()}
    assert _status(facts, "C16") == "pass" and _status(facts, "C17@FY2026") == "pass"
    facts["revenue_ops@3M-2024-06-30"] = {"value": "1", "validation_status": "verified"}  # TMC's misread header
    assert _status(facts, "C16") == "fail"
    facts["eps_basic@FY2026"]["value"] = "100"  # EPS read 10x
    assert _status(facts, "C17@FY2026") == "fail"
