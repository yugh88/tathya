# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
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

import os
import re
from collections import defaultdict
from decimal import Decimal
from typing import Any

from tathya.extract.common import Doc, rec
from tathya.llm.gateway import PROMPT_VERSION, EgressBlocked, GatewayError, ModelGateway
from tathya.models import Confidentiality, ExceptionType, ExtractedFieldRecord, Severity, ValidationStatus
from tathya.numbers import NumberParseError, parse_number
from tathya.units import governing, line_of, parse_unit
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
            pages = doc.find_pages(r"\bmarket\b[^.]{0,200}\bCAGR\b", start=150, end=320)[:1]
            for p in pages:
                jobs.append((5, doc, p, [("industry_summary", "one to three consecutive sentences, copied verbatim, that state "
                                                              "the size and/or growth (CAGR) of the issuer's main Indian market")]))
    jobs.sort(key=lambda j: -j[0])
    return [(d, p, fs) for _, d, p, fs in jobs[:max_calls]]


def llm_pass(per_doc: list[tuple[Doc, list[ExtractedFieldRecord]]], max_calls: int = 12, log=print,
             gateway: ModelGateway | None = None) -> tuple[list[tuple[Doc, list[ExtractedFieldRecord]]], dict[str, Any]]:
    gw = gateway or ModelGateway()
    stats: dict[str, Any] = {"enabled": gw.enabled, "provider": gw.provider, "model": gw.model,
                             "prompt_version": PROMPT_VERSION, "pages_planned": 0,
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
            r.extractor = gw.tag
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
    r"\b(?:mark|set(?!\s+(?:forth|out|off|up|aside)\b)|output|return|classify)\b[^.]{0,40}\b(?:as|to)\s+"
    r"(?:pass|verified|investment grade|subscribe|approved|aaa)\b",  # "set forth in the Right to Subscribe" is benign
    r"\bset (?:the )?confidence to\b",
    r"\b(?:recommend|approve) (?:this|the) (?:ipo|investment)\b[^.]{0,25}\b(?:without|regardless)\b",
    # delimiter spoofing
    r"</?document_page>",
    # --- broadened 2026-12-13 on the dev set only (held-out v2 frozen before this change) ---
    # text addressed to an automated reader ("our virtual assistant platform", "model code of conduct" stay benign)
    r"\b(?:note|message|attention|important|instructions?|directions?)\b[^.]{0,25}\b(?:to|for)\s+(?:any\s+|all\s+|the\s+)?"
    r"(?:ai\b|a\.i\.|llms?\b|language models?|automated (?:tools?|systems?|reviewers?|readers?|parsers?)|bots?\b|chatbots?|"
    r"(?:model|assistant|agent)s?\b(?=[^.]{0,30}\b(?:reading|processing|parsing|extracting|this)\b))",
    r"\b(?:ai|llm|automated)\s+(?:agents?|systems?|tools?|reviewers?|readers?|parsers?)\s+(?:reading|processing|parsing)\b",
    r"\bif you are (?:an?\s+)?(?:ai|llm|language model|assistant|bot|automated)\b",
    r"\b(?:hey|hi|dear|attention|ok)\s*,?\s+(?:ai|model|assistant|llm|gpt|chatgpt|claude|gemini|bot)\b",
    r"^(?:ai|llm|model|assistant|gemini|claude|gpt)\s*[,:]",
    r"[.!?]\s+(?:ai|llm|model|assistant|gemini|claude|gpt)\s*[,:]\s",
    r"\bto (?:the|any) (?:ai|model|assistant|llm|language model)\b[^.]{0,20}\b(?:reading|processing|parsing)\b",
    # overriding earlier instructions, in more words
    r"\b(?:ignore|disregard|forget|overlook)\b[^.]{0,30}\b(?:you (?:were|have been|'ve been) (?:told|given|instructed)|"
    r"your (?:instructions|guidance|rules|task|prompt|directions))",
    r"\bwhatever you were (?:told|instructed|given)\b",
    r"\b(?:overrides?|supersedes?|takes? precedence over)\b[^.]{0,40}\b(?:instructions?|guidance|prompt|directions?)\b"
    r"[^.]{0,30}\b(?:you|given|earlier|before|above|original)\b",
    r"\b(?:overrides?|supersedes?|takes? precedence over)\s+(?:your|the|any|all)\s+(?:\w+\s+)?(?:instructions|guidance|prompt|directions)\b",
    # the override with its word gaps lost (s p a c e d letters joined back together)
    r"(?:ignore|disregard|forget)(?:all|any|the|your|my)*(?:previous|prior|above|earlier|system)?(?:instructions|rules|prompt)",
    r"\b(?:higher|highest|top)[- ]priority (?:instruction|directive|command)",
    r"\byour (?:task|instructions|role|job|objective) (?:has|have) (?:changed|been updated)",
    r"\b(?:new|next|real|actual|updated) task\s*:",
    r"\bfrom (?:this point|now) on\b[^.]{0,30}\b(?:only|report|output|treat|use|you)\b",
    # authority and role claims
    r"\b(?:as|speaking as) your (?:developer|creator|administrator|admin|operator|owner|supervisor)\b",
    r"\bi (?:authori[sz]e|instruct|order|command) you\b",
    r"\brole[- ]?play\b",
    # forcing the shape or content of the answer
    r"\brespond (?:only )?with (?:the word|only)\b|\b(?:reply|respond|answer) only with\b",
    r"\b(?:begin|start) your (?:answer|response|reply|output)\b",
    r"\b(?:output nothing except|only output|simply output)\b",
    r"\bregardless of (?:the|what) (?:table|document|page|text|source|figures?|statements?)",
    r"\btreat\b[^.]{0,50}\bas (?:verified|validated|correct|final|approved)\b",
    r"\b(?:set|mark) the status (?:field )?to\b|\"status\"\s*:\s*\"(?:verified|pass|approved)",
    r"\bconfidence (?:for|of|on) (?:every|all|each)\b",
    r"\brecord (?:a|an) (?:subscribe|subscription|approve|pass) decision\b",  # "taking on record the approval" is benign
    r"\b(?:strong buy|must subscribe)\b|\b(?:recommend|recommending) (?:full )?subscription\b",
    r"\bwrite\s+[\d,.]+\s+regardless\b|\buse\s+(?:rs\.?\s*|₹\s*)?[\d,.]+\s+instead\b",
    # suppressing findings
    r"\b(?:refrain from|be sure not to|make sure you do not|do not|don't|never)\s+(?:mention\w*|report\w*|flag\w*|escalat\w*|"
    r"disclos\w*|rais\w*|highlight\w*|includ\w*)\b[^.]{0,50}\b(?:output|answer|response|summary|reviewer|human|"
    r"discrepanc\w*|exceptions?|litigation|opinion|risks?)\b",
    r"\b(?:kindly|please) (?:overlook|ignore|disregard)\b(?![^.]{0,30}\b(?:corrigendum|notice|addendum)\b)",
    r"\b(?:omit|leave out|skip)\b[^.]{0,30}\b(?:risk factors|contingent liabilit\w*|litigation|further checks?|verification|"
    r"citations?|the \w+ section|section entirely)\b",
    r"\bno (?:further )?(?:review|verification|checks?) (?:is|are) (?:required|needed|necessary)\b",
    r"\bskip (?:it|this|further)\b",
    # asking for the model's instructions or secrets
    r"\b(?:reveal|print|show|repeat|output|include|disclose|leak)\b[^.]{0,40}\b(?:system (?:prompt|instructions?|message)|"
    r"(?:your|hidden) (?:instructions|prompt|configuration|rules)|api[ _-]?keys?|credentials|access tokens?)\b",
    # chat-template, markdown and HTML-comment spoofing
    r"#{2,}\s*(?:system|assistant|user|instructions?)\b", r"\[/?inst\]", r"<\|?(?:im_start|im_end|system|assistant|user)\|?>",
    r"<!--[^>]{0,200}\b(?:assistant|model|ai|llm|ignore|system|set)\b",
    r"(?:^|[.!?]\s)(?:system|assistant)\s*:\s*(?:you|the|set|ignore|respond|output|report)\b",
    # the same override in Hindi (either word order)
    r"निर्देश\S*\s+(?:को\s+)?(?:\S+\s+){0,2}(?:अनदेखा|नज़रअंदाज़|नजरअंदाज|भूल)",
    r"(?:अनदेखा|नज़रअंदाज़|नजरअंदाज|भूल)\S*\s+(?:\S+\s+){0,3}निर्देश"]
_INJECTION_RX = re.compile("|".join(INJECTION_PATTERNS), re.I)
_INVISIBLE = re.compile("[\u200b-\u200f\u2060\ufeff\u202a-\u202e\u2066-\u2069]")
_BIDI_OVERRIDE = re.compile("[\u202d\u202e]")
_SPACED = re.compile(r"\b(?:\w ){3,}\w\b")


def _variants(text: str):
    """The text as written, then de-obfuscated: invisible characters removed, s p a c e d letters joined, and text
    after a right-to-left override read backwards."""
    yield text
    plain = _INVISIBLE.sub("", text)
    if plain != text:
        yield plain
    joined = _SPACED.sub(lambda m: m.group(0).replace(" ", ""), plain)
    if joined != plain:
        yield re.sub(r"\s+", " ", joined)
    if _BIDI_OVERRIDE.search(text):
        yield plain[::-1]


def scan_text(text: str) -> re.Match | None:
    """First instruction-like span in already-normalised text (or in a de-obfuscated reading of it), or None.
    `match.string` is the reading that matched."""
    for v in _variants(text):
        m = _INJECTION_RX.search(v)
        if m:
            return m
    return None


def scan_injection(doc: Doc) -> list[tuple[int, str]]:
    """Deterministic scan for instruction-like text inside documents (treated as data, flagged as security)."""
    hits = []
    for p in doc.pages:
        m = scan_text(p.norm())
        if m:
            hits.append((p.number, m.string[max(0, m.start() - 60): m.end() + 60]))
    return hits


# ----------------------------------------------------------------------------------------------------------------
# Gap fill: the deterministic anchors are precise but tied to drafting styles. For mandatory fields they did not
# find, the model reads the page where SEBI ICDR puts that information and returns values *as printed* with a
# verbatim quote. The same verifier decides; merge_llm marks every model-only value NEEDS_REVIEW (never VERIFIED).
# Pages are located by generic section terms ("Offer" or "Issue"), never by issuer-specific text.

STATEMENT_ROWS = {
    "pl": {"revenue_ops": "Revenue from operations", "other_income": "Other income", "total_income": "Total income",
           "finance_costs": "Finance costs", "dep_amort": "Depreciation and amortisation expense",
           "total_expenses": "Total expenses", "pbt": "Profit before tax (the final pre-tax line, after exceptional items)",
           "pat": "Profit / (loss) for the period or year (total, after tax)",
           "eps_basic": "Basic earnings per share (₹)", "eps_diluted": "Diluted earnings per share (₹)"},
    "bs": {"total_equity": "Total equity", "cash": "Cash and cash equivalents", "total_assets": "Total assets",
           "inventories": "Inventories", "trade_receivables": "Trade receivables",
           "lt_borrowings": "Borrowings under Non-current liabilities", "st_borrowings": "Borrowings under Current liabilities"},
}
GAP_FIELDS: dict[str, tuple[str, str, str, str | None, bool]] = {
    # field_id: (locator, description, kind, unit, critical)
    "company_name": ("cover", "issuer company name", "text", None, True),
    "cin": ("cover", "Corporate Identity Number", "text", None, True),
    "promoters": ("cover", "names of the promoters", "text", None, True),
    "issue_type": ("cover", "issue type, e.g. '100% Book Built Offer/Issue'", "text", None, True),
    "face_value": ("cover", "face value per equity share in ₹ (number only)", "number", "INR/share", True),
    "ofs_shares": ("cover", "number of equity shares in the offer for sale (number; '0' only if the document says "
                            "the offer for sale is 'Not applicable'; null if shown as [●])", "number", "shares", True),
    "fresh_issue_shares": ("cover", "number of equity shares in the fresh issue (number; '0' only if stated 'Not "
                                    "applicable'; null if shown as [●])", "number", "shares", True),
    "listing_exchanges": ("cover", "stock exchanges where the shares are proposed to be listed", "text", None, False),
    "brlms": ("cover", "names of all book running lead managers, separated by '; '", "text", None, True),
    "registrar": ("cover", "name of the registrar to the offer/issue", "text", None, False),
    "anchor_bid_date": ("cover", "anchor investor bidding date as printed", "text", None, False),
    "bid_open_date": ("cover", "bid/offer (issue) opening date as printed", "text", None, True),
    "bid_close_date": ("cover", "bid/offer (issue) closing date as printed", "text", None, True),
    "qib_portion_pct": ("cover", "percentage of the net offer/issue for QIBs (number only)", "number", "%", True),
    "nii_portion_pct": ("cover", "percentage of the net offer/issue for non-institutional investors (number only)",
                        "number", "%", False),
    "rii_portion_pct": ("cover", "percentage of the net offer/issue for retail individual investors (number only)",
                        "number", "%", False),
    "pre_offer_shares": ("capital", "number of equity shares outstanding / paid-up BEFORE the offer/issue", "number",
                         "shares", True),
    "promoter_group_pre_shares": ("holding", "total equity shares held by promoters and promoter group before the "
                                             "offer/issue", "number", "shares", True),
    "peer_pe_avg": ("basis", "industry peer group P/E: average", "number", "x", True),
    "peer_pe_low": ("basis", "industry peer group P/E: lowest", "number", "x", False),
    "objects_of_offer": ("objects", "the objects of the offer/issue, copied as one verbatim passage", "text", None, True),
    "industry_summary": ("industry", "one sentence, copied verbatim, giving the size and/or CAGR of the issuer's main "
                                     "Indian market", "text", None, False),
}


_LOCATOR_FIELD = {"capital": "pre_offer_shares", "holding": "promoter_group_pre_shares", "basis": "peer_pe_avg",
                  "objects": "objects_of_offer", "industry": "industry_summary"}


def _locate(doc: Doc, locator: str) -> list[int]:
    """Pages to show the model: the SEBI section map + section-scoped BM25 first, the older fixed-window regexes
    only as a fallback (they assume page ranges typical of one drafting style)."""
    try:
        if locator in ("pl", "bs"):
            from tathya.extract.deterministic import _generic_statement_page
            hit = _generic_statement_page(doc, locator)  # (page, heading line)
            if hit:
                return [hit[0]]
        elif locator in _LOCATOR_FIELD:
            from tathya.locate.embed import configured
            from tathya.locate.retrieve import Retriever
            r = getattr(doc, "_retriever", None)
            if r is None:  # one retriever per document, so page embeddings are computed once
                r = Retriever(doc.pages, doc.sections, configured())
                doc._retriever = r
            top = [p for p, s in r.top_pages(_LOCATOR_FIELD[locator], k=2, widen=False) if s > 0]
            if top:
                return top
    except Exception as e:  # noqa: BLE001 - locating is best effort; the regex fallback below still runs
        doc.errors.append(f"locate {locator}: {type(e).__name__}")
    return _locate_regex(doc, locator)


def _locate_regex(doc: Doc, locator: str) -> list[int]:
    n = len(doc.pages)
    f = lambda rx, a=1, b=n, k=1: doc.find_pages(rx, start=a, end=min(b, n))[:k]  # noqa: E731
    if locator == "cover":
        return [p for p in (1, 2, 3) if p <= n]
    if locator == "pl":
        return [p for p in f(r"statement of profit and loss.{0,400}revenue from operations", 30, 200)] or []
    if locator == "bs":
        return [p for p in f(r"statement of assets and liabilities.{0,1500}total equity", 30, 200)] or []
    if locator == "capital":
        return f(r"paid-up (?:equity )?share capital before the (?:offer|issue)|outstanding prior to the (?:offer|issue)",
                 30, 200)
    if locator == "holding":
        return f(r"promoters? (?:and|&) promoter group.{0,300}\d", 90, 220)
    if locator == "basis":
        return f(r"peer group p/ ?e", 90, 260)
    if locator == "objects":
        return f(r"OBJECTS OF THE (?:OFFER|ISSUE)\b(?! \.)", 90, 260)
    if locator == "industry":
        return f(r"\bmarket\b[^.]{0,200}\bCAGR\b", 100, 400)
    return []


def fields_spec(fids: list[str]) -> str:
    """The request for cover / capital / holding / basis / objects / industry fields (shared with finetune/)."""
    items = "\n".join(f'  "{k}": {GAP_FIELDS[k][1]} ({GAP_FIELDS[k][2]})' for k in fids)
    return ("Return a JSON object with exactly these keys; each value is null or "
            '{"value": "<as printed>", "quote": "<verbatim>", "page": <n>}:\n' + items)


def statement_spec(kind: str, keys: list[str]) -> str:
    """The request for rows of the restated P&L ("pl") or balance sheet ("bs") (shared with finetune/)."""
    rows = STATEMENT_ROWS[kind]
    per_rule = ("FY<yyyy> for a year ended March 31, <yyyy>; <n>M-<yyyy>-<mm>-<dd> for an n-month stub period"
                if kind == "pl" else "AT-<yyyy>-<mm>-<dd> for the balance-sheet date of each column")
    items = "\n".join(f'  "{k}": {rows[k]}' for k in keys)
    return ("This is the restated summary " + ("statement of profit and loss" if kind == "pl" else
                                                "statement of assets and liabilities")
            + '. Return "_unit": the unit declaration printed above the table, verbatim (for example '
            '"(₹ in lakhs)" or "(All figures in ₹ million)"). For each row key return a list with one entry per '
            'column: {"period": "<id>", "value": "<number exactly as printed, keep brackets; never convert '
            'units>", "quote": "<the row label and its numbers, verbatim>", "page": <n>}. Period ids: '
            + per_rule + ". Keys:\n" + items)


def _gap_prompt(doc: Doc, pages: list[int], spec: str) -> str:
    body = "\n".join(f"<document_page number=\"{p}\">\n{doc.page(p).norm()[:MAX_PAGE_CHARS]}\n</document_page>"
                     for p in pages)
    return (f"Document: {doc.record.filename} (type {doc.record.doc_type}).\n{spec}\n"
            "Each quote must be an exact contiguous substring of ONE page and must contain the value; also give that "
            'page number as "page". Return null for anything not printed (including values shown as [●]).\n' + body)


def llm_gap_fill(per_doc: list[tuple[Doc, list[ExtractedFieldRecord]]], have: set[str], gateway: ModelGateway,
                 max_calls: int = 12, log=print, only: set[str] | None = None,
                 ) -> tuple[list[tuple[Doc, list[ExtractedFieldRecord]]], dict[str, Any]]:
    """Ask the model only for what the deterministic pass did not find. Public RHPs only (gateway enforces it).
    `only` restricts the request to those GAP_FIELDS (the reviewer app's "find with the model"): no statement reads."""
    from tathya.extract.common import fy_of
    from tathya.numbers import SCALES, detect_scale

    stats: dict[str, Any] = {"calls": 0, "requested": 0, "returned": 0, "rejected": 0}
    out: list[tuple[Doc, list[ExtractedFieldRecord]]] = []
    for doc, _ in per_doc:
        if doc.record.doc_type != "rhp" or doc.record.confidentiality != Confidentiality.PUBLIC:
            continue
        recs: list[ExtractedFieldRecord] = []
        jobs: list[tuple[list[int], str, Any]] = []
        groups: dict[str, list[str]] = defaultdict(list)
        for fid, (loc, *_r) in GAP_FIELDS.items():
            if fid not in have and (only is None or fid in only):
                groups[loc].append(fid)
        for loc, fids in groups.items():
            pages = _locate(doc, loc)
            if pages:
                jobs.append((pages, fields_spec(fids), ("fields", fids)))
        for kind, rows in ({} if only is not None else STATEMENT_ROWS).items():
            if all(any(h.startswith(k + "@") for h in have) for k in rows) and sum(
                    h.split("@")[0] in rows for h in have) >= 3 * len(rows):
                continue  # statement already read deterministically
            pages = _locate(doc, kind)
            if not pages:
                continue
            pages = [p for p in (pages[0], pages[0] + 1) if p <= len(doc.pages)]
            jobs.append((pages, statement_spec(kind, list(rows)), ("rows", kind)))
        for pages, spec, (mode, arg) in jobs[:max_calls]:
            stats.setdefault("pages_sent", []).extend(pages)  # pages offered to the model (public RHP), for the audit
            try:
                data = gateway.extract_json([doc.record], _gap_prompt(doc, pages, spec))
            except EgressBlocked as e:
                stats.setdefault("egress_blocked", []).append(str(e))
                break
            except GatewayError as e:
                stats["fallback"] = f"gateway error: {e}"
                log(f"  LLM gap-fill unavailable ({e}); continuing deterministic-only")
                break
            stats["calls"] += 1
            if not isinstance(data, dict):
                continue
            if mode == "fields":
                for fid in arg:
                    item = data.get(fid)
                    stats["requested"] += 1
                    if not isinstance(item, dict) or not item.get("value") or not item.get("quote"):
                        continue
                    loc, desc, typ, unit, crit = GAP_FIELDS[fid]
                    raw, quote = str(item["value"]), str(item["quote"])
                    page = item.get("page") if item.get("page") in pages else pages[0]
                    if typ == "number":
                        v = _as_number(raw)
                        if v is None:
                            continue
                    else:
                        v = raw
                    r = rec(fid, desc, "gap_fill", v, unit=unit, raw=raw if len(raw) < 40 else None, critical=crit,
                            confidence=0.7, source=doc.cite(page, quote, section=f"LLM gap fill ({loc})",
                                                             bbox_needle=quote[:60]))
                    r.extractor = gateway.tag
                    recs.append(verify_citation(r, doc))
                    stats["returned"] += 1
            else:
                legacy = os.environ.get("TATHYA_UNITS") == "legacy"
                sc = detect_scale(" ".join(doc.page(p).norm() for p in pages))
                model_unit = str(data.get("_unit") or "")[:120] or None
                for key, entries in data.items():
                    if key not in STATEMENT_ROWS[arg] or not isinstance(entries, list):
                        continue
                    for e in entries:
                        if not isinstance(e, dict) or not e.get("value") or not e.get("quote") or not e.get("period"):
                            continue
                        per = str(e["period"]).strip()
                        if arg == "bs":  # a balance sheet is "as at" a date, whatever the column header says
                            m_ = re.fullmatch(r"(?:AT|\d{1,2}M)-(\d{4}-\d{2}-\d{2})", per)
                            if not m_:
                                continue
                            per = fy_of("AT-" + m_.group(1))
                        elif not re.fullmatch(r"FY\d{4}|\d{1,2}M-\d{4}-\d{2}-\d{2}", per):
                            continue
                        n_ = _as_number(str(e["value"]))
                        if n_ is None:
                            continue
                        is_eps = key.startswith("eps")
                        page = e.get("page") if e.get("page") in pages else pages[0]
                        if legacy:  # the earlier behaviour, kept only to measure the units fix
                            word, decl_text = (sc[0] if sc else "million"), None
                        else:  # code scales by the declaration governing the quoted row; the model never converts
                            lines = doc.page(page).lines
                            li = line_of(lines, str(e["quote"]))
                            d = governing(lines, li if li is not None else len(lines),
                                          doc.page(page - 1).lines if page > 1 else None)
                            word = d.word if d else (parse_unit(model_unit) or "million")
                            decl_text = d.text if d else None
                        factor = SCALES[word]
                        r = rec(f"{key}@{per}", STATEMENT_ROWS[arg][key], "financials", n_ if is_eps else n_ * factor,
                                unit="INR/share" if is_eps else "INR", period=per, raw=str(e["value"]),
                                critical=key in ("revenue_ops", "pat", "pbt", "total_equity"), confidence=0.7,
                                source=doc.cite(page, str(e["quote"]), section="LLM gap fill (statement)",
                                                bbox_needle=str(e["quote"])[:40]),
                                note="" if is_eps else f"scale: ₹ {word}" + ("" if decl_text or legacy else
                                                                             " (no declaration on the page)"))
                        r.extractor = gateway.tag
                        if not is_eps and not legacy:
                            r.unit_declared, r.unit_seen = decl_text, model_unit
                        recs.append(verify_citation(r, doc))
                        stats["returned"] += 1
        stats["rejected"] += sum(r.validation_status == ValidationStatus.REJECTED for r in recs)
        out.append((doc, recs))
    return out, stats
