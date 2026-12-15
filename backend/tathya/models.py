# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Typed records that mirror the UC2 'Output object' table exactly.

ExtractedFieldRecord, CalculatedMetricRecord, ComplianceTestRecord, ICNoteSection, AuditEvent
(+ ExceptionRecord and SourceRef which they reference).
"""
from __future__ import annotations

import datetime as dt
from decimal import Decimal
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


def utcnow() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class Confidentiality(StrEnum):
    PUBLIC = "Public"
    INTERNAL = "Internal"
    CONFIDENTIAL = "Confidential"
    RESTRICTED = "Restricted"


class DocumentRecord(BaseModel):
    """Task 1: one per ingested file. Originals are immutable (WORM store)."""

    doc_id: str
    filename: str
    doc_type: str
    version_date: dt.date | None = None
    source_owner: str
    confidentiality: Confidentiality
    sha256: str
    ingested_at: dt.datetime = Field(default_factory=utcnow)
    retrieved_at: dt.datetime | None = None  # for market snapshots
    url: str | None = None
    pages: int | None = None
    hierarchy_rank: int = 9
    synthetic: bool = False
    use: str = "primary"  # primary | secondary | integrity_check | post_decision_excluded ...
    note: str = ""


class SourceRef(BaseModel):
    doc_id: str
    file: str
    page: int | None = None  # 1-based PDF page index
    printed_page: str | None = None  # folio printed on the page, if any
    section: str | None = None
    bbox: tuple[float, float, float, float] | None = None
    snippet: str = ""  # verbatim text from the cited page

    def label(self) -> str:
        p = f"p.{self.page}" if self.page else ""
        if self.printed_page:
            p += f" (folio {self.printed_page})"
        return f"{self.file} {p}".strip()


class ValidationStatus(StrEnum):
    VERIFIED = "verified"  # verbatim match on cited page (+ agreement where available)
    NEEDS_REVIEW = "needs_review"
    CONFLICT = "conflict"
    NOT_FOUND = "not_found"
    REJECTED = "rejected"  # citation failed verbatim check
    CORRECTED = "corrected"  # human correction with reason
    NOT_APPLICABLE = "not_applicable"


class Criticality(StrEnum):
    CRITICAL = "critical"
    NON_CRITICAL = "non_critical"


class ExtractedFieldRecord(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    field_id: str
    field_name: str
    group: str
    value: Decimal | str | None
    raw_text: str | None = None
    unit: str | None = None
    period: str | None = None
    source: SourceRef | None = None
    confidence: float = 0.0
    validation_status: ValidationStatus = ValidationStatus.NEEDS_REVIEW
    criticality: Criticality = Criticality.NON_CRITICAL
    extractor: str = "deterministic"  # deterministic | llm:<model> | human:<user>
    agreement: str | None = None  # agree | disagree | single_source
    version: int = 1
    note: str = ""
    # statement amounts: the unit declaration as printed above the table (code scales by it), the unit the model
    # reported seeing (model-extracted values only) and the verifier's unit check ("pass" / "fail: <reason>")
    unit_declared: str | None = None
    unit_seen: str | None = None
    unit_check: str | None = None


class MetricInput(BaseModel):
    name: str
    field_id: str | None = None
    value: Decimal
    unit: str
    period: str | None = None
    source: SourceRef | None = None


class CalcStatus(StrEnum):
    OK = "ok"
    DIV_BY_ZERO = "division_by_zero"
    NEGATIVE_DENOMINATOR = "negative_denominator"
    NON_COMPARABLE_PERIOD = "non_comparable_period"
    MISSING_INPUT = "missing_input"
    UNIT_MISMATCH = "unit_mismatch"
    NOT_MEANINGFUL = "not_meaningful"


class CalculatedMetricRecord(BaseModel):
    metric_id: str
    metric: str
    result: Decimal | None
    display: str
    formula: str
    inputs: list[MetricInput]
    period: str | None
    unit: str
    exception_status: CalcStatus = CalcStatus.OK
    note: str = ""


class ComplianceStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    CONDITIONAL = "CONDITIONAL"
    MANUAL_REVIEW = "MANUAL_REVIEW"


class ComplianceTestRecord(BaseModel):
    rule_id: str
    rule: str
    policy_clause: str
    policy_version: str
    threshold: str
    actual: str
    status: ComplianceStatus
    reason: str
    inputs: dict[str, Any] = Field(default_factory=dict)
    utilisation: Decimal | None = None  # fraction of limit used, for limit rules
    headroom: Decimal | None = None  # remaining amount, in limit unit
    synthetic_inputs: bool = False
    reviewer_note: str = ""
    regime: str = "board_policy"      # board_policy | rbi
    source_url: str | None = None     # where the rule text was read (RBI rules)
    verification: str | None = None   # RBI rules: verified | discrepancy | unverified


class ExceptionType(StrEnum):
    MISSING = "missing_field"
    CONFLICT = "conflicting_values"
    STALE = "stale_market_data"
    UNSUPPORTED_CALC = "unsupported_calculation"
    LOW_CONFIDENCE = "low_confidence"
    POLICY_BREACH = "policy_breach"
    POLICY_UNCERTAIN = "policy_uncertain"
    SECURITY = "security"
    CITATION_REJECTED = "citation_rejected"
    EXTRACTION_ERROR = "extraction_error"


class Severity(StrEnum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"


class ExceptionRecord(BaseModel):
    exc_id: str
    type: ExceptionType
    severity: Severity
    subject: str  # field_id / metric_id / rule_id
    message: str
    candidates: list[dict[str, Any]] = Field(default_factory=list)
    status: str = "open"  # open | resolved | accepted_risk
    resolution: dict[str, Any] | None = None  # value, rationale, source, reviewer, timestamp


class ReviewerStatus(StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    CHANGES_REQUESTED = "changes_requested"


class ICNoteSection(BaseModel):
    section_id: str
    section_name: str
    verified_facts: list[str] = Field(default_factory=list)  # field_ids
    calculated_facts: list[str] = Field(default_factory=list)  # metric_ids
    narrative: str = ""  # AI-generated or template narrative, labelled in output
    narrative_origin: str = "template"  # template | llm:<model> | human
    sources: list[SourceRef] = Field(default_factory=list)
    reviewer_status: ReviewerStatus = ReviewerStatus.DRAFT
    populated: bool = False
    human_only: bool = False  # recommendation fields


class AuditEvent(BaseModel):
    seq: int
    actor: str  # user id or "system:<component>"
    action: str
    timestamp: dt.datetime = Field(default_factory=utcnow)
    subject: str | None = None
    source_file: str | None = None
    page_or_section: str | None = None
    before: Any = None
    after: Any = None
    reason: str | None = None
    version: int = 1
    prev_hash: str = ""
    hash: str = ""
