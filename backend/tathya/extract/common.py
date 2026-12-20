# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Shared extraction helpers: document handle, citations with bbox, table-row parsing, periods."""
from __future__ import annotations

import calendar
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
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
    errors: list[str] = field(default_factory=list)  # extractor failures on this document (reported, never fatal)

    @property
    def pdf(self) -> pymupdf.Document:
        if self._pdf is None:
            self._pdf = pymupdf.open(self.path)
        return self._pdf

    _sections: object | None = None

    @property
    def sections(self):  # noqa: ANN201 - tathya.locate.sections.SectionIndex (imported lazily: no cycle)
        """SEBI section ranges (TOC + headings), built once per document."""
        if self._sections is None:
            from tathya.locate.sections import build_index
            self._sections = build_index(self.pages)
        return self._sections

    def page(self, n: int) -> Page:
        if not 1 <= n <= len(self.pages):  # never wrap around: pages[-k] would silently cite the wrong page
            raise IndexError(f"page {n} outside 1..{len(self.pages)} of {self.record.filename}")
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


def _note_ref(raw: str | None) -> bool:
    """A note / annexure reference as printed in a statement's Notes column: "23" or "2.1" (no comma, no sign, at
    most one decimal digit, so a two-decimal figure such as an EPS of "2.10" is never taken for a note)."""
    return bool(raw) and bool(re.fullmatch(r"\d{1,2}(?:\.\d)?", raw.strip()))


def table_row(page: Page, label_rx: str, ncols: int, max_label_lines: int = 2, occurrence: int = 1,
              after_rx: str | None = None, note_col: bool = False) -> tuple[list[ParsedNumber], str, str] | None:
    """Find a row label in a text-extracted table and return its next `ncols` numbers.

    The label may wrap onto a second line ("Depreciation and / amortisation expense"). With `after_rx`, only
    rows below a section line are considered (Ind AS "Borrowings" under "Non-current liabilities").
    With `note_col` (the header has a "Notes" column), a bare note number before the figures is not a figure.
    Returns (numbers, verbatim snippet, label line) or None.
    """
    lines = page.lines
    rx = re.compile(label_rx, re.I)
    start = 0
    if after_rx:
        arx = re.compile(after_rx, re.I)
        hit = next((i for i, ln in enumerate(lines) if arx.search(normalise(ln))), None)
        if hit is None:
            return None
        start = hit + 1
    seen = 0
    for i in range(start, len(lines)):
        ln = lines[i]
        label_lines = 1
        if not rx.search(normalise(ln)):
            # a label wrapped over several text lines ("Revenue / from / operations"): join up to 5 number-free lines
            joined, k = ln, i + 1
            while k < len(lines) and k - i < 5 and lines[k].strip() and try_num(lines[k]) is None:
                joined += " " + lines[k]
                k += 1
                if rx.search(normalise(joined)):
                    break
            else:
                continue
            if not rx.search(normalise(joined)):
                continue
            label_lines = k - i
        seen += 1
        if seen < occurrence:
            continue
        if page.route == "ocr":
            # OCR v2 rebuilds table rows: the figures follow the label on the same line ("Revenue from operations
            # 2,333.48 9,681.22 ..."). Read only when the row carries exactly the header's column count (after a note
            # number); any other count is ambiguous and the row is not read (NOT FOUND, no guess).
            row = " ".join(x.strip() for x in lines[i: i + label_lines])
            m = rx.search(normalise(row))
            tail = normalise(row)[m.end():].split() if m else []
            k = len(tail)
            while k > 0 and try_num(tail[k - 1]) is not None:
                k -= 1
            figs = tail[k:]
            unnamed_note = _note_ref(figs[0]) if figs else False
            unnamed_note = unnamed_note and all(re.search(r",|\.\d\d$", x) for x in figs[1:])
            if len(figs) == ncols + 1 and (note_col or unnamed_note) and re.fullmatch(r"\d{1,2}(?:\.\d)?", figs[0]):
                figs = figs[1:]
            if figs:
                if len(figs) != ncols:
                    return None
                return [try_num(x) for x in figs], row, row  # type: ignore[misc]
        nums: list[ParsedNumber] = []
        used = lines[i: i + label_lines]
        skipped = 0
        split = False
        j = i + label_lines
        while j < len(lines) and len(nums) < ncols:
            pn = try_num(lines[j])
            parts = lines[j].split()
            if pn is None and len(parts) > 1 and all(try_num(x) is not None for x in parts):
                if len(nums) + len(parts) > ncols:
                    # one line holds more figures than the header has periods (an OCR-wrapped header lost a column):
                    # which figure belongs to which period is ambiguous, so the row is not read (NOT FOUND, no guess)
                    return None
                nums.extend(try_num(x) for x in parts)  # two columns merged on one text line
                used.append(lines[j])
                j += 1
                continue
            if pn is None:
                if nums or skipped >= max_label_lines:
                    break
                if re.match(r"\s*(?:attributable to|owners of|non-controlling interest)", lines[j], re.I):
                    split = True  # the figures below belong to the attribution split, not to this line item
                    break
                skipped += 1
                used.append(lines[j])
            elif note_col and not nums and re.fullmatch(r"\d{1,2}(?:\.\d)?|[A-Z]{1,2}\.?\d{1,2}", lines[j].strip()):
                used.append(lines[j])  # the note reference ("19", "2.1"), not the first period's figure
            else:
                nums.append(pn)
                used.append(lines[j])
            j += 1
        if split:
            continue
        if len(nums) == ncols and not note_col and j < len(lines) and _note_ref(nums[0].raw) \
                and any(re.search(r",|\.\d\d", (x.raw or "")) for x in nums[1:]):
            # one figure more than the header has periods, and the first is a bare note/annexure reference ("23",
            # "2.1") where the figures carry decimals: a Notes column the header did not name. Without this every
            # period would take its neighbour's figure (FY2025 reading FY2026's value).
            nxt = try_num(lines[j])
            if nxt is not None:
                nums = nums[1:] + [nxt]
                used.append(lines[j])
                j += 1
                if j < len(lines) and try_num(lines[j]) is not None:
                    return None  # still more figures than periods: ambiguous, not read
        if len(nums) >= ncols:
            nums = nums[:ncols]
            return nums, "\n".join(used), " ".join(x.strip() for x in lines[i: i + label_lines])
    return None


_MONTH_RX = "|".join(m for m in MONTHS)
_DATE_RX = re.compile(rf"\b({_MONTH_RX}) (\d{{1,2}}),?\s*(\d{{4}})((?:\s+\d{{4}}\b)*)", re.I)  # "March 31,2025" too
_STUB_WORDS = {"three": 3, "six": 6, "nine": 9, "3": 3, "6": 6, "9": 9}


_NOTE_COL = re.compile(r"\bParticulars\s+(?:Notes?|Note No\.?|Note Ref\.?|Ref(?:erence)?\.? No\.?|Annex(?:ure)?\.?(?: No\.?)?"
                       r"|Sch(?:edule)?\.?(?: No\.?)?)(?=\W|$)",
                       re.I)


def has_note_column(text: str) -> bool:
    """The statement header carries a "Notes" / "Annexure No." column between the labels and the figures."""
    return bool(_NOTE_COL.search(normalise(text)))


def statement_periods(text: str) -> list[str]:
    """Period ids in column order from a statement header, whatever its layout:

    'For the period ended June 30, 2026 | For the year ended March 31, 2026 2025 2024'   (compact years)
    'For the three months ended June 30, 2026 For the year ended March 31, 2026 For the year ended ...'
    'For the six month period ended For the Financial Year ended September 30, 2026 September 30, 2025
     March 31, 2026 March 31, 2025 March 31, 2024'                                      (dates apart from 'ended')
      -> P&L: ['6M-2026-09-30', '6M-2025-09-30', 'FY2026', 'FY2025', 'FY2024']
    'As at June 30, 2026 | As at March 31, 2026 ...' -> balance sheet: ['AT-2026-06-30', 'AT-2026-03-31', ...]
    Only the header window (from the first period phrase, ~500 chars) is read, so notes below a table don't add columns.
    """
    t = normalise(text)
    part = re.search(r"\bParticulars\b", t)  # column headers follow "Particulars"; intro text above it is ignored
    first = re.search(r"(?:period|months?|year) ended|As (?:at|of)\b", t[part.end():] if part else t, re.I)
    if first and part:
        t = t[part.end():]
    if not first:
        return _bare_periods(t[part.end(): part.end() + 300]) if part else []
    win = t[first.start(): first.start() + 500]
    # day-first dates ("31st March, 2025", "30 June 2026") read as "March 31, 2025"
    win = re.sub(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({_MONTH_RX}),?\s*(\d{{4}})\b", r"\2 \1, \3", win, flags=re.I)
    balance = bool(re.match(r"As (?:at|of)\b", win, re.I))
    sw = re.search(r"\b(three|six|nine|3|6|9)[- ]months?\b", win, re.I)
    out: list[str] = []
    # "For the three months period ended on | Fiscals | June 30, 2026 | 2026 2025 2024": the bare years after the stub
    # date are the fiscal-year columns, not more stubs (the header names "Fiscals" and prints no March date)
    fiscal_cols = bool(re.search(r"\bFiscals?\b", win, re.I)) and not re.search(r"\bMarch 31\b", win, re.I)
    for m in _DATE_RX.finditer(win):
        mon, day = MONTHS[m.group(1).lower()], int(m.group(2))
        for k, y in enumerate([m.group(3)] + m.group(4).split()):
            if k > 0 and fiscal_cols and not balance and not (mon == 3 and day == 31):
                out.append(f"FY{y}")
                continue
            if balance:
                out.append(f"AT-{y}-{mon:02d}-{day:02d}")
            elif mon == 3 and day == 31:
                out.append(f"FY{y}")
            else:
                months = _STUB_WORDS[sw.group(1).lower()] if sw else ((mon - 3) % 12 or 12)
                out.append(f"{months}M-{y}-{mon:02d}-{day:02d}")
    if not out:  # "30-06-2026 31-03-2026 ..." under the period phrase
        out = _bare_periods(win, stub_months=_STUB_WORDS[sw.group(1).lower()] if sw else None, balance=balance)
    out = list(dict.fromkeys(out))
    # one column per "As at ..." / "... ended" phrase: fewer dates read than phrases printed means a column header
    # was not understood, and mapping figures to periods by position would shift every value: read nothing instead
    heads = len(re.findall(r"\bAs (?:at|of)\b|\b(?:period|months?|year) ended\b", win, re.I))
    if heads > len(out) and len(re.findall(r"\bAs (?:at|of)\b", win, re.I)) == heads:
        return []
    return out


_NUM_DATE_RX = re.compile(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4})\b")
_FY_RX = re.compile(r"\b(?:FY|Fiscal|F\.Y\.)\s?(?:(\d{2}|\d{4})\s?[-–/]\s?)?(\d{2}|\d{4})\b", re.I)


def _bare_periods(win: str, *, stub_months: int | None = None, balance: bool = False) -> list[str]:
    """Column headers without a period phrase: month-name dates ("March 31, 2026 March 31, 2025"), numeric dates
    ("30-06-2026", day first as printed in Indian filings) or fiscal labels ("FY 25-26", "Fiscal 2026"). Only the
    run of header tokens before the first table row is read; a column that cannot be read stops the run."""
    head = win[:200]
    found: list[tuple[int, str]] = []
    for m in _DATE_RX.finditer(head):
        mon, day = MONTHS[m.group(1).lower()], int(m.group(2))
        for y in [m.group(3)] + m.group(4).split():
            found.append((m.start(), _pid(int(y), mon, day, stub_months, balance)))
    for m in _NUM_DATE_RX.finditer(head):
        day, mon, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mon <= 12 and 1 <= day <= 31:
            found.append((m.start(), _pid(y, mon, day, stub_months, balance)))
    if not found:
        for m in _FY_RX.finditer(head):
            y = int(m.group(2))
            y = y + 2000 if y < 100 else y
            if m.group(1) and int(m.group(1)[-2:]) != (y - 1) % 100:
                continue  # "FY 24-26" is not a fiscal year
            found.append((m.start(), f"FY{y}"))
    return [pid for _, pid in sorted(found)]


def _pid(y: int, mon: int, day: int, stub_months: int | None, balance: bool) -> str:
    if balance:
        return f"AT-{y}-{mon:02d}-{day:02d}"
    if mon == 3 and day == 31:
        return f"FY{y}"
    return f"{stub_months or ((mon - 3) % 12 or 12)}M-{y}-{mon:02d}-{day:02d}"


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
