# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Workstream 4: upper price band everywhere (AU Treasury session 14-Dec-2026, 20:11–20:45).

Exact Decimal conversions from the lower to the upper band with their formula and inputs (lineage), lot rounding and
odd lots, fixed-amount fresh issues, and the metric set computing both bands with the upper band first."""
from __future__ import annotations

from decimal import Decimal as D

from hypothesis import given, settings
from hypothesis import strategies as st

from tathya.calc import band
from tathya.calc.metrics import compute_metrics
from tathya.extract.common import rec
from tathya.models import CalcStatus, MetricInput, ValidationStatus


def mi(name, v, unit="INR"):
    return MetricInput(name=name, value=D(v), unit=unit, period="OFFER")


prices = st.integers(min_value=10, max_value=5000)


@given(shares=st.integers(min_value=1, max_value=10**9), lo=prices, step=st.integers(min_value=0, max_value=500))
@settings(max_examples=200, deadline=None)
def test_amount_for_fixed_shares_restates_exactly(shares, lo, step):
    hi = lo + step
    r = band.amount_fixed_shares("x", "Issue size @ upper band", mi("Issue size @ lower", shares * lo),
                                 mi("Lower", lo), mi("Upper", hi))
    assert r.result == D(shares * hi)  # exact: shares × upper, no rounding
    assert "Upper band / Lower band" in r.formula and len(r.inputs) == 3  # lineage: the published figure and both prices


@given(eps_paise=st.integers(min_value=1, max_value=10**6), lo=prices, step=st.integers(min_value=0, max_value=500))
@settings(max_examples=200, deadline=None)
def test_multiple_restates_to_upper(eps_paise, lo, step):
    hi, eps = lo + step, D(eps_paise) / 100
    r = band.multiple_to_upper("pe", "P/E @ upper", mi("P/E @ lower", D(lo) / eps, "x"), mi("Lower", lo), mi("Upper", hi))
    assert abs(r.result - D(hi) / eps) < D("1e-18")


@given(amount=st.integers(min_value=0, max_value=10**11), lo=prices, step=st.integers(min_value=1, max_value=500))
@settings(max_examples=200, deadline=None)
def test_fixed_amount_buys_fewer_shares_at_the_upper_band(amount, lo, step):
    hi = lo + step
    a = mi("Fresh issue amount", amount)
    s_hi = band.shares_for_amount("h", "h", a, mi("Upper", hi)).result
    s_lo = band.shares_for_amount("l", "l", a, mi("Lower", lo)).result
    assert s_hi * hi <= amount < (s_hi + 1) * hi  # floor: never rounded up
    assert s_hi <= s_lo


@given(amount=st.integers(min_value=0, max_value=10**10), price=prices, lot=st.integers(min_value=1, max_value=5000))
@settings(max_examples=300, deadline=None)
def test_application_is_whole_lots_and_never_overspends(amount, price, lot):
    recs = {r.metric_id.split("_")[-1]: r.result for r in band.application("app", mi("Amount", amount),
                                                                           mi("Price", price), mi("Lot", lot, "shares"))}
    assert recs["shares"] % lot == 0 and recs["shares"] == recs["lots"] * lot
    assert recs["amount"] <= amount and recs["unused"] == amount - recs["amount"] >= 0
    assert recs["unused"] < price * lot  # one more lot would overspend


def test_odd_lots_are_flagged_with_the_whole_lot_figure():
    r = band.odd_lot("odd", mi("Shares", 50, "shares"), mi("Lot", 21, "shares"))
    assert r.result == 8 and r.exception_status == CalcStatus.NOT_MEANINGFUL and "round down to 42" in r.note
    assert band.odd_lot("odd", mi("Shares", 42, "shares"), mi("Lot", 21, "shares")).exception_status == CalcStatus.OK
    assert band.odd_lot("odd", mi("Shares", 1, "shares"), mi("Lot", 0, "shares")).exception_status == CalcStatus.DIV_BY_ZERO


def test_bad_bands_are_not_converted():
    r = band.amount_fixed_shares("x", "x", mi("A", 100), mi("Lower", 700), mi("Upper", 665))
    assert r.result is None and r.exception_status == CalcStatus.NOT_MEANINGFUL and "below lower" in r.note


def test_tonbo_golden_lot_values_at_both_bands():
    # Tonbo: lot 21, band ₹665–700 (Prospectus, regression reference). ₹20 cr application at the upper band.
    lot, lo, hi = mi("Lot", 21, "shares"), mi("Lower", 665), mi("Upper", 700)
    up = {r.metric_id: r.result for r in band.application("u", mi("Amount", 200000000), hi, lot)}
    dn = {r.metric_id: r.result for r in band.application("d", mi("Amount", 200000000), lo, lot)}
    assert up["u_lots"] == 13605 and up["u_shares"] == 285705 and up["u_amount"] == D("199993500")
    assert dn["d_lots"] == 14321 and dn["d_shares"] == 300741 and dn["d_amount"] == D("199992765")


def _f(fid, v, unit="INR", period=None, grp="issue"):
    r = rec(fid, fid, grp, D(v), unit=unit, period=period)
    r.validation_status, r.confidence = ValidationStatus.VERIFIED, 0.95
    return r


def test_metrics_put_the_upper_band_first_and_handle_a_fixed_amount_fresh_issue():
    facts = {f.field_id: f for f in (
        _f("price_band_low", 95, "INR"), _f("price_band_high", 100, "INR"), _f("lot_size", 1200, "shares"),
        _f("pre_offer_shares", 10_000_000, "shares"), _f("ofs_shares", 0, "shares"),
        _f("fresh_issue_amount", 499_999_900, "INR"))}
    ms = compute_metrics(facts)
    g = lambda k: ms.get(k).result  # noqa: E731
    assert g("fresh_shares_high") == 4_999_999 and g("fresh_shares_low") == 5_263_156
    assert g("post_shares_high") == 14_999_999 and g("post_shares_low") == 15_263_156
    assert g("mcap_high") == D(14_999_999 * 100) and g("mcap_low") == D(15_263_156 * 95)
    assert g("issue_size_high") == D(4_999_999 * 100) and g("issue_size_low") == D(5_263_156 * 95)
    assert "upper band" in ms.get("mcap_high").metric and "lower band" in ms.get("mcap_low").metric
    assert g("lot_value_high") == D(120000) and g("lot_value_low") == D(114000)
    ids = [r.metric_id for r in ms.records]
    assert ids.index("mcap_high") < ids.index("mcap_low")  # upper band computed (and listed) first


def test_published_lower_band_figures_get_an_upper_band_twin_with_lineage():
    facts = {f.field_id: f for f in (
        _f("price_band_low", 665), _f("price_band_high", 700),
        _f("issue_size_inr@lower_band", 8095740590), _f("min_application_inr@lower_band", 13965),
        _f("pe@lower_band", D("74.89"), "x"))}
    ms = compute_metrics(facts)
    assert ms.get("issue_size_inr@upper_band").result == D(8095740590) * 700 / 665
    assert ms.get("min_application_inr@upper_band").result == D(14700)
    r = ms.get("pe@upper_band")
    assert abs(r.result - D("74.89") * 700 / 665) < D("1e-18")
    assert [i.field_id for i in r.inputs] == ["pe@lower_band", "price_band_low", "price_band_high"]
    del facts["price_band_low"]
    assert compute_metrics(facts).get("issue_size_inr@upper_band").exception_status == CalcStatus.MISSING_INPUT
