# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Upper price band: the bank evaluates every IPO at the upper band (AU Treasury session, 14-Dec-2026, 20:21:
"whenever we evaluate investment is always on the upper price band"; 20:27: exchange data is often published at the
lower band and "it's take manual effort to convert those"). Exact Decimal conversions, each a metric record with its
formula and inputs, so the lineage of every converted figure is visible and auditable.

Which conversion applies depends on what is fixed when the price moves within the band:
  * a fixed SHARE count (OFS shares, a fresh issue stated in shares, a lot): amounts scale with price.
        amount@upper = shares × upper          (or amount@lower × upper / lower when only the amount is published)
  * a fixed RUPEE amount (a fresh issue "aggregating up to ₹X crore"): the share count changes with price.
        shares@price = floor(amount / price)   → fewer shares, and so fewer post-issue shares, at the upper band
  * per-share multiples with a fixed denominator (P/E on EPS, P/B on NAV): multiple@upper = multiple@lower × upper / lower
  * an application amount: whole lots only. lots = floor(amount / (price × lot)); the remainder is reported, never
    rounded up; an application given in shares that is not a whole number of lots is an odd lot and is flagged.
"""
from __future__ import annotations

from decimal import ROUND_FLOOR, Decimal

from tathya.calc import engine as E
from tathya.models import CalcStatus, CalculatedMetricRecord, MetricInput

D = Decimal


def _need_band(lower: MetricInput, upper: MetricInput) -> str | None:
    if lower.value <= 0 or upper.value <= 0:
        return "price must be positive"
    if upper.value < lower.value:
        return "upper band is below lower band"
    return None


def amount_fixed_shares(mid: str, label: str, amount_lower: MetricInput, lower: MetricInput,
                        upper: MetricInput) -> CalculatedMetricRecord:
    """An amount published at the lower band for a FIXED number of shares, restated at the upper band."""
    f = f"{amount_lower.name} × Upper band / Lower band (share count fixed)"
    bad = _need_band(lower, upper)
    if bad:
        return E._rec(mid, label, None, "INR", f, [amount_lower, lower, upper], "OFFER", CalcStatus.NOT_MEANINGFUL, bad)
    return E._rec(mid, label, amount_lower.value * upper.value / lower.value, "INR", f,
                  [amount_lower, lower, upper], "OFFER")


def multiple_to_upper(mid: str, label: str, mult_lower: MetricInput, lower: MetricInput,
                      upper: MetricInput) -> CalculatedMetricRecord:
    """A per-share multiple (P/E, P/B, mcap/sales at a fixed share count) published at the lower band."""
    f = f"{mult_lower.name} × Upper band / Lower band (denominator fixed)"
    bad = _need_band(lower, upper)
    if bad:
        return E._rec(mid, label, None, "x", f, [mult_lower, lower, upper], "OFFER", CalcStatus.NOT_MEANINGFUL, bad)
    return E._rec(mid, label, mult_lower.value * upper.value / lower.value, "x", f, [mult_lower, lower, upper], "OFFER")


def shares_for_amount(mid: str, label: str, amount: MetricInput, price: MetricInput) -> CalculatedMetricRecord:
    """Shares a FIXED rupee amount buys at a price (a fresh issue stated in ₹): floor, never rounded up."""
    f = f"floor({amount.name} / {price.name})"
    if price.value <= 0:
        return E._rec(mid, label, None, "shares", f, [amount, price], "OFFER", CalcStatus.DIV_BY_ZERO)
    n = (amount.value / price.value).to_integral_value(rounding=ROUND_FLOOR)
    return E._rec(mid, label, n, "shares", f, [amount, price], "OFFER", places=0)


def application(prefix: str, amount: MetricInput, price: MetricInput, lot: MetricInput) -> list[CalculatedMetricRecord]:
    """Whole lots an application amount buys at a price: lots, shares, amount used and the unused remainder."""
    f_lots = f"floor({amount.name} / ({price.name} × {lot.name}))"
    if price.value <= 0 or lot.value <= 0:
        return [E._rec(f"{prefix}_lots", "Lots", None, "count", f_lots, [amount, price, lot], "OFFER",
                       CalcStatus.DIV_BY_ZERO)]
    lots = (amount.value / (price.value * lot.value)).to_integral_value(rounding=ROUND_FLOOR)
    shares = lots * lot.value
    used = shares * price.value
    ins = [amount, price, lot]
    return [E._rec(f"{prefix}_lots", "Whole lots", lots, "count", f_lots, ins, "OFFER", places=0),
            E._rec(f"{prefix}_shares", "Shares applied", shares, "shares", "Whole lots × Lot", ins, "OFFER", places=0),
            E._rec(f"{prefix}_amount", "Amount applied", used, "INR", "Shares applied × Price", ins, "OFFER"),
            E._rec(f"{prefix}_unused", "Unused remainder (not applied)", amount.value - used, "INR",
                   f"{amount.name} − Amount applied", ins, "OFFER")]


def odd_lot(mid: str, shares: MetricInput, lot: MetricInput) -> CalculatedMetricRecord:
    """A quantity in shares checked against the lot: whole lots kept, odd shares flagged (bids are in lots only)."""
    f = f"{shares.name} mod {lot.name}"
    if lot.value <= 0:
        return E._rec(mid, "Odd-lot shares", None, "shares", f, [shares, lot], "OFFER", CalcStatus.DIV_BY_ZERO)
    odd = shares.value % lot.value
    r = E._rec(mid, "Odd-lot shares (not a whole lot)", odd, "shares", f, [shares, lot], "OFFER", places=0)
    if odd:
        r.exception_status = CalcStatus.NOT_MEANINGFUL
        r.note = f"{odd} shares are not a whole lot of {lot.value}: bids are in whole lots only; round down to " \
                 f"{shares.value - odd} shares"
    return r


# Published at the lower band → restated at the upper band. field_id prefix → (conversion, label, unit)
LOWER_BAND_FACTS = {
    "issue_size_inr": ("amount", "Issue size"),
    "min_application_inr": ("amount", "Minimum application amount"),
    "mcap_inr": ("amount", "Market capitalisation"),
    "anchor_amount_inr": ("amount", "Anchor book size"),
    "qib_amount_inr": ("amount", "QIB portion"),
    "nii_amount_inr": ("amount", "NII portion"),
    "rii_amount_inr": ("amount", "Retail portion"),
    "pe": ("multiple", "P/E"),
    "pb": ("multiple", "P/B"),
    "mcap_to_revenue": ("multiple", "Market cap / Revenue"),
}


def convert_lower_band_facts(inp, ms) -> None:
    """Every figure an exchange (or the RHP) published at the lower band — a fact whose id ends '@lower_band' — gets
    an upper-band twin '<base>@upper_band' with its conversion formula. `inp(fid)` returns a MetricInput or None."""
    lo, hi = inp("price_band_low", "Lower band"), inp("price_band_high", "Upper band")
    for base, (kind, label) in LOWER_BAND_FACTS.items():
        x = inp(f"{base}@lower_band", f"{label} @ lower band (as published)")
        if x is None:
            continue
        mid = f"{base}@upper_band"
        if lo is None or hi is None:
            ms.add(E.missing(mid, f"{label} @ upper band", "INR" if kind == "amount" else "x",
                             "× Upper / Lower", "OFFER", ["price band"]))
        elif kind == "amount":
            ms.add(amount_fixed_shares(mid, f"{label} @ upper band (converted)", x, lo, hi))
        else:
            ms.add(multiple_to_upper(mid, f"{label} @ upper band (converted)", x, lo, hi))
