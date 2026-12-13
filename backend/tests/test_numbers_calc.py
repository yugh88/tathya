# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
from decimal import Decimal as D

import pytest
from hypothesis import given
from hypothesis import strategies as st

from tathya.calc import engine as E
from tathya.models import CalcStatus, MetricInput
from tathya.numbers import (
    NumberParseError,
    check_indian_grouping,
    detect_scale,
    fmt_indian,
    parse_number,
    to_rupees,
)


def mi(name, v, unit="INR", period="FY2026"):
    return MetricInput(name=name, value=D(str(v)), unit=unit, period=period)


@pytest.mark.parametrize("raw,val", [("1,21,74,046", "12174046"), ("12,174,046", "12174046"), ("(610.32)", "-610.32"),
                                     ("₹ 700", "700"), ("3,626.48", "3626.48"), ("-", "0"), ("9.75%", "9.75"),
                                     ("2,76,101.10", "276101.10")])
def test_parse(raw, val):
    assert parse_number(raw).value == D(val)


def test_parse_flags():
    assert parse_number("(610.32)").negative_by_parentheses
    assert parse_number("—").was_dash
    with pytest.raises(NumberParseError):
        parse_number("[●]")


def test_grouping():
    assert check_indian_grouping("1,21,74,046") and check_indian_grouping("12,174,046")
    assert not check_indian_grouping("1,2174,046")


def test_scale():
    assert detect_scale("(in ₹ million, unless otherwise stated)")[0] == "million"
    assert detect_scale("(₹ in lakhs)")[0] == "lakhs"
    assert to_rupees(D("3626.48"), "million") == D("3626480000")


def test_fmt_indian():
    assert fmt_indian(D("12174046"), 0) == "1,21,74,046"
    assert fmt_indian(D("-1704600000.5"), 2) == "-1,70,46,00,000.50"


def test_ratio_and_flags():
    r = E.ratio("m", "PAT margin", mi("PAT", "508.80"), mi("Revenue", "3626.48"), as_percent=True)
    assert r.exception_status == CalcStatus.OK and r.display == "14.03%"
    assert r.result == D("508.80") / D("3626.48") * 100  # unrounded kept
    assert E.ratio("m", "x", mi("a", 1), mi("b", 0)).exception_status == CalcStatus.DIV_BY_ZERO
    assert E.ratio("m", "RoE", mi("a", 1), mi("NW", -5)).exception_status == CalcStatus.NEGATIVE_DENOMINATOR
    stub = mi("PAT", "-177.37", period="3M-2026-06-30")
    assert E.ratio("m", "x", stub, mi("Rev", "3626.48")).exception_status == CalcStatus.NON_COMPARABLE_PERIOD


def test_growth_non_comparable_and_negative_base():
    g = E.growth("g", "Revenue growth", mi("Rev26", "3626.48"), mi("Rev25", "4690.80", period="FY2025"))
    assert g.display == "-22.69%"
    s = E.growth("g", "x", mi("PAT", "-177.37", period="3M-2026-06-30"), mi("PAT26", "508.80"))
    assert s.exception_status == CalcStatus.NON_COMPARABLE_PERIOD
    n = E.growth("g", "x", mi("a", 10), mi("b", -10, period="FY2025"))
    assert n.result == D(200) and "negative" in n.note


def test_cagr():
    c = E.cagr("c", "Revenue CAGR", mi("R26", "3626.48"), mi("R24", "4281.89", period="FY2024"), 2)
    assert c.display == "-7.97%"
    assert E.cagr("c", "x", mi("a", 1), mi("b", 0, period="FY2024"), 2).exception_status == CalcStatus.NOT_MEANINGFUL


def test_linear_unit_mismatch():
    r = E.linear("e", "EBITDA", [(1, mi("PBT", 1)), (1, mi("Fin", 1, unit="INR/share"))], "INR", "PBT+Fin")
    assert r.exception_status == CalcStatus.UNIT_MISMATCH


@given(st.decimals(min_value=D("0.01"), max_value=D("1e12"), places=2),
       st.decimals(min_value=D("0.01"), max_value=D("1e12"), places=2))
def test_ratio_exact_inverse(a, b):
    r = E.ratio("m", "x", mi("a", a), mi("b", b))
    assert abs(r.result * b - a) < D("1e-20") * max(a, 1)


@given(st.decimals(min_value=D(-10**15), max_value=D(10**15), places=2, allow_nan=False))
def test_fmt_parse_roundtrip(v):
    assert parse_number(fmt_indian(v, 2)).value == v


def test_display_negative_inr_and_count():
    from tathya.calc.engine import display

    assert display(D("-177370000"), "INR") == "−₹17.74 cr"
    assert display(D("43"), "count") == "43"
