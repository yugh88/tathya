# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Section index: which pages of an RHP belong to which standard section.

RHPs follow the SEBI ICDR layout, so the same ~20 sections appear in almost every offer document, in roughly the
same order. Two signals are combined, neither trusted alone:
  1. heading lines: a page whose first lines carry a known section title (many RHPs repeat the title as a running
     header on every page of the section, which makes this signal strong);
  2. the table of contents, when its printed folios can be mapped to PDF pages with a consistent offset.
The result maps a canonical section id to a (start, end) PDF page range. Unknown pages belong to no section;
callers fall back to the whole document, so a bad index costs recall, never a wrong value.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from tathya.ingest.parse import Page, normalise

# canonical id -> title patterns (matched against an upper-cased, whitespace-normalised line)
SECTIONS: dict[str, list[str]] = {
    "definitions": [r"DEFINITIONS AND ABBREVIATIONS"],
    "summary": [r"SUMMARY OF (THE )?(OFFER|ISSUE|DRAFT RED HERRING|RED HERRING)? ?(DOCUMENT|PROSPECTUS)",
                r"OFFER DOCUMENT SUMMARY", r"PROSPECTUS SUMMARY"],
    "risk_factors": [r"RISK FACTORS"],
    "the_offer": [r"THE (OFFER|ISSUE)$"],
    "summary_financials": [r"SUMMARY (OF )?(OUR )?(THE )?(RESTATED )?(CONSOLIDATED )?FINANCIAL (INFORMATION|STATEMENTS?)",
                           r"SUMMARY FINANCIAL INFORMATION"],
    "general_information": [r"GENERAL INFORMATION"],
    "capital_structure": [r"CAPITAL STRUCTURE"],
    "objects": [r"OBJECTS? OF THE (OFFER|ISSUE)"],
    "basis_price": [r"BASIS (FOR|OF) (THE )?(OFFER|ISSUE) PRICE"],
    "tax_benefits": [r"STATEMENT OF (POSSIBLE )?(SPECIAL )?TAX BENEFITS"],
    "industry": [r"INDUSTRY OVERVIEW"],
    "business": [r"OUR BUSINESS$", r"BUSINESS OVERVIEW"],
    "regulations": [r"KEY (INDUSTRY )?REGULATIONS AND POLICIES"],
    "history": [r"HISTORY AND (CERTAIN )?CORPORATE MATTERS"],
    "management": [r"OUR MANAGEMENT$"],
    "promoters": [r"OUR PROMOTERS? AND PROMOTER GROUP"],
    "group_companies": [r"(OUR )?GROUP COMPAN(Y|IES)"],
    "dividend": [r"DIVIDEND POLICY"],
    "restated_financials": [r"RESTATED (CONSOLIDATED |STANDALONE )?(SUMMARY )?FINANCIAL (INFORMATION|STATEMENTS)",
                            r"^FINANCIAL (INFORMATION|STATEMENTS)$", r"FINANCIAL INFORMATION OF THE COMPANY"],
    "other_financial": [r"OTHER FINANCIAL INFORMATION"],
    "capitalisation": [r"CAPITALI[SZ]ATION STATEMENT"],
    "mdna": [r"MANAGEMENT'?S DISCUSSION AND ANALYSIS"],
    "indebtedness": [r"FINANCIAL INDEBTEDNESS"],
    "litigation": [r"OUTSTANDING LITIGATION"],
    "approvals": [r"GOVERNMENT (AND OTHER )?APPROVALS"],
    "regulatory_disclosures": [r"OTHER REGULATORY AND STATUTORY DISCLOSURES"],
    "terms": [r"TERMS OF THE (OFFER|ISSUE)"],
    "offer_structure": [r"(OFFER|ISSUE) STRUCTURE"],
    "offer_procedure": [r"(OFFER|ISSUE) PROCEDURE"],
    "aoa": [r"MAIN PROVISIONS OF (THE )?ARTICLES"],
    "material_contracts": [r"MATERIAL CONTRACTS AND DOCUMENTS"],
    "declaration": [r"^DECLARATION"],
}
_RX = {sid: [re.compile(p) for p in pats] for sid, pats in SECTIONS.items()}


@dataclass
class SectionIndex:
    ranges: dict[str, tuple[int, int]]  # section id -> (first page, last page), PDF numbering, 1-based
    toc_pages: list[int]
    method: dict[str, str]  # section id -> "heading" | "toc"

    def pages(self, section: str) -> list[int]:
        r = self.ranges.get(section)
        return list(range(r[0], r[1] + 1)) if r else []

    def section_of(self, page: int) -> str | None:
        for sid, (a, b) in self.ranges.items():
            if a <= page <= b:
                return sid
        return None


def _is_heading_case(line: str) -> bool:
    """Section headings in SEBI-format RHPs are set in capitals; title-case lines are body text, table footers or
    defined terms ("Group Companies" in the definitions table), which caused false section starts."""
    letters = [c for c in line if c.isalpha()]
    return len(letters) >= 5 and sum(c.isupper() for c in letters) / len(letters) >= 0.85


def _match(line: str, require_caps: bool = True) -> str | None:
    raw = normalise(line).strip(" :.-–")
    if require_caps and not _is_heading_case(raw):
        return None
    s = raw.upper()
    s = re.sub(r"^SECTION [IVXL]+\s*[:\-–]?\s*", "", s)
    if len(s) < 6 or len(s) > 110:
        return None
    for sid, rxs in _RX.items():
        for rx in rxs:
            m = rx.search(s)
            # a heading starts with the title; trailing words are allowed only for long titles that wrap
            # ("MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF")
            if m and (m.start() == 0 or rx.pattern.startswith("^")) and (len(s) - m.end() <= 12 or m.end() >= 25):
                return sid
    return None


def _toc_pages(pages: list[Page]) -> list[int]:
    """Contents pages: early pages that name many section titles."""
    out = []
    for p in pages[:15]:
        hits = {sid for ln in p.lines for sid in [_match(re.sub(r"[\s.]*\d{1,4}$", "", ln))] if sid}
        if len(hits) >= 6:
            out.append(p.number)
    return out


def _heading_hits(pages: list[Page], skip: set[int]) -> dict[str, list[int]]:
    hits: dict[str, list[int]] = {}
    for p in pages:
        if p.number in skip:
            continue
        for ln in p.lines[:6]:
            sid = _match(ln)
            if sid:
                hits.setdefault(sid, []).append(p.number)
                break
    return hits


def _toc_map(pages: list[Page], toc: list[int]) -> dict[str, int]:
    folios = [(p.number, int(p.printed_folio)) for p in pages if p.printed_folio and p.printed_folio.isdigit()]
    if not toc or len(folios) < 10:
        return {}
    offs = [n - f for n, f in folios]
    off = max(set(offs), key=offs.count)
    if offs.count(off) < len(offs) // 2:
        return {}
    out: dict[str, int] = {}
    for n in toc:
        for ln in pages[n - 1].lines:
            m = re.search(r"^(.*?)[\s.]*?(\d{1,4})$", ln)
            if not m:
                continue
            sid = _match(m.group(1))
            if sid and sid not in out and 1 <= int(m.group(2)) + off <= len(pages):
                out[sid] = int(m.group(2)) + off
    return out


def build_index(pages: list[Page]) -> SectionIndex:
    toc = _toc_pages(pages)
    skip = set(toc) | {p.number for p in pages[:3]}
    hits = _heading_hits(pages, skip)
    tocmap = _toc_map(pages, toc)
    starts: dict[str, int] = {}
    method: dict[str, str] = {}
    for sid, ps in hits.items():
        # running headers give long runs; a lone mention elsewhere is weaker. Take the start of the longest run.
        runs, cur = [], [ps[0]]
        for a in ps[1:]:
            if a - cur[-1] <= 2:
                cur.append(a)
            else:
                runs.append(cur)
                cur = [a]
        runs.append(cur)
        best = max(runs, key=len)
        t = tocmap.get(sid)
        if t and len(best) < 2 and not any(abs(t - r[0]) <= 2 for r in runs):
            starts[sid], method[sid] = t, "toc"
        else:
            starts[sid], method[sid] = best[0], "heading"
    for sid, t in tocmap.items():
        if sid not in starts:
            starts[sid], method[sid] = t, "toc"
    order = sorted(starts.items(), key=lambda kv: kv[1])
    ranges: dict[str, tuple[int, int]] = {}
    for i, (sid, a) in enumerate(order):
        b = order[i + 1][1] - 1 if i + 1 < len(order) else len(pages)
        ranges[sid] = (a, max(a, b))
    return SectionIndex(ranges=ranges, toc_pages=toc, method=method)
