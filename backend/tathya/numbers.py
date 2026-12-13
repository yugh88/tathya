# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Number, unit and scale normalisation for Indian financial documents.

- Indian digit grouping (1,21,74,046), western grouping (12,174,046)
- parentheses = negative: (610.32) -> -610.32
- dash / nil markers -> zero with flag
- scale words: crore / lakh / million / billion / thousand
All arithmetic in Decimal. Never float.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

SCALES: dict[str, Decimal] = {
    "thousand": Decimal(10) ** 3,
    "thousands": Decimal(10) ** 3,
    "lakh": Decimal(10) ** 5,
    "lakhs": Decimal(10) ** 5,
    "lac": Decimal(10) ** 5,
    "lacs": Decimal(10) ** 5,
    "million": Decimal(10) ** 6,
    "millions": Decimal(10) ** 6,
    "mn": Decimal(10) ** 6,
    "crore": Decimal(10) ** 7,
    "crores": Decimal(10) ** 7,
    "cr": Decimal(10) ** 7,
    "billion": Decimal(10) ** 9,
    "bn": Decimal(10) ** 9,
}

_NUM = re.compile(r"^\(?-?\s*[₹`]?\s*\d[\d,]*(\.\d+)?\s*\)?%?$")
_DASHES = {"-", "–", "—", "nil", "Nil", "NIL"}


class NumberParseError(ValueError):
    pass


@dataclass(frozen=True)
class ParsedNumber:
    value: Decimal
    negative_by_parentheses: bool = False
    was_dash: bool = False
    is_percent: bool = False
    raw: str = ""


def parse_number(text: str) -> ParsedNumber:
    """Parse one numeric token exactly as printed. Raises NumberParseError if not a number."""
    raw = text
    t = text.strip().replace("−", "-").replace("\xa0", " ")
    if t in _DASHES:
        return ParsedNumber(Decimal(0), was_dash=True, raw=raw)
    if not _NUM.match(t):
        raise NumberParseError(f"not a number: {text!r}")
    paren = t.startswith("(") and t.endswith(")")
    pct = t.endswith("%")
    t = t.strip("()%").replace("₹", "").replace("`", "").replace(",", "").replace(" ", "")
    try:
        v = Decimal(t)
    except InvalidOperation as e:  # pragma: no cover - regex guards this
        raise NumberParseError(text) from e
    if paren:
        v = -abs(v)
    return ParsedNumber(v, negative_by_parentheses=paren, is_percent=pct, raw=raw)


def check_indian_grouping(text: str) -> bool:
    """True if digit grouping is valid Indian (x,xx,xx,xxx) or western (x,xxx,xxx) grouping."""
    digits = text.strip("()₹ ").split(".")[0]
    if "," not in digits:
        return True
    parts = digits.split(",")
    if any(not p.isdigit() for p in parts):
        return False
    tail = parts[-1]
    if len(tail) != 3:
        return False
    western = all(len(p) == 3 for p in parts[1:-1]) and 1 <= len(parts[0]) <= 3
    indian = all(len(p) == 2 for p in parts[1:-1]) and 1 <= len(parts[0]) <= 2
    return western or indian


_SCALE_RX = re.compile(
    r"(?:₹|rs\.?|inr|`)\s*(?:in\s+)?(thousands?|lakhs?|lacs?|millions?|mn|crores?|cr|billions?|bn)\b"
    r"|in\s+(?:₹|rs\.?|inr|`)\s*(thousands?|lakhs?|lacs?|millions?|mn|crores?|cr|billions?|bn)\b",
    re.IGNORECASE,
)


def detect_scale(text: str) -> tuple[str, Decimal] | None:
    """Find a statement-level scale declaration like '(in ₹ million, unless otherwise stated)'."""
    m = _SCALE_RX.search(text)
    if not m:
        return None
    word = (m.group(1) or m.group(2)).lower()
    return word, SCALES[word]


def to_rupees(value: Decimal, scale_word: str) -> Decimal:
    return value * SCALES[scale_word.lower()]


def rupees_to(value: Decimal, scale_word: str) -> Decimal:
    return value / SCALES[scale_word.lower()]


def fmt_indian(value: Decimal, places: int = 2) -> str:
    """Format with Indian digit grouping: 12174046 -> 1,21,74,046."""
    q = Decimal(1).scaleb(-places) if places else Decimal(1)
    v = value.quantize(q)
    neg = v < 0
    s = f"{abs(v):.{places}f}"
    whole, _, frac = s.partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    out = whole + (("." + frac) if frac else "")
    return f"-{out}" if neg else out


def fmt_crore(rupees: Decimal, places: int = 2) -> str:
    return f"₹{fmt_indian(rupees / SCALES['crore'], places)} cr"
