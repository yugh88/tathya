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
