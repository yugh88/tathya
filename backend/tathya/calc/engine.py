# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Deterministic calculation primitives.

Rules (UC2 Task 4):
- Decimal arithmetic on unrounded inputs; rounding only in `display`.
- Every result carries formula text, the exact inputs (with source lineage), unit and period.
- Division by zero, negative denominators and non-comparable periods are flagged, never hidden.
No LLM is involved anywhere in this module.
"""
from __future__ import annotations

import re
from decimal import ROUND_HALF_UP, Decimal, getcontext

from tathya.models import CalcStatus, CalculatedMetricRecord, MetricInput

getcontext().prec = 34  # IEEE decimal128 precision, ample for money

HUNDRED = Decimal(100)


def period_months(period: str | None) -> int | None:
    """FY2026 -> 12; 3M-2026-06-30 -> 3; AT-... (point in time) -> 0; unknown -> None."""
    if not period:
        return None
    if re.fullmatch(r"FY\d{4}", period):
        return 12
    m = re.fullmatch(r"(\d{1,2})M-\d{4}-\d{2}-\d{2}", period)
    if m:
        return int(m.group(1))
    if period.startswith("AT-") or period in {"POINT", "OFFER"}:
        return 0
    return None


def _q(v: Decimal, places: int) -> Decimal:
    return v.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)


def display(v: Decimal | None, unit: str, places: int = 2) -> str:
    if v is None:
        return "n/m"
    if unit == "%":
        return f"{_q(v, places)}%"
    if unit == "x":
        return f"{_q(v, places)}x"
    if unit == "INR":
        from tathya.numbers import fmt_crore, fmt_indian

        sign, a = ("−" if v < 0 else ""), abs(v)
        return sign + (fmt_crore(a, places) if a >= 10**6 else f"₹{fmt_indian(a, 0)}")
    if unit == "INR/share":
        return f"₹{_q(v, places)}"
    if unit == "shares":
        from tathya.numbers import fmt_indian

        return fmt_indian(v, 0)
    if unit == "days":
        return f"{_q(v, 0)} days"
    if unit == "count":
        return f"{_q(v, 0)}"
    return f"{_q(v, places)} {unit}".strip()


def _rec(metric_id, metric, result, unit, formula, inputs, period, status=CalcStatus.OK, note="", places=2):
    return CalculatedMetricRecord(
        metric_id=metric_id,
        metric=metric,
        result=result,
        display=display(result, unit, places) if status == CalcStatus.OK else f"n/m ({status.value})",
        formula=formula,
        inputs=list(inputs),
        period=period,
        unit=unit,
        exception_status=status,
        note=note,
    )


def missing(metric_id: str, metric: str, unit: str, formula: str, period: str | None, names: list[str]):
    return _rec(metric_id, metric, None, unit, formula, [], period, CalcStatus.MISSING_INPUT,
                note="missing input(s): " + ", ".join(names))


def _check_units(a: MetricInput, b: MetricInput) -> bool:
    return a.unit == b.unit


def ratio(
    metric_id: str,
    metric: str,
    num: MetricInput,
    den: MetricInput,
    *,
    as_percent: bool = False,
    unit: str | None = None,
    formula: str | None = None,
    period: str | None = None,
    require_same_period: bool = True,
    require_same_unit: bool = False,
    negative_den_not_meaningful: bool = True,
) -> CalculatedMetricRecord:
    u = "%" if as_percent else (unit or "x")
    f = formula or f"{num.name} / {den.name}" + (" × 100" if as_percent else "")
    p = period or num.period
    if require_same_unit and not _check_units(num, den):
        return _rec(metric_id, metric, None, u, f, [num, den], p, CalcStatus.UNIT_MISMATCH,
                    note=f"{num.unit} vs {den.unit}")
    if require_same_period:
        mn, md = period_months(num.period), period_months(den.period)
        if mn != md and not (mn == 0 or md == 0):
            return _rec(metric_id, metric, None, u, f, [num, den], p, CalcStatus.NON_COMPARABLE_PERIOD,
                        note=f"{num.period} vs {den.period}; not annualised")
    if den.value == 0:
        return _rec(metric_id, metric, None, u, f, [num, den], p, CalcStatus.DIV_BY_ZERO)
    if den.value < 0 and negative_den_not_meaningful:
        return _rec(metric_id, metric, None, u, f, [num, den], p, CalcStatus.NEGATIVE_DENOMINATOR,
                    note=f"{den.name} is negative ({den.value}); ratio not meaningful")
    r = num.value / den.value
    if as_percent:
        r *= HUNDRED
    return _rec(metric_id, metric, r, u, f, [num, den], p)


def growth(metric_id: str, metric: str, curr: MetricInput, prev: MetricInput) -> CalculatedMetricRecord:
    f = f"({curr.name} − {prev.name}) / |{prev.name}| × 100"
    mc, mp = period_months(curr.period), period_months(prev.period)
    if mc is None or mp is None or mc != mp:
        return _rec(metric_id, metric, None, "%", f, [curr, prev], curr.period, CalcStatus.NON_COMPARABLE_PERIOD,
                    note=f"{curr.period} ({mc}m) vs {prev.period} ({mp}m); not annualised")
    if prev.value == 0:
        return _rec(metric_id, metric, None, "%", f, [curr, prev], curr.period, CalcStatus.DIV_BY_ZERO)
    note = ""
    if prev.value < 0:
        note = "base period negative; growth computed on absolute base, interpret with care"
    r = (curr.value - prev.value) / abs(prev.value) * HUNDRED
    return _rec(metric_id, metric, r, "%", f, [curr, prev], curr.period, note=note)


def cagr(metric_id: str, metric: str, end: MetricInput, start: MetricInput, years: int) -> CalculatedMetricRecord:
    f = f"(({end.name} / {start.name}) ^ (1/{years}) − 1) × 100"
    if period_months(end.period) != 12 or period_months(start.period) != 12:
        return _rec(metric_id, metric, None, "%", f, [end, start], end.period, CalcStatus.NON_COMPARABLE_PERIOD)
    if start.value <= 0 or end.value <= 0:
        return _rec(metric_id, metric, None, "%", f, [end, start], end.period, CalcStatus.NOT_MEANINGFUL,
                    note="CAGR undefined for non-positive endpoints")
    # Decimal power with fractional exponent via ln/exp (exact to context precision)
    r = ((end.value / start.value).ln() / Decimal(years)).exp() - 1
    return _rec(metric_id, metric, r * HUNDRED, "%", f, [end, start], f"{start.period}→{end.period}")


def product(metric_id: str, metric: str, a: MetricInput, b: MetricInput, unit: str,
            formula: str | None = None, period: str | None = None) -> CalculatedMetricRecord:
    f = formula or f"{a.name} × {b.name}"
    return _rec(metric_id, metric, a.value * b.value, unit, f, [a, b], period or a.period)


def linear(metric_id: str, metric: str, terms: list[tuple[int, MetricInput]], unit: str, formula: str,
           period: str | None = None, require_same_period: bool = True) -> CalculatedMetricRecord:
    """Signed sum, e.g. EBITDA = PBT + finance costs + D&A − other income."""
    ins = [t[1] for t in terms]
    if require_same_period:
        ps = {period_months(i.period) for i in ins}
        if len(ps) > 1:
            return _rec(metric_id, metric, None, unit, formula, ins, period, CalcStatus.NON_COMPARABLE_PERIOD)
    units = {i.unit for i in ins}
    if len(units) > 1:
        return _rec(metric_id, metric, None, unit, formula, ins, period, CalcStatus.UNIT_MISMATCH,
                    note=str(sorted(units)))
    total = sum((Decimal(s) * i.value for s, i in terms), Decimal(0))
    return _rec(metric_id, metric, total, unit, formula, ins, period or ins[0].period)


def from_value(metric_id: str, metric: str, value: Decimal, unit: str, formula: str,
               inputs: list[MetricInput], period: str | None) -> CalculatedMetricRecord:
    return _rec(metric_id, metric, value, unit, formula, inputs, period)
