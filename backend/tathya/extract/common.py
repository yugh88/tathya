"""Shared extraction helpers: document handle, citations with bbox, table-row parsing, periods."""
from __future__ import annotations

import calendar
import re
from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal

import pymupdf

from tathya.ingest.parse import Page, normalise
from tathya.models import Criticality, DocumentRecord, ExtractedFieldRecord, SourceRef, ValidationStatus
from tathya.numbers import NumberParseError, ParsedNumber, parse_number

MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}


@dataclass
class Doc:
    record: DocumentRecord
    pages: list[Page]
    path: str

    _pdf: pymupdf.Document | None = None

    @property
    def pdf(self) -> pymupdf.Document:
        if self._pdf is None:
            self._pdf = pymupdf.open(self.path)
        return self._pdf

    def page(self, n: int) -> Page:
        return self.pages[n - 1]

    def find_pages(self, pattern: str, flags: int = re.I, start: int = 1, end: int | None = None) -> list[int]:
        rx = re.compile(pattern, flags)
        hi = end or len(self.pages)
        return [p.number for p in self.pages[start - 1: hi] if rx.search(p.norm())]

    def bbox(self, page_no: int, needle: str) -> tuple[float, float, float, float] | None:
        if not needle:
            return None
        try:
            pg = self.pdf[page_no - 1]
            first = needle.strip().splitlines()[0][:80]
            rects = pg.search_for(first)
            if not rects:
                words = first.split()
                rects = pg.search_for(" ".join(words[:4])) if len(words) >= 2 else []
            if not rects:
                return None
            r = rects[0]
            return (round(r.x0, 1), round(r.y0, 1), round(r.x1, 1), round(r.y1, 1))
        except Exception:  # noqa: BLE001 - bbox is best-effort; citation still has page + snippet
            return None

    def cite(self, page_no: int, snippet: str, section: str | None = None,
             bbox_needle: str | None = None) -> SourceRef:
        pg = self.page(page_no)
        return SourceRef(doc_id=self.record.doc_id, file=self.record.filename, page=page_no,
                         printed_page=pg.printed_folio, section=section, snippet=normalise(snippet)[:600],
                         bbox=self.bbox(page_no, bbox_needle or snippet))


def try_num(s: str) -> ParsedNumber | None:
    try:
        return parse_number(s)
    except NumberParseError:
        return None


def table_row(page: Page, label_rx: str, ncols: int, max_label_lines: int = 2, occurrence: int = 1
              ) -> tuple[list[ParsedNumber], str, str] | None:
    """Find a row label in a text-extracted table and return its next `ncols` numbers.

    Returns (numbers, verbatim snippet, label line) or None.
    """
    lines = page.lines
    rx = re.compile(label_rx, re.I)
    seen = 0
    for i, ln in enumerate(lines):
        if not rx.search(normalise(ln)):
            continue
        seen += 1
        if seen < occurrence:
            continue
        nums: list[ParsedNumber] = []
        used = [ln]
        skipped = 0
        j = i + 1
        while j < len(lines) and len(nums) < ncols:
            pn = try_num(lines[j])
            if pn is None:
                if nums or skipped >= max_label_lines:
                    break
                skipped += 1
                used.append(lines[j])
            else:
                nums.append(pn)
                used.append(lines[j])
            j += 1
        if len(nums) == ncols:
            return nums, "\n".join(used), ln
    return None


def statement_periods(text: str) -> list[str]:
    """Period ids in column order from a statement header.

    'For the period ended June 30, 2026 | For the year ended March 31, 2026 2025 2024'
      -> ['3M-2026-06-30', 'FY2026', 'FY2025', 'FY2024']
    'As at June 30, 2026 | As at March 31, 2026 2025 2024' -> ['AT-2026-06-30', 'AT-2026-03-31', ...]
    """
    t = normalise(text)
    out: list[str] = []
    m = re.search(r"(?:period|months) ended (\w+) (\d{1,2}),? (\d{4})", t, re.I)
    if m and m.group(1).lower() in MONTHS and m.group(1).lower() != "march":
        mon = MONTHS[m.group(1).lower()]
        months = (mon - 3) % 12 or 12
        out.append(f"{months}M-{m.group(3)}-{mon:02d}-{int(m.group(2)):02d}")
    m2 = re.search(r"year ended March 31,?((?:\s+\d{4}){1,5})", t, re.I)
    if m2:
        out += [f"FY{y}" for y in m2.group(1).split()]
    if out:
        return out
    # balance-sheet style
    m = re.search(r"As at (\w+) (\d{1,2}),? (\d{4})", t)
    if m and m.group(1).lower() in MONTHS and m.group(1).lower() != "march":
        mon = MONTHS[m.group(1).lower()]
        out.append(f"AT-{m.group(3)}-{mon:02d}-{int(m.group(2)):02d}")
    m2 = re.search(r"As at March 31,?((?:\s+\d{4}){1,5})", t)
    if m2:
        out += [f"AT-{y}-03-31" for y in m2.group(1).split()]
    return out


def fy_of(period: str) -> str:
    """AT-2026-03-31 -> FY2026 (for pairing balance-sheet points with fiscal years)."""
    m = re.fullmatch(r"AT-(\d{4})-03-31", period)
    return f"FY{m.group(1)}" if m else period


def rec(field_id: str, name: str, group: str, value: Decimal | str | None, *, unit: str | None = None,
        period: str | None = None, source: SourceRef | None = None, raw: str | None = None,
        critical: bool = False, confidence: float = 0.9, status: ValidationStatus = ValidationStatus.NEEDS_REVIEW,
        note: str = "") -> ExtractedFieldRecord:
    return ExtractedFieldRecord(
        field_id=field_id, field_name=name, group=group, value=value, raw_text=raw, unit=unit, period=period,
        source=source, confidence=confidence, validation_status=status,
        criticality=Criticality.CRITICAL if critical else Criticality.NON_CRITICAL, note=note,
    )


def first_match(doc: Doc, pattern: str, pages: Iterable[int] | None = None, flags: int = re.I
                ) -> tuple[int, re.Match[str]] | None:
    rx = re.compile(pattern, flags)
    for n in pages or range(1, len(doc.pages) + 1):
        m = rx.search(doc.page(n).norm())
        if m:
            return n, m
    return None
