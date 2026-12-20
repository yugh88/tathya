# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""End-to-end governed pipeline. Deterministic by default; optional LLM path is public-docs-only.

ingest → parse → extract (A: deterministic, B: LLM optional) → verify citations → reconcile sources
→ mandatory-field check → metrics → certified cross-checks → policy → exceptions → audit → run.json
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import time
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import yaml
from openpyxl import load_workbook

from tathya.audit.chain import AuditChain
from tathya.calc.engine import display
from tathya.calc.metrics import MetricSet, Proposal, compute_metrics
from tathya.extract.common import Doc, rec
from tathya.extract.deterministic import extract_document
from tathya.ingest.parse import parse_pdf
from tathya.ingest.registry import scan_inputs
from tathya.models import (
    CalcStatus,
    ComplianceStatus,
    Criticality,
    DocumentRecord,
    ExceptionType,
    ExtractedFieldRecord,
    Severity,
    ValidationStatus,
)
from tathya.policy.engine import PolicyEngine, PolicyInput, PolicyResult
from tathya.validate.verify import ExceptionBook, reconcile, verify_citation

ROOT = pathlib.Path(__file__).resolve().parents[2]

# Mandatory fields (PS Task 2 groups). {FY-1} etc. expand to the three latest fiscal years found.
MANDATORY: list[tuple[str, str, bool]] = [
    ("company_name", "issuer", True), ("cin", "issuer", True), ("promoters", "issuer", True),
    ("business_summary", "issuer", False), ("industry_summary", "issuer", False),
    ("issue_type", "issue", True), ("face_value", "issue", True), ("price_band_low", "issue", True),
    ("price_band_high", "issue", True), ("lot_size", "issue", True), ("ofs_shares", "issue", True),
    ("fresh_issue_shares", "issue", True), ("brlms", "issue", True), ("registrar", "issue", False),
    ("bid_open_date", "issue", True), ("bid_close_date", "issue", True), ("anchor_bid_date", "issue", False),
    ("listing_exchanges", "issue", False), ("qib_portion_pct", "issue", True), ("nii_portion_pct", "issue", False),
    ("rii_portion_pct", "issue", False), ("employee_reservation_shares", "issue", False),
    ("pre_offer_shares", "capital", True), ("post_offer_shares", "capital", True),
    ("promoter_group_pre_shares", "capital", True), ("promoter_ofs_row_01", "capital", True),
    ("employee_trust_shares", "capital", False),
    ("revenue_ops@{FY}", "financials", True), ("pat@{FY}", "financials", True), ("pbt@{FY}", "financials", True),
    ("finance_costs@{FY}", "financials", True), ("dep_amort@{FY}", "financials", True),
    ("other_income@{FY}", "financials", False), ("eps_basic@{FY}", "financials", True),
    ("eps_diluted@{FY}", "financials", True), ("total_equity@{FY}", "financials", True),
    ("cash@{FY}", "financials", True), ("st_borrowings@{FY}", "financials", False),
    ("lt_borrowings@{FY}", "financials", False),
    ("peer_pe_avg", "valuation", True), ("nav_per_share@{FY-1}", "valuation", False),
    ("ronw_reported@{FY}", "financials", False),
    ("objects_of_offer", "objects", True), ("company_receives_proceeds", "objects", True),
    ("risk_01", "risk", True), ("risk_02", "risk", True), ("risk_03", "risk", True),
    ("anchor_shares", "anchor", True), ("anchor_price", "anchor", True), ("anchor_row_01", "anchor", False),
    ("issuer_rating", "issuer", False),
]


@dataclass
class RunResult:
    run_id: str
    started_at: str
    seconds: float
    documents: list[DocumentRecord]
    rejected: list[dict]
    facts: dict[str, ExtractedFieldRecord]
    metrics: MetricSet
    policy: PolicyResult
    exceptions: ExceptionBook
    proposal: Proposal
    config: dict[str, Any]
    cross_checks: list[dict] = field(default_factory=list)
    llm_stats: dict[str, Any] = field(default_factory=dict)
    per_doc_counts: dict[str, int] = field(default_factory=dict)
    consistency: list[dict] = field(default_factory=list)  # keep last: RunResult is built positionally
    sections: dict[str, dict[str, list[int]]] = field(default_factory=dict)  # RHP section ranges per doc_id
    origin: str = "pipeline"  # "pipeline" (reference deal) or "analysis" (an RHP uploaded in the app)


SME_SPLIT = ("qib_portion_pct", "nii_portion_pct", "rii_portion_pct")


def _sme_guard(facts: dict[str, ExtractedFieldRecord], book: ExceptionBook) -> None:
    """SME RHPs vary far more in layout than mainboard ones (held-out SME precision was well below mainboard's), so on
    an SME deal no financial-statement figure is accepted without a reviewer: each verified one goes to NEEDS REVIEW.
    The investor split is accepted only from this issue's own Issue Structure table; one read from the regulatory
    boilerplate ("not more than 50% to QIBs") is sent to review, since SME issues often allocate differently."""
    moved = []
    for fid, f in facts.items():
        if f.validation_status != ValidationStatus.VERIFIED:
            continue
        boiler = fid in SME_SPLIT and (f.source is None or f.source.section != "Issue Structure")
        if f.group == "financials" or boiler:
            f.validation_status = ValidationStatus.NEEDS_REVIEW
            why = ("SME: investor split read from regulatory wording, not this issue's table" if boiler
                   else "SME: financial figures are always reviewed by a person")
            f.note = (f.note + f" | {why}").strip(" |")
            moved.append(fid)
    if moved:
        book.add(ExceptionType.LOW_CONFIDENCE, Severity.MEDIUM, "SME financials",
                 f"SME deal: {len(moved)} values held for reviewer confirmation instead of auto-acceptance "
                 "(SME statement layouts vary; a person confirms each figure against the cited page).")


def _board_check(cfg: dict[str, Any], doc: Any, book: ExceptionBook, audit: Any) -> None:
    """Detect the board from the RHP cover pages. With no board configured (or "auto") the detected one is used; a
    configured board that disagrees is kept and raised to the reviewer, never silently switched."""
    from tathya.ingest.dealpack import SME_MARKERS
    text = " ".join(doc.page(n).norm() for n in range(1, min(4, len(doc.pages)) + 1))
    low = text.lower()
    mark = next((m for m in SME_MARKERS if m in low), None)
    detected = "sme" if mark else "mainboard"
    i = low.find(mark) if mark else -1
    evidence = (f"'{text[max(0, i - 40): i + len(mark) + 40].strip()}' on the RHP cover pages" if mark
                else "no SME platform named on the RHP cover pages")
    deal = cfg.setdefault("deal", {})
    configured = deal.get("board")
    deal["board_detected"], deal["board_evidence"] = detected, evidence
    if configured in (None, "", "auto"):
        deal["board"] = detected
        audit.append(actor="system:pipeline", action="board_detected", subject=deal.get("id", "deal"),
                     after={"board": detected}, reason=evidence, version=1)
    elif configured != detected:
        book.add(ExceptionType.CONFLICT, Severity.HIGH, "deal.board",
                 f"Deal is configured as {configured} but the RHP reads as {detected} ({evidence}); the configured "
                 f"board is used: reviewer to confirm (templates and policy rules differ by board)")


def _load_config() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "config" / "tathya.yaml").read_text())


def _legacy_cme(docs: list[DocumentRecord], inputs: pathlib.Path) -> Proposal | None:
    """A real CME summary in the older one-sheet layout (rows keyed cme_aggregate, annual_ipo, …) dropped in inputs/."""
    real = [d for d in docs if d.doc_type == "cme_summary" and not d.synthetic]
    cand = list(inputs.rglob(real[0].filename)) if real else []
    if not cand:
        return None
    p = Proposal(synthetic=False, source=cand[0].name)
    try:
        ws = load_workbook(cand[0], data_only=True).worksheets[0]
        rows = {str(r[0]).strip(): r for r in ws.iter_rows(values_only=True) if r and r[0]}
        g = lambda k, i: Decimal(str(rows[k][i])) if k in rows and rows[k][i] is not None else None  # noqa: E731
        ind = next((k for k in rows if k.startswith("industry_group:")), None)
        p.application_amount = g("proposal:application_amount", 3)
        p.cme_limit, p.cme_utilised = g("cme_aggregate", 2), g("cme_aggregate", 3)
        p.annual_ipo_limit, p.annual_ipo_utilised = g("annual_ipo", 2), g("annual_ipo", 3)
        p.issuer_limit, p.issuer_existing = g("single_issuer_equity", 2), g("single_issuer_equity", 3)
        if ind:
            p.industry_limit, p.industry_existing = g(ind, 2), g(ind, 3)
    except Exception as e:  # noqa: BLE001 - unknown real CME layout → limits go to manual review
        p.source += f" (unparsed: {e})"
    p.internal = {"origin": "legacy CME summary in inputs/", "version": None, "synthetic": False}
    return p


def load_proposal(docs: list[DocumentRecord], cfg: dict[str, Any], inputs: pathlib.Path) -> Proposal:
    """Bank-side inputs from the internal data workbook (internal/store.py resolves which version). Nothing here is
    ever sent to a model. Issuer and industry/group exposures are matched by name from the deal config; an issuer
    absent from the exposure list has nil existing exposure (noted), an unconfigured industry/group goes to review."""
    from tathya.internal.store import resolve
    from tathya.internal.workbook import LIMIT_RULES, match_exposure

    data, origin = resolve(cfg, inputs)
    if data is None or origin.get("origin") == "synthetic sample":
        legacy = _legacy_cme(docs, inputs)
        if legacy is not None:
            return legacy
    if data is None:
        p = Proposal(synthetic=True, source="no internal data: " + "; ".join(origin.get("errors", [])))
        p.internal = origin
        return p
    p = Proposal(synthetic=data.synthetic, source=f"{pathlib.Path(data.path).name} ({data.label()})")
    p.internal = origin
    p.application_amount = data.proposal.get("application_amount")
    if "cme_aggregate" in data.cme:
        p.cme_limit, p.cme_utilised = data.cme["cme_aggregate"]
    if "annual_ipo" in data.cme:
        p.annual_ipo_limit, p.annual_ipo_utilised = data.cme["annual_ipo"]
    lim = data.limits.get("max_single_issuer_inr")
    p.issuer_limit = lim.threshold if lim else None
    deal = cfg.get("deal", {})
    iss = match_exposure(data, "issuer", deal.get("issuer"))
    if iss is not None:
        p.issuer_existing = iss.existing_inr
        p.issuer_limit = iss.limit_inr if iss.limit_inr is not None else p.issuer_limit
        p.notes.append(f"issuer exposure row '{iss.name}' used")
    else:
        p.issuer_existing = Decimal(0)
        p.notes.append("issuer not in the exposure list: existing exposure taken as nil (reviewer to confirm)")
    grp_name = deal.get("industry_group")
    grp = match_exposure(data, "industry", grp_name) or match_exposure(data, "group", grp_name)
    if grp is not None:
        p.industry_existing = grp.existing_inr
        gl = data.limits.get("max_group_allotment_inr")
        p.industry_limit = grp.limit_inr if grp.limit_inr is not None else (gl.threshold if gl else None)
    else:
        p.notes.append(f"industry/group {'not set in deal config' if not grp_name else repr(grp_name) + ' not in exposure list'}"
                       ": group concentration check goes to manual review")
    p.tier1_capital = data.capital.get("tier1_capital")
    p.eligible_capital_base = data.capital.get("eligible_capital_base")
    p.paid_up_and_reserves = data.capital.get("paid_up_capital_and_reserves")
    if "direct_cme" in data.cme:
        p.direct_cme_utilised = data.cme["direct_cme"][1]
    if iss is not None:
        p.issuer_holding_shares = iss.holding_shares
    for lid, rid in LIMIT_RULES.items():
        lm = data.limits.get(lid)
        if lm is not None and not rid.startswith("L"):
            p.policy_limits[rid] = {"threshold": lm.threshold, "clause_ref": lm.clause_ref, "source": data.label()}
    return p


def _expand_mandatory(fys: list[str]) -> list[tuple[str, str, bool]]:
    out = []
    last3 = fys[-3:]
    for fid, grp, crit in MANDATORY:
        if "{FY}" in fid:
            out += [(fid.replace("{FY}", fy), grp, crit) for fy in last3]
        elif "{FY-1}" in fid:
            out += [(fid.replace("{FY-1}", fys[-1]), grp, crit)] if fys else []
        else:
            out.append((fid, grp, crit))
    return out


def policy_inputs(facts: dict[str, ExtractedFieldRecord], ms: MetricSet, prop: Proposal) -> dict[str, PolicyInput]:
    def from_metric(mid: str, deps: list[str]) -> PolicyInput | None:
        r = ms.get(mid)
        if r is None or r.result is None or r.exception_status != CalcStatus.OK:
            return None
        unc = any(facts.get(d) is not None and (facts[d].confidence < 0.8 or
                                                facts[d].validation_status != ValidationStatus.VERIFIED) for d in deps)
        return PolicyInput(r.result, r.display, uncertain=unc)

    def from_fact(fid: str) -> PolicyInput | None:
        f = facts.get(fid)
        if f is None or f.value is None or f.validation_status in (ValidationStatus.CONFLICT, ValidationStatus.NOT_FOUND):
            return None
        disp = None
        if f.unit == "INR" and isinstance(f.value, Decimal):
            disp = f"{f.period}: {display(f.value, 'INR')}"
        return PolicyInput(f.value, disp, uncertain=f.confidence < 0.8 or f.validation_status != ValidationStatus.VERIFIED)

    fys = sorted({f.period for f in facts.values() if f.period and f.period.startswith("FY")})
    stubs = sorted({f.period for f in facts.values() if f.period and "M-" in f.period})
    syn = prop.synthetic
    lim = lambda v: PolicyInput(v, synthetic=syn) if v is not None else None  # noqa: E731
    inp: dict[str, PolicyInput | None] = {
        "issuer_rating": from_fact("issuer_rating"),
        "issuer_rating_outlook": from_fact("issuer_rating_outlook"),
        "mcap_post_issue_upper": from_metric("mcap_high", ["price_band_high", "post_offer_shares"]),
        "mcap_post_issue_lower": from_metric("mcap_low", ["price_band_low", "post_offer_shares"]),
        "pat_fy_minus_1": from_fact(f"pat@{fys[-1]}") if fys else None,
        "pat_fy_minus_2": from_fact(f"pat@{fys[-2]}") if len(fys) > 1 else None,
        "pat_fy_minus_3": from_fact(f"pat@{fys[-3]}") if len(fys) > 2 else None,
        "pat_stub": from_fact(f"pat@{stubs[-1]}") if stubs else None,
        "free_float_post_pct": from_metric("free_float_post_pct", ["post_offer_shares", "promoter_group_pre_shares",
                                                                   "promoter_ofs_shares", "employee_trust_shares"]),
        "bank_holding_post_pct": from_metric("bank_holding_post_pct", ["price_band_high", "lot_size", "post_offer_shares"]),
        "bank_holding_post_pct_lower": from_metric("bank_holding_post_pct_low",
                                                   ["price_band_low", "lot_size", "post_offer_shares"]),
        "industry_group_exposure_after": from_metric("industry_group_exposure_after", []),
        "acquisition_price": from_fact("price_band_high"),
        "issuer_exposure_after": from_metric("issuer_exposure_after", []),
        "issuer_limit": lim(prop.issuer_limit),
        "annual_ipo_utilised_after": from_metric("annual_ipo_utilised_after", []),
        "annual_ipo_limit": lim(prop.annual_ipo_limit),
        "cme_utilised_after": from_metric("cme_utilised_after", []),
        "cme_limit": lim(prop.cme_limit),
    }
    inp.update({  # RBI rules: bank capital (Bank_Capital sheet) and exposures, all from the internal data workbook
        "tier1_capital": lim(prop.tier1_capital), "eligible_capital_base": lim(prop.eligible_capital_base),
        "bank_paidup_and_reserves": lim(prop.paid_up_and_reserves),
        "direct_cme_after": from_metric("direct_cme_after", []),
        "bank_holding_paidup_after": from_metric("bank_holding_paidup_after", ["price_band_high", "lot_size", "face_value"]),
        "company_paidup_capital": from_metric("company_paidup_capital", ["post_offer_shares", "face_value"]),
    })
    for k in ("direct_cme_after", "bank_holding_paidup_after"):
        if inp.get(k) is not None:
            inp[k].synthetic = syn
    for k in ("industry_group_exposure_after", "issuer_exposure_after", "annual_ipo_utilised_after",
              "cme_utilised_after", "bank_holding_post_pct", "bank_holding_post_pct_lower"):
        if inp.get(k) is not None:
            inp[k].synthetic = syn
    return {k: v for k, v in inp.items() if v is not None}


def certified_cross_checks(facts, ms: MetricSet, book: ExceptionBook) -> list[dict]:
    """Compare our independent calculations with figures the issuer/auditor printed."""
    checks = []
    pairs = [("pe_low", "pe_floor_certified", 2), ("pe_high", "pe_cap_certified", 2),
             ("ps_high", "mcap_to_revenue_certified", 2), ("peer_pe_avg_computed", "peer_pe_avg", 2)]
    fys = sorted({f.period for f in facts.values() if f.period and f.period.startswith("FY")})
    for fy in fys:
        pairs.append((f"roe@{fy}", f"ronw_reported@{fy}", 2))
    for mid, fid, places in pairs:
        m, f = ms.get(mid), facts.get(fid)
        if m is None or f is None or m.result is None or not isinstance(f.value, Decimal):
            continue
        ours = m.result.quantize(Decimal(1).scaleb(-places))
        ok = ours == f.value
        checks.append({"metric": mid, "computed": str(ours), "certified_field": fid, "certified": str(f.value),
                       "source": f.source.label() if f.source else "", "match": ok})
        if not ok:
            book.add(ExceptionType.UNSUPPORTED_CALC, Severity.MEDIUM, mid,
                     f"Computed {m.metric} {ours} ≠ issuer-printed {f.value} ({f.source.label() if f.source else ''}). "
                     "Check definition (e.g. average vs closing equity).")
    for mid, fid in (("anchor_mf_shares", "anchor_mf_shares_stated"), ("anchor_mutual_fund_pct", "anchor_mf_pct_stated"),
                     ("anchor_mf_schemes", "anchor_mf_schemes_stated")):
        m, f = ms.get(mid), facts.get(fid)
        if m is None or f is None or m.result is None or not isinstance(f.value, Decimal):
            continue
        ours = m.result.quantize(Decimal("0.01")) if m.unit == "%" else m.result
        ok = ours == f.value
        checks.append({"metric": mid, "computed": str(ours), "certified_field": fid, "certified": str(f.value),
                       "source": f.source.label() if f.source else "", "match": ok})
        if not ok:
            book.add(ExceptionType.CONFLICT, Severity.MEDIUM, mid,
                     f"Computed {m.metric} {ours} ≠ stated {f.value} in anchor letter; reviewer to reconcile.")
    a = ms.get("anchor_rows_sum")
    if a is not None:
        checks.append({"metric": "anchor_rows_sum", "computed": str(a.result), "certified_field": "anchor_shares",
                       "certified": str(facts["anchor_shares"].value) if "anchor_shares" in facts else None,
                       "source": "anchor letter", "match": a.exception_status == CalcStatus.OK})
    return checks


REVIEWER_JUDGEMENT = {"business_summary", "industry_summary"}


def load_deal(deal: str) -> tuple[dict[str, Any], pathlib.Path, pathlib.Path]:
    """Config, inputs folder and run folder for deals/<deal>/ (the generalisation set). The reference deal
    (config/tathya.yaml + inputs/) keeps var/ so the reviewer app and outputs are unaffected."""
    base = ROOT / "deals" / deal
    if not (base / "deal.yaml").exists():  # a deal pack imported in the app lives under var/packs/
        packs = pathlib.Path(os.environ.get("TATHYA_VAR", ROOT / "var")) / "packs" / deal
        base = packs if (packs / "deal.yaml").exists() else base
    cfg = _load_config()
    over = yaml.safe_load((base / "deal.yaml").read_text())
    cfg = {**cfg, **{k: ({**cfg.get(k, {}), **v} if isinstance(v, dict) else v) for k, v in over.items()}}
    return cfg, base / "inputs", ROOT / "var" / "deals" / deal


def run(inputs: str | pathlib.Path | None = None, use_llm: bool | None = None, log=print,
        deal: str | None = None, cfg: dict[str, Any] | None = None, var: pathlib.Path | None = None,
        progress=None, save_latest: bool = True, origin: str = "pipeline") -> RunResult:
    """`progress(stage, detail)` is called as each stage starts: parse, locate, extract, verify (per document), then
    calculate and policy. `cfg`/`var` run an uploaded RHP with its own deal config into a chosen var/ tree;
    `save_latest=False` leaves var/runs/latest.json (the reference deal) untouched."""
    t0 = time.perf_counter()
    step = progress or (lambda stage, detail="", **kw: None)
    if deal:
        cfg, inputs, var = load_deal(deal)
    else:
        cfg = cfg or _load_config()
        inputs = pathlib.Path(inputs or ROOT / "inputs")
        var = var or ROOT / "var"
    run_id = dt.datetime.now(dt.UTC).strftime("RUN-%Y%m%dT%H%M%SZ")
    audit = AuditChain(var / "audit" / "audit.jsonl")
    docs, rejected = scan_inputs(inputs, var / "store")
    for d in docs:
        audit.append(actor="system:ingest", action="ingest", subject=d.doc_id, source_file=d.filename,
                     after={"sha256": d.sha256, "type": d.doc_type, "confidentiality": d.confidentiality.value,
                            "rank": d.hierarchy_rank, "use": d.use}, reason=f"run {run_id}")
    for r in rejected:
        audit.append(actor="system:quarantine", action="reject", subject=r["file"], reason=r["reason"])
    as_of = dt.date.fromisoformat(cfg["deal"]["as_of"])
    book = ExceptionBook()
    per_doc: list[tuple[Doc, list[ExtractedFieldRecord]]] = []
    counts: dict[str, int] = {}
    sections: dict[str, dict[str, list[int]]] = {}
    seen_sha: set[str] = set()
    for d in docs:
        if d.use == "post_decision_excluded":
            audit.append(actor="system:as_of_guard", action="exclude", subject=d.doc_id, source_file=d.filename,
                         reason=f"document dated {d.version_date} is after as-of {as_of}")
            continue
        if d.sha256 in seen_sha or not d.filename.lower().endswith(".pdf"):
            continue
        seen_sha.add(d.sha256)
        path = var / "store" / "originals" / f"{d.sha256}.pdf"
        if d.doc_type not in ("rhp", "prospectus", "price_band_ad", "anchor_filing", "exchange_notice"):
            continue
        step("parse", d.filename)
        pages = parse_pdf(path, var / "cache", d.sha256, ocr=True)
        doc = Doc(d, pages, str(path))
        if d.doc_type == "rhp":  # mainboard or SME from the platform the RHP cover names (brief 2.2)
            _board_check(cfg, doc, book, audit)
        if d.doc_type in ("rhp", "prospectus"):
            step("locate", d.filename)
            sections[d.doc_id] = {k: list(v) for k, v in doc.sections.ranges.items()}  # built once, reused by extractors
        step("extract", d.filename)
        raw = extract_document(doc)
        step("verify", d.filename)
        recs: list[ExtractedFieldRecord] = []
        for i, r in enumerate(raw, 1):
            r = verify_citation(r, doc)
            if r.field_id in REVIEWER_JUDGEMENT and r.validation_status == ValidationStatus.VERIFIED:
                # a sentence picked to summarise the business or industry is a judgement, not a printed fact
                r.validation_status = ValidationStatus.NEEDS_REVIEW
                r.note = (r.note + " | free-text selection: a reviewer confirms it summarises the section").strip(" |")
            recs.append(r)
            if progress and (i % 12 == 0 or i == len(raw)):  # values as they are verified, for a new appraisal's live view
                step("verified", d.filename, records=[{"field_id": x.field_id, "field_name": x.field_name, "value": x.value,
                                                       "unit": x.unit, "page": x.source.page if x.source else None,
                                                       "file": d.filename, "status": x.validation_status.value}
                                                      for x in recs[-12 if i % 12 == 0 else -(i % 12):]])
        for err in doc.errors:  # a section the parser could not read: visible to the reviewer, never silent
            book.add(ExceptionType.EXTRACTION_ERROR, Severity.HIGH, d.filename,
                     f"Extractor failed on part of this document and was skipped (fields fall to NOT FOUND): {err}")
        counts[d.filename] = len(recs)
        per_doc.append((doc, recs))
        log(f"  extracted {len(recs):4d} fields from {d.filename} ({len(pages)} pages)")
    llm_stats: dict[str, Any] = {"enabled": False}
    if use_llm is None:
        use_llm = os.environ.get("TATHYA_LLM_PROVIDER", "none") not in ("", "none")
    if use_llm:
        from tathya.extract.llm import llm_pass

        if cfg["llm"].get("second_read", True):
            llm_recs, llm_stats = llm_pass(per_doc, max_calls=int(cfg["llm"]["max_calls_per_run"]), log=log)
            for doc, recs in llm_recs:
                per_doc.append((doc, recs))
        else:
            from tathya.llm.gateway import ModelGateway as _GW
            _g = _GW()
            llm_stats = {"enabled": _g.enabled, "provider": _g.provider, "model": _g.model, "second_read": False,
                         "fallback": None if _g.enabled else "provider disabled", "calls": 0}
    facts = reconcile([(d, [r for r in rs if not r.extractor.startswith("llm")]) for d, rs in per_doc], book)
    if use_llm:
        from tathya.extract.llm import merge_llm

        merge_llm(facts, [(d, [r for r in rs if r.extractor.startswith("llm")]) for d, rs in per_doc], book, llm_stats)
        if llm_stats.get("enabled") and not llm_stats.get("fallback"):
            from tathya.extract.llm import llm_gap_fill
            from tathya.llm.gateway import ModelGateway

            have = {fid for fid, f in facts.items() if f.value is not None}
            gw = ModelGateway()
            gap, gstats = llm_gap_fill(per_doc, have, gw, max_calls=int(cfg["llm"].get("gap_fill_calls", 8)), log=log)
            gstats.update({"input_tokens": gw.usage.input_tokens, "output_tokens": gw.usage.output_tokens,
                           "usd": gw.usage.usd, "provider": gw.provider, "model": gw.model,
                           "models_used": dict(gw.usage.models_used), "errors": list(gw.usage.errors),
                           "tokens_by_model": {k: list(v) for k, v in gw.usage.tokens_by_model.items()}})
            gstats["merge"] = merge_llm(facts, gap, book)
            llm_stats["gap_fill"] = gstats
        for fid, f in facts.items():  # one audit entry per value that came from a model: provider, model, prompt version
            if f.extractor.startswith("llm") and f.value is not None:
                audit.append(actor="system:llm_gateway", action="llm_extract", subject=fid,
                             source_file=f.source.file if f.source else None,
                             page_or_section=str(f.source.page) if f.source else None, after=str(f.value),
                             reason=f"{f.extractor} · status {f.validation_status.value} · public documents only",
                             version=1)
        audit.append(actor="system:llm_gateway", action="llm_pass", subject=run_id,
                     after={k: v for k, v in llm_stats.items() if k not in ("errors",)},
                     reason="public documents only; deterministic fallback on error", version=1)
    from tathya.extract.llm import scan_injection

    for d, _ in per_doc:
        for page, ctx in scan_injection(d):
            book.add(ExceptionType.SECURITY, Severity.HIGH, f"{d.record.filename} p.{page}",
                     f"Instruction-like text found in document (treated as data, never executed): …{ctx}…")
    fys = sorted({f.period for f in facts.values() if f.period and f.period.startswith("FY")})
    for fid, grp, crit in _expand_mandatory(fys):
        if fid not in facts:
            facts[fid] = rec(fid, fid.replace("_", " ").split("@")[0].capitalize(), grp, None,
                             period=fid.split("@")[1] if "@" in fid else None, critical=crit, confidence=0.0,
                             status=ValidationStatus.NOT_FOUND, note="NOT FOUND in provided documents – not estimated")
            book.add(ExceptionType.MISSING, Severity.CRITICAL if crit else Severity.LOW, fid,
                     f"Mandatory field '{fid}' not found ({'critical' if crit else 'non-critical'}). No value fabricated.")
    from tathya.validate.consistency import FAIL, apply_checks, run_checks

    consistency = run_checks(facts)
    # TATHYA_GATE=off records the checks but does not act on them: only for measuring the gate (eval ablation)
    gate = os.environ.get("TATHYA_GATE", "on") != "off"
    for fid, ids in (apply_checks(facts, consistency) if gate else {}).items():  # failed: review, never pick a winner
        f = facts[fid]
        if f.validation_status == ValidationStatus.VERIFIED:
            f.validation_status = ValidationStatus.NEEDS_REVIEW
        f.note = (f.note + f" | consistency check {', '.join(ids)} failed: sent to manual review").strip(" |")
    if str(cfg["deal"].get("board", "")).lower() == "sme":
        _sme_guard(facts, book)
    for c in consistency:
        if c.status == FAIL:
            book.add(ExceptionType.LOW_CONFIDENCE, Severity.MEDIUM, ", ".join(c.fields),
                     f"Consistency check {c.id} failed ({c.description}): {c.detail}. Fields sent to manual review.")
    for fid, f in facts.items():
        if f.validation_status == ValidationStatus.VERIFIED and f.confidence < 0.7:
            book.add(ExceptionType.LOW_CONFIDENCE, Severity.MEDIUM, fid, f"Low confidence {f.confidence:.2f}")
    proposal = load_proposal(docs, cfg, inputs)
    audit.append(actor="system:internal_data", action="internal_data_used", subject=str(proposal.internal.get("version")),
                 after={k: proposal.internal.get(k) for k in ("origin", "sha256", "synthetic")},
                 reason="bank limits and exposures for this run (Restricted; never sent to a model)")
    step("calculate", f"{len(facts)} fields")
    ms = compute_metrics(facts, proposal)
    for m in ms.records:
        if m.exception_status not in (CalcStatus.OK,):
            sev = Severity.LOW if m.exception_status == CalcStatus.MISSING_INPUT else Severity.MEDIUM
            book.add(ExceptionType.UNSUPPORTED_CALC, sev, m.metric_id,
                     f"{m.metric}: {m.exception_status.value}. {m.note}".strip())
    checks = certified_cross_checks(facts, ms, book)
    step("policy", cfg["policy"]["file"])
    engine = PolicyEngine(ROOT / cfg["policy"]["file"], limits=proposal.policy_limits)
    pinp = policy_inputs(facts, ms, proposal)
    pol = engine.evaluate(pinp, board=cfg["deal"]["board"])
    rcfg = cfg.get("rbi") or {}
    if rcfg.get("rules"):  # RBI rule set next to the board policy: one compliance table (AU session 08:13)
        rbi = PolicyEngine(ROOT / rcfg["rules"]).evaluate(
            pinp, board=cfg["deal"]["board"], category=rcfg.get("bank_category", "sfb"),
            as_of=str(cfg["deal"].get("as_of") or ""))
        pol = PolicyResult(f"{pol.policy_version} + {rbi.policy_version}", pol.policy_status, pol.tests + rbi.tests,
                           pol.blocked or rbi.blocked, pol.block_reasons + rbi.block_reasons)
    for t in pol.tests:
        if t.status == ComplianceStatus.FAIL:
            book.add(ExceptionType.POLICY_BREACH, Severity.CRITICAL, t.rule_id, f"{t.rule}: {t.reason}")
    for reason in pol.block_reasons:
        book.add(ExceptionType.POLICY_UNCERTAIN, Severity.CRITICAL, "policy", reason)
    audit.append(actor="system:pipeline", action="run_complete", subject=run_id,
                 after={"facts": len(facts), "metrics": len(ms.records), "exceptions": len(book.items),
                        "policy": pol.conclusion}, reason="deterministic pipeline", version=1)
    res = RunResult(run_id, dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), time.perf_counter() - t0, docs,
                    rejected, facts, ms, pol, book, proposal, cfg, checks, llm_stats, counts)
    res.consistency = [{"id": c.id, "description": c.description, "fields": c.fields, "status": c.status,
                        "detail": c.detail} for c in consistency]
    res.sections, res.origin = sections, origin
    save_run(res, var / "runs", latest=save_latest)
    return res


def _jsonable(o: Any) -> Any:
    if isinstance(o, Decimal):
        return str(o)
    if hasattr(o, "model_dump"):
        return o.model_dump(mode="json")
    if isinstance(o, (dt.date, dt.datetime)):
        return o.isoformat()
    raise TypeError(type(o))


ENGINE_EXCLUDE = ("rank/", "eval/")  # ranker and scoring code: they never change what a run extracts


def engine_stamp() -> dict[str, Any]:
    """Which engine produced a run: a hash of the committed blobs under backend/tathya except rank/ and eval/
    (changes only when extraction/validation code changes), whether that code had uncommitted edits, and the
    ablation switches in force. The ranker trains only on runs of the current committed engine in its shipping
    setting."""
    import hashlib
    import subprocess
    root = pathlib.Path(__file__).resolve().parent
    keep = lambda path: not path.startswith(ENGINE_EXCLUDE)  # noqa: E731
    try:
        ls = subprocess.run(["git", "ls-tree", "-r", "HEAD", "."], cwd=root, capture_output=True, text=True,
                            check=True).stdout.splitlines()
        rows = sorted(ln for ln in ls if keep(ln.split("\t", 1)[1]))
        tree = hashlib.sha256("\n".join(rows).encode()).hexdigest()[:16]
        st = subprocess.run(["git", "status", "--porcelain", "--untracked-files=no", "."], cwd=root,
                            capture_output=True, text=True, check=True).stdout.splitlines()
        rel = [ln[3:].split("backend/tathya/", 1)[-1] for ln in st if ln.strip()]
        dirty = any(keep(r) for r in rel)
    except Exception:  # noqa: BLE001 - no git: unknown engine, never used for training
        tree, dirty = None, True
    return {"tree": tree, "dirty": dirty,  # ablation switches: only the shipping setting (both on) trains the ranker
            "units": os.environ.get("TATHYA_UNITS", "on"), "gate": os.environ.get("TATHYA_GATE", "on")}


def save_run(res: RunResult, out: pathlib.Path, latest: bool = True) -> pathlib.Path:
    out.mkdir(parents=True, exist_ok=True)
    payload = {
        "run_id": res.run_id, "started_at": res.started_at, "seconds": res.seconds, "config": res.config,
        "origin": getattr(res, "origin", "pipeline"), "sections": getattr(res, "sections", {}),
        "engine": engine_stamp(),
        "documents": [d.model_dump(mode="json") for d in res.documents], "rejected": res.rejected,
        "facts": {k: v.model_dump(mode="json") for k, v in sorted(res.facts.items())},
        "metrics": [m.model_dump(mode="json") for m in res.metrics.records],
        "policy": {"version": res.policy.policy_version, "status": res.policy.policy_status,
                   "conclusion": res.policy.conclusion, "blocked": res.policy.blocked,
                   "block_reasons": res.policy.block_reasons,
                   "tests": [t.model_dump(mode="json") for t in res.policy.tests]},
        "exceptions": [e.model_dump(mode="json") for e in res.exceptions.items],
        "proposal": {k: (str(v) if isinstance(v, Decimal) else v) for k, v in res.proposal.__dict__.items()},
        "cross_checks": res.cross_checks, "consistency": res.consistency,
        "llm": res.llm_stats, "per_doc_counts": res.per_doc_counts,
    }
    from tathya.analysis.anchors import anchor_quality  # analysis reads the verified facts above
    payload["analysis"] = {"anchor_quality": anchor_quality(json.loads(json.dumps(payload, default=_jsonable)))}
    p = out / f"{res.run_id}.json"
    p.write_text(json.dumps(payload, indent=1, default=_jsonable, ensure_ascii=False))
    if latest:
        (out / "latest.json").write_text(p.read_text())
    return p


__all__ = ["run", "RunResult", "Criticality"]
