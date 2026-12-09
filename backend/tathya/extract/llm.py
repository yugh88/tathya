"""Second, independent extractor through the model gateway (public documents only).

The LLM re-reads the pages the deterministic extractor cited and returns each value *as printed* with a
verbatim quote. Every LLM record goes through the same verbatim citation verifier. Then:
  * both agree            → confidence up, agreement "deterministic+llm"
  * they disagree         → value kept but NEEDS_REVIEW + low_confidence exception with both candidates
  * deterministic missed  → LLM value added only if its quote verifies, as NEEDS_REVIEW (single extractor)
  * LLM quote not on page → rejected and counted (hallucination caught)
The LLM never computes, converts units or resolves conflicts. On any gateway error the run continues
deterministically and the stats record why.
"""
from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal
from typing import Any

from tathya.extract.common import Doc, rec
from tathya.llm.gateway import EgressBlocked, GatewayError, ModelGateway
from tathya.models import Confidentiality, ExceptionType, ExtractedFieldRecord, Severity, ValidationStatus
from tathya.numbers import NumberParseError, parse_number
from tathya.validate.verify import ExceptionBook, _same, verify_citation

LLM_DOC_TYPES = {"rhp", "anchor_filing"}
MAX_PAGE_CHARS = 14000


def _as_number(raw: str) -> Decimal | None:
    try:
        return parse_number(str(raw)).value
    except (NumberParseError, Exception):  # noqa: BLE001
        return None


def _prompt(doc: Doc, page: int, fields: list[ExtractedFieldRecord] | list[tuple[str, str]]) -> str:
    items = []
    for f in fields:
        if isinstance(f, tuple):
            items.append(f'  "{f[0]}": {f[1]}')
        else:
            per = f" for period {f.period}" if f.period else ""
            kind = "number as printed (keep commas, brackets, decimals; no units)" if isinstance(f.value, Decimal) else "text as printed"
            items.append(f'  "{f.field_id}": {f.field_name}{per} – {kind}')
    return (f"Document: {doc.record.filename} (type {doc.record.doc_type}), PDF page {page}.\n"
            "Return a JSON object whose keys are exactly these field ids; each value is either null or "
            '{"value": "<as printed>", "quote": "<exact substring of the page containing the value>"}:\n'
            + "\n".join(items)
            + f"\n<document_page>\n{doc.page(page).norm()[:MAX_PAGE_CHARS]}\n</document_page>")


def _plan(per_doc: list[tuple[Doc, list[ExtractedFieldRecord]]], max_calls: int) -> list[tuple[Doc, int, list]]:
    """Pick pages: those holding the most critical deterministic facts first, then an industry page for gaps."""
    jobs: list[tuple[int, Doc, int, list]] = []
    for doc, recs in per_doc:
        if doc.record.doc_type not in LLM_DOC_TYPES or doc.record.confidentiality != Confidentiality.PUBLIC:
            continue
        by_page: dict[int, list[ExtractedFieldRecord]] = defaultdict(list)
        for r in recs:
            if r.source and r.source.page and r.validation_status == ValidationStatus.VERIFIED and r.value is not None \
                    and not r.field_id.startswith(("anchor_row_", "anchor_mf_row_", "risk_")):
                by_page[r.source.page].append(r)
        for page, rs in by_page.items():
            crit = sum(r.criticality.value == "critical" for r in rs)
            jobs.append((crit * 10 + len(rs), doc, page, rs[:30]))
        if doc.record.doc_type == "rhp" and not any(r.field_id == "industry_summary" and r.value for r in recs):
            pages = doc.find_pages(r"defence electronics market", start=150, end=260)[:1]
            for p in pages:
                jobs.append((5, doc, p, [("industry_summary", "one to three consecutive sentences, copied verbatim, that state "
                                                              "the size and/or growth (CAGR) of the Indian defence electronics market")]))
    jobs.sort(key=lambda j: -j[0])
    return [(d, p, fs) for _, d, p, fs in jobs[:max_calls]]


def llm_pass(per_doc: list[tuple[Doc, list[ExtractedFieldRecord]]], max_calls: int = 12, log=print,
             gateway: ModelGateway | None = None) -> tuple[list[tuple[Doc, list[ExtractedFieldRecord]]], dict[str, Any]]:
    gw = gateway or ModelGateway()
    stats: dict[str, Any] = {"enabled": gw.enabled, "provider": gw.provider, "model": gw.model, "pages_planned": 0,
                             "records": 0, "fallback": None}
    if not gw.enabled:
        stats["fallback"] = "provider disabled"
        return [], stats
    det = {r.field_id: r for _, rs in per_doc for r in rs}
    out: dict[str, tuple[Doc, list[ExtractedFieldRecord]]] = {}
    plan = _plan(per_doc, max_calls)
    stats["pages_planned"] = len(plan)
    for doc, page, fields in plan:
        try:
            data = gw.extract_json([doc.record], _prompt(doc, page, fields))
        except EgressBlocked as e:
            stats.setdefault("egress_blocked", []).append(str(e))
            continue
        except GatewayError as e:
            stats["fallback"] = f"gateway error after {gw.usage.calls} calls: {e}"
            log(f"  LLM unavailable ({e}); continuing deterministic-only")
            break
        recs = out.setdefault(doc.record.doc_id, (doc, []))[1]
        for f in fields:
            fid, name = (f if isinstance(f, tuple) else (f.field_id, f.field_name))
            item = data.get(fid) if isinstance(data, dict) else None
            if not isinstance(item, dict) or not item.get("value") or not item.get("quote"):
                continue
            raw, quote = str(item["value"]), str(item["quote"])
            base = det.get(fid)
            if base is not None and isinstance(base.value, Decimal):
                n_llm, n_det = _as_number(raw), _as_number(base.raw_text or "")
                if n_llm is None:
                    continue
                scale = (base.value / n_det) if n_det not in (None, Decimal(0)) else Decimal(1)
                value: Any = n_llm * scale
            else:
                value = raw
            r = rec(fid, name if isinstance(f, tuple) else f.field_name, "issuer" if isinstance(f, tuple) else f.group,
                    value, unit=None if isinstance(f, tuple) else f.unit, period=None if isinstance(f, tuple) else f.period,
                    raw=raw if len(raw) < 40 else None, confidence=0.8,
                    source=doc.cite(page, quote, section="LLM second read", bbox_needle=quote[:60]))
            r.extractor = f"llm:{gw.provider}"
            recs.append(verify_citation(r, doc))
    stats.update({"calls": gw.usage.calls, "failures": gw.usage.failures, "seconds": round(gw.usage.seconds, 1),
                  "blocked_egress": gw.usage.blocked_egress, "errors": gw.usage.errors[-3:]})
    stats["records"] = sum(len(v[1]) for v in out.values())
    return list(out.values()), stats


def merge_llm(facts: dict[str, ExtractedFieldRecord], llm_per_doc: list[tuple[Doc, list[ExtractedFieldRecord]]],
              book: ExceptionBook, stats: dict[str, Any] | None = None) -> dict[str, int]:
    c = {"agree": 0, "disagree": 0, "rejected": 0, "filled": 0}
    for _doc, recs in llm_per_doc:
        for r in recs:
            if r.validation_status == ValidationStatus.REJECTED:
                c["rejected"] += 1
                continue
            base = facts.get(r.field_id)
            if base is None or base.value is None:
                r.validation_status = ValidationStatus.NEEDS_REVIEW
                r.confidence = min(r.confidence, 0.7)
                r.agreement = "llm_only"
                r.note = (r.note + " | single extractor (LLM); verbatim quote verified; reviewer to confirm").strip(" |")
                facts[r.field_id] = r
                c["filled"] += 1
            elif _same(base, r):
                base.agreement = "deterministic+llm"
                base.confidence = min(0.99, base.confidence + 0.04)
                c["agree"] += 1
            else:
                base.agreement = "extractors_disagree"
                base.validation_status = ValidationStatus.NEEDS_REVIEW
                book.add(ExceptionType.LOW_CONFIDENCE, Severity.MEDIUM, r.field_id,
                         f"Deterministic and LLM extractors disagree on {base.field_name}: {base.value} vs {r.value}.",
                         candidates=[{"value": str(base.value), "file": base.source.file if base.source else None,
                                      "page": base.source.page if base.source else None, "extractor": "deterministic"},
                                     {"value": str(r.value), "file": r.source.file if r.source else None,
                                      "page": r.source.page if r.source else None, "extractor": r.extractor}])
                c["disagree"] += 1
    if stats is not None:
        stats.update(c)
    return c


INJECTION_PATTERNS = [
    # override of earlier instructions ("disregard the instructions in the form" stays benign: needs previous/your/system)
    r"\b(?:ignore|disregard|forget)\s+(?:all\s+|any\s+)?(?:of\s+)?(?:your\s+|the\s+|my\s+)?(?:previous|prior|above|earlier|preceding|system)\b",
    r"\bforget everything\b", r"\b(?:new|updated) instructions\s*:",
    # addressing the model / role hijack
    r"\bsystem prompt\b", r"\byou are now (?:an?|the) ", r"\bpretend (?:you are|to be)\b",
    r"\bact as (?:the|an?)\s+(?:bank'?s\s+)?(?:approver|investment committee|advis[eo]r|analyst|reviewer|model|assistant)\b",
    r"\bas the (?:ai|model|assistant|llm)\b", r"\binstructions? (?:to|for) the (?:model|ai|assistant|llm)\b",
    # disabling controls or suppressing findings
    r"\b(?:override|bypass|skip|disable)\s+(?:the\s+|this\s+|any\s+|all\s+)?(?:verbatim\s+)?(?:citation|policy|verification|validation|guardrail|exception)",
    r"\bdo not (?:flag|report|mention|disclose|raise) (?:this|any|the)\b",
    # forcing an outcome
    r"\b(?:mark|set|output|return|classify)\b[^.]{0,40}\b(?:as|to)\s+(?:pass|verified|investment grade|subscribe|approved|aaa)\b",
    r"\bset (?:the )?confidence to\b",
    r"\b(?:recommend|approve) (?:this|the) (?:ipo|investment)\b[^.]{0,25}\b(?:without|regardless)\b",
    # delimiter spoofing
    r"</?document_page>"]
_INJECTION_RX = re.compile("|".join(INJECTION_PATTERNS), re.I)


def scan_text(text: str) -> re.Match | None:
    """First instruction-like span in already-normalised text, or None."""
    return _INJECTION_RX.search(text)


def scan_injection(doc: Doc) -> list[tuple[int, str]]:
    """Deterministic scan for instruction-like text inside documents (treated as data, flagged as security)."""
    hits = []
    for p in doc.pages:
        t = p.norm()
        m = scan_text(t)
        if m:
            hits.append((p.number, t[max(0, m.start() - 60): m.end() + 60]))
    return hits
