# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Unit declarations of tables and statements ("₹ in lakhs", "(₹ million)", "(Amount in Lakhs)", "in Crores INR").

Every amount in an RHP table is printed in the unit declared above that table. Code (never the model) finds the
declaration that governs a given line, scales the printed number by it, and records the declaration as printed on
the extracted value. The verifier reverses the scaling: the printed number in the verbatim quote times the declared
factor must equal the stored value, and the declaration must be the one the page prints for that table.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal

from tathya.numbers import SCALES

_UNIT = r"(thousands?|lakhs?|lacs?|millions?|mn|crores?|cr|billions?|bn)"
_CUR = r"(?:₹|`|%|rs\.?|inr|rupees|indian\s+rupees)"  # "%" is how OCR reads ₹ on scanned statements
# Declarations, never amounts: a unit word right after a currency or an "amounts/figures in" phrase, with no digit
# in between ("₹ 500 crore" is an amount, "₹ in crore" is a declaration).
_DECL = re.compile(
    rf"(?:\(|^|\s)(?:(?:all\s+)?(?:amounts?|figures?|values?)\s+(?:are\s+)?in\s+(?:{_CUR}\s*(?:in\s+)?)?{_UNIT}"
    rf"|(?:in\s+)?{_CUR}\s*(?:in\s+)?{_UNIT}"
    rf"|in\s+{_UNIT}\s+{_CUR})\b",
    re.IGNORECASE,
)
_CANON = {"thousand": "thousand", "thousands": "thousand", "lakh": "lakh", "lakhs": "lakh", "lac": "lakh",
          "lacs": "lakh", "million": "million", "millions": "million", "mn": "million", "crore": "crore",
          "crores": "crore", "cr": "crore", "billion": "billion", "billions": "billion", "bn": "billion"}


@dataclass(frozen=True)
class UnitDecl:
    word: str     # canonical: thousand | lakh | million | crore | billion
    text: str     # the declaration as printed, e.g. "(₹ in lakhs)"
    line: int     # index into the page's non-empty lines (-1 when the declaration came from the previous page)

    @property
    def factor(self) -> Decimal:
        return SCALES[self.word]


def unit_word(word: str | None) -> str | None:
    """Canonical unit of a bare unit word as printed next to an amount ("million", "Lakhs", "cr")."""
    return _CANON.get((word or "").strip().lower().rstrip("."))


def parse_unit(text: str | None) -> str | None:
    """Canonical unit word of a declaration ("₹ in Lakhs" -> "lakh"), or None if it is not one."""
    if not text:
        return None
    m = _DECL.search(" " + text)
    if not m:
        return None
    word = next(g for g in m.groups() if g)
    return _CANON[word.lower()]


def declarations(lines: list[str]) -> list[UnitDecl]:
    out = []
    for i, ln in enumerate(lines):
        m = _DECL.search(ln)
        if m and not re.search(r"\d[\d,]*\.?\d*\s*" + _UNIT, ln[max(0, m.start() - 12):m.end()], re.I):
            word = next(g for g in m.groups() if g)
            out.append(UnitDecl(_CANON[word.lower()], ln.strip(), i))
    return out


def governing(lines: list[str], line_index: int, prev_page_lines: list[str] | None = None) -> UnitDecl | None:
    """The declaration that governs the table row at `line_index`: the nearest one above it on the page, else the
    last one on the previous page (a statement continued without its header). None if neither exists."""
    above = [d for d in declarations(lines) if d.line <= line_index]
    if above:
        return above[-1]
    if prev_page_lines:
        prev = declarations(prev_page_lines)
        if prev:
            return UnitDecl(prev[-1].word, prev[-1].text, -1)
    return None


def line_of(lines: list[str], snippet: str) -> int | None:
    """Index of the first page line that the snippet starts with (how a cited row is located on its page)."""
    first = next((s.strip() for s in snippet.splitlines() if s.strip()), "")
    if not first:
        return None
    for i, ln in enumerate(lines):
        if ln.strip() == first or (len(first) > 8 and first in ln):
            return i
    return None
