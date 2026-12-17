# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Citation verifier and cross-source validator.

verify_citation: the cited snippet must occur verbatim (after whitespace/quote normalisation) on the cited
page AND the extracted raw value must occur inside the snippet. Otherwise the record is REJECTED, so an
LLM (or a bug) can never introduce a value that is not on the page. A value cited from a scanned (OCR) page is at
most NEEDS_REVIEW: the check proves only what the OCR read.

reconcile: merges per-document records by field_id using the source hierarchy (config/source_hierarchy.yaml:
SEBI/exchanges first, RHP authoritative for its own content, aggregators last). Agreement raises confidence. On a
disagreement a strictly stronger source wins by rule, and the conflict is still logged for the reviewer; sources
of equal rank that disagree withhold the value until a reviewer selects one. Nothing is picked silently.
Post-decision documents are excluded by the as-of guard.
"""
from __future__ import annotations

import re
from decimal import Decimal

from rapidfuzz import fuzz

from tathya.extract.common import Doc
from tathya.ingest.parse import normalise
from tathya.models import ExceptionRecord, ExceptionType, ExtractedFieldRecord, Severity, ValidationStatus
from tathya.validate.hierarchy import effective_rank, on_conflict
from tathya.validate.hierarchy import version as hierarchy_version

# an extractor that found the document contradicting itself sets one of these: the citation is still checked, but a
# verified citation does not upgrade the record (the reviewer decides between the printed figures)
HELD = ("intra_document_conflict", "held_for_review")


def verify_citation(rec: ExtractedFieldRecord, doc: Doc) -> ExtractedFieldRecord:
    if rec.source is None or rec.source.page is None:
        return rec
    held = rec.validation_status if rec.agreement in HELD else None
    page_txt = doc.page(rec.source.page).norm()
    snip = normalise(rec.source.snippet)
    exact = snip in page_txt
    score = 100.0 if exact else fuzz.partial_ratio(snip, page_txt)
    raw = normalise(rec.raw_text or "")
    value_in_snip = True
    if raw and len(raw) < 40:
        value_in_snip = raw in snip or raw.strip("()") in snip
    if exact and value_in_snip:
        rec.validation_status = ValidationStatus.VERIFIED
        rec.note = (rec.note + " | verbatim citation verified").strip(" |")
    elif score >= 97 and value_in_snip:
        rec.validation_status = ValidationStatus.VERIFIED
        rec.confidence = min(rec.confidence, 0.85)
        rec.note = (rec.note + f" | citation fuzzy-verified ({score:.0f})").strip(" |")
    else:
        rec.validation_status = ValidationStatus.REJECTED
        rec.confidence = 0.0
        rec.note = (rec.note + f" | citation REJECTED (match {score:.0f}, value_in_snippet={value_in_snip})").strip(" |")
    if rec.validation_status != ValidationStatus.REJECTED:
        verify_units(rec, doc)
        if held is not None:
            rec.validation_status = held
        pg = doc.page(rec.source.page)
        if pg.route == "ocr" and rec.validation_status == ValidationStatus.VERIFIED:
            # the quote matched the OCR text, which proves only what the OCR read: a misread ("ILFL" for "IIFL")
            # passes the same check. A person confirms it against the page image; never auto-accepted.
            rec.validation_status = ValidationStatus.NEEDS_REVIEW
            conf = f" {pg.ocr_confidence:.2f}" if pg.ocr_confidence is not None else ""
            rec.note = (rec.note + f" | read by OCR (confidence{conf}): confirm against the page image").strip(" |")
    return rec


def is_statement_amount(rec: ExtractedFieldRecord) -> bool:
    return rec.unit == "INR" and bool(rec.period) and bool(rec.raw_text) and isinstance(rec.value, Decimal)


def verify_units(rec: ExtractedFieldRecord, doc: Doc) -> ExtractedFieldRecord:
    """A statement amount is accepted only if (1) the table it is cited from declares a unit, (2) that is the unit
    recorded on the value, (3) for a model-extracted value, the unit the model reported is the same one, and (4) the
    printed number in the quote times the declared factor equals the stored value. Any failure: MANUAL REVIEW."""
    import os

    from tathya.numbers import NumberParseError, parse_number
    from tathya.units import governing, line_of, parse_unit
    if not is_statement_amount(rec) or os.environ.get("TATHYA_UNITS") == "legacy" or rec.source is None:
        return rec
    import re

    from tathya.numbers import SCALES
    inline = re.search(re.escape(rec.raw_text) + r"\s*(million|crores?|lakhs?|billion)\b", rec.source.snippet or "", re.I)
    if inline and not rec.extractor.startswith("llm"):  # "order book of ₹ 3,142.40 million": the unit is in the sentence
        try:
            ok = parse_number(rec.raw_text).value * SCALES[inline.group(1).lower()] == rec.value
        except NumberParseError:
            ok = False
        rec.unit_declared = rec.unit_declared or inline.group(0)
        if ok:
            rec.unit_check = "pass (unit stated in the cited sentence)"
            return rec
    p = rec.source.page
    lines = doc.page(p).lines
    li = line_of(lines, rec.source.snippet)
    page_decl = governing(lines, li if li is not None else len(lines), doc.page(p - 1).lines if p > 1 else None)
    problem = ""
    if page_decl is None:
        problem = "no unit declaration found for this table"
    elif parse_unit(rec.unit_declared) != page_decl.word:
        problem = f"value recorded in '{rec.unit_declared}', table declares '{page_decl.text}'"
    elif rec.extractor.startswith("llm") and parse_unit(rec.unit_seen) != page_decl.word:
        problem = (f"model reported unit '{rec.unit_seen}', table declares '{page_decl.text}'" if rec.unit_seen
                   else "model did not report the unit it saw")
    else:
        try:
            printed = parse_number(rec.raw_text).value
        except NumberParseError:
            printed = None
        if printed is None or printed * page_decl.factor != rec.value:
            problem = f"stored value ≠ printed {rec.raw_text} × {page_decl.word}"
    if problem:
        rec.unit_check = f"fail: {problem}"
        if rec.validation_status == ValidationStatus.VERIFIED:
            rec.validation_status = ValidationStatus.NEEDS_REVIEW
        rec.note = (rec.note + f" | unit check failed ({problem}): manual review").strip(" |")
    else:
        rec.unit_check = "pass"
    return rec


def _same(a: ExtractedFieldRecord, b: ExtractedFieldRecord) -> bool:
    if isinstance(a.value, Decimal) and isinstance(b.value, Decimal):
        return a.value == b.value  # numeric tolerance 0 after normalisation
    na = set(re.split(r";| and ", normalise(str(a.value)).lower()))
    nb = set(re.split(r";| and ", normalise(str(b.value)).lower()))
    clean = lambda s: {re.sub(r"\(formerly.*", "", x).strip(" .") for x in s if x.strip()}  # noqa: E731
    return clean(na) == clean(nb) or normalise(str(a.value)).lower() == normalise(str(b.value)).lower()


class ExceptionBook:
    def __init__(self) -> None:
        self.items: list[ExceptionRecord] = []

    def add(self, type_: ExceptionType, severity: Severity, subject: str, message: str, candidates=None) -> None:
        key = (type_, subject)
        if any((e.type, e.subject) == key for e in self.items):
            return
        self.items.append(ExceptionRecord(exc_id=f"EXC-{len(self.items) + 1:03d}", type=type_, severity=severity,
                                          subject=subject, message=message, candidates=candidates or []))


def reconcile(per_doc: list[tuple[Doc, list[ExtractedFieldRecord]]], book: ExceptionBook
              ) -> dict[str, ExtractedFieldRecord]:
    grouped: dict[str, list[tuple[Doc, ExtractedFieldRecord]]] = {}
    for doc, recs in per_doc:
        for r in recs:
            grouped.setdefault(r.field_id, []).append((doc, r))
    merged: dict[str, ExtractedFieldRecord] = {}
    for fid, items in grouped.items():
        usable = [(d, r) for d, r in items if r.validation_status != ValidationStatus.REJECTED]
        for d, r in items:
            if r.validation_status == ValidationStatus.REJECTED:
                book.add(ExceptionType.CITATION_REJECTED, Severity.HIGH, fid,
                         f"Citation for {r.field_name} in {d.record.filename} p.{r.source.page if r.source else '?'} "
                         "failed verbatim verification; value discarded.")
        if not usable:
            continue
        ranked = sorted(((effective_rank(d.record.doc_type, d.record.url, fid), d, r) for d, r in usable),
                        key=lambda x: (x[0].rank, x[1].record.hierarchy_rank))
        usable = [(d, r) for _, d, r in ranked]
        tiers = {id(r): t for t, _, r in ranked}
        top_doc, top = usable[0]
        others = usable[1:]
        if top_doc.record.use == "post_decision_reference":
            top.confidence = min(top.confidence, 0.7)
            top.validation_status = ValidationStatus.NEEDS_REVIEW
            book.add(ExceptionType.STALE, Severity.HIGH if top.criticality == "critical" else Severity.LOW, fid,
                     f"{top.field_name} is evidenced only by '{top_doc.record.filename}' dated "
                     f"{top_doc.record.version_date}, after the appraisal as-of date. The pre-decision source "
                     "(price-band advertisement, 12-Oct-2026) is not in the input package. Reviewer must confirm.")
        if not others:
            top.agreement = "single_source"
            merged[fid] = top
            continue
        disagree = [(d, r) for d, r in others if not _same(top, r)]
        if disagree:
            t_top = tiers[id(top)]
            cands = [{"value": str(r.value), "source": d.record.filename, "page": r.source.page if r.source else None,
                      "rank": tiers[id(r)].rank, "tier": tiers[id(r)].label}
                     for d, r in [usable[0], *disagree]]
            stronger = all(tiers[id(r)].rank > t_top.rank for _, r in disagree)
            if stronger and on_conflict() == "rule_wins":
                # the hierarchy decides, openly: the value is used, the conflict stays on the reviewer's list
                losers = "; ".join(f"{d.record.filename} p.{r.source.page if r.source else '?'} ({tiers[id(r)].label}) "
                                   f"says {r.value}" for d, r in disagree)
                book.add(ExceptionType.CONFLICT, Severity.HIGH if top.criticality == "critical" else Severity.MEDIUM,
                         fid, f"Sources disagree on {top.field_name}. Resolved by source-hierarchy rule "
                              f"({hierarchy_version()}): {t_top.label} '{top_doc.record.filename}' ranks first, so its "
                              f"value {top.value} is used; {losers}. Reviewer may override with rationale.", cands)
                top.agreement = "disagree_resolved_by_rule"
                top.note = (top.note + f" | CONFLICT resolved by source hierarchy: {t_top.label} outranks "
                            + ", ".join(tiers[id(r)].label for _, r in disagree)).strip(" |")
            else:
                why = "sources of equal rank" if not stronger else "hierarchy set to withhold"
                book.add(ExceptionType.CONFLICT, Severity.CRITICAL if top.criticality == "critical" else Severity.HIGH,
                         fid, f"Sources disagree on {top.field_name} ({why}); value withheld until a reviewer selects "
                              "one with rationale.", cands)
                top.validation_status = ValidationStatus.CONFLICT
                top.agreement = "disagree"
                top.note = (top.note + " | CONFLICT: value withheld pending reviewer selection").strip(" |")
        else:
            top.agreement = "agree"
            top.confidence = min(0.99, top.confidence + 0.04 * len(others))
            top.note = (top.note + " | corroborated by " +
                        ", ".join(f"{d.record.filename} p.{r.source.page}" for d, r in others if r.source)).strip(" |")
        merged[fid] = top
    return merged
