# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Internal data workbook: AU's board-approved policy limits and its capital-market-exposure position.

"Marrying data of external and internal data … is the most tedious part" (AU Treasury, 14-Dec, 13:11). This is the
internal half, in one Excel template AU fills from its own systems:

  Meta            template id/version, data version, as-of date, confidentiality (Internal | Restricted), owners
  Policy_Limits   limit_id, description, threshold, unit, clause_ref, applies_to   → overrides policy YAML thresholds
  CME_Position    key, description, limit_inr, utilised_inr                        → CME aggregate, annual IPO book
  Exposures       type (issuer | group | industry), name, limit_inr, existing_inr, holding_shares, note
  Proposal        key, value_inr, note                                             → proposed application (human)

Every sheet is an Excel Table (tbl_*) with plain headers and no merged cells, so Copilot in Excel and a validator read
it the same way. The contents are Restricted: never sent to any model, visible only to authorised roles. Swapping in
AU's real file needs no code change: upload it in the app (or put it in inputs/internal/) and it becomes the current
version. Until then the SYNTHETIC sample (inputs/synthetic/internal_data_SYNTHETIC.xlsx) is used and labelled.
"""
from __future__ import annotations

import datetime as dt
import pathlib
import re
from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from typing import Any

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.worksheet.table import Table, TableStyleInfo

TEMPLATE_ID = "TATHYA-INTERNAL-DATA"
TEMPLATE_VERSION = "1"
ROOT = pathlib.Path(__file__).resolve().parents[3]

SHEETS: dict[str, list[str]] = {
    "Meta": ["key", "value"],
    "Policy_Limits": ["limit_id", "description", "threshold", "unit", "clause_ref", "applies_to"],
    "CME_Position": ["key", "description", "limit_inr", "utilised_inr"],
    "Exposures": ["type", "name", "limit_inr", "existing_inr", "holding_shares", "note"],
    "Proposal": ["key", "value_inr", "note"],
}
OPTIONAL_SHEETS: dict[str, list[str]] = {  # read when present; RBI checks go to manual review without them
    "Bank_Capital": ["key", "value_inr", "note"],
}
CAPITAL_KEYS = {"tier1_capital", "eligible_capital_base", "paid_up_capital_and_reserves"}
META_KEYS = ["template_id", "template_version", "data_version", "as_of_date", "confidentiality", "prepared_by",
             "approved_by", "source_document", "synthetic"]
# policy rule ← limit_id. A limit in the workbook replaces the YAML threshold for that rule, with its clause reference.
LIMIT_RULES = {"min_issuer_rating": "R1_RATING", "min_mcap_inr": "R2_MCAP", "min_free_float_pct": "R4_FREE_FLOAT",
               "max_bank_holding_pct": "R5_BANK_HOLDING", "max_group_allotment_inr": "R6_GROUP_CONC",
               "stop_loss_pct": "R7_STOP_LOSS", "max_single_issuer_inr": "L1_ISSUER_LIMIT"}
UNITS = {"INR", "%", "rating"}
CME_KEYS = {"cme_aggregate", "annual_ipo"}
CME_OPTIONAL = {"direct_cme"}  # direct investment in equity etc. (RBI ceiling); its own limit may be left blank
EXPOSURE_TYPES = {"issuer", "group", "industry"}


class InternalDataError(ValueError):
    pass


@dataclass
class Limit:
    limit_id: str
    description: str
    threshold: Decimal | str
    unit: str
    clause_ref: str
    applies_to: str


@dataclass
class Exposure:
    type: str
    name: str
    limit_inr: Decimal | None
    existing_inr: Decimal
    holding_shares: Decimal | None
    note: str


@dataclass
class InternalData:
    path: str
    sha256: str
    meta: dict[str, str]
    limits: dict[str, Limit] = field(default_factory=dict)
    cme: dict[str, tuple[Decimal, Decimal]] = field(default_factory=dict)   # key → (limit, utilised)
    exposures: list[Exposure] = field(default_factory=list)
    proposal: dict[str, Decimal] = field(default_factory=dict)
    capital: dict[str, Decimal] = field(default_factory=dict)              # Bank_Capital: Tier 1, ECB, paid-up+reserves

    @property
    def synthetic(self) -> bool:
        return str(self.meta.get("synthetic", "")).strip().upper() in ("TRUE", "YES", "1") or \
            "SYNTHETIC" in pathlib.Path(self.path).name.upper()

    @property
    def version(self) -> str:
        return str(self.meta.get("data_version") or "unversioned")

    @property
    def confidentiality(self) -> str:
        return str(self.meta.get("confidentiality") or "Restricted")

    def label(self) -> str:
        return f"internal data {self.version}" + (" (SYNTHETIC)" if self.synthetic else "")


@dataclass
class ValidationReport:
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors


def _dec(v: Any) -> Decimal | None:
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    if isinstance(v, bool):
        raise InvalidOperation
    s = str(v).strip().replace(",", "").replace("₹", "")
    return Decimal(s)


def _rows(ws) -> tuple[list[str], list[tuple]]:
    rows = [r for r in ws.iter_rows(values_only=True)]
    if not rows:
        return [], []
    head = [str(c).strip() if c is not None else "" for c in rows[0]]
    body = [r for r in rows[1:] if any(c is not None and str(c).strip() for c in r)]
    return head, body


def validate(path: str | pathlib.Path) -> tuple[ValidationReport, InternalData | None]:
    """Check structure, types and arithmetic sense. Errors make the file unusable; warnings are shown with it."""
    import hashlib

    path = pathlib.Path(path)
    rep = ValidationReport()
    try:
        wb = load_workbook(path, data_only=True)
    except Exception as e:  # noqa: BLE001
        rep.errors.append(f"not a readable .xlsx workbook: {e}")
        return rep, None
    for name, cols in SHEETS.items():
        if name not in wb.sheetnames:
            rep.errors.append(f"sheet '{name}' is missing")
            continue
        head, _ = _rows(wb[name])
        missing = [c for c in cols if c not in head]
        if missing:
            rep.errors.append(f"sheet '{name}': missing column(s) {missing}")
    if rep.errors:  # a missing sheet or column: nothing else can be read reliably
        return rep, None
    for name in SHEETS:
        if wb[name].merged_cells.ranges:
            rep.errors.append(f"sheet '{name}' has merged cells: unmerge them (they break validation and Copilot)")
    data = InternalData(path=str(path), sha256=hashlib.sha256(path.read_bytes()).hexdigest(), meta={})

    def table(name: str) -> list[dict[str, Any]]:
        head, body = _rows(wb[name])
        return [dict(zip(head, r, strict=False)) for r in body]

    meta = {str(r["key"]).strip(): ("" if r["value"] is None else str(r["value"]).strip()) for r in table("Meta")
            if r.get("key")}
    data.meta = meta
    if meta.get("template_id") != TEMPLATE_ID:
        rep.errors.append(f"Meta.template_id must be {TEMPLATE_ID}")
    if meta.get("template_version") != TEMPLATE_VERSION:
        rep.errors.append(f"Meta.template_version {meta.get('template_version')!r} is not supported (expected "
                          f"{TEMPLATE_VERSION})")
    for k in ("data_version", "as_of_date", "confidentiality"):
        if not meta.get(k):
            rep.errors.append(f"Meta.{k} is required")
    if meta.get("confidentiality") and meta["confidentiality"] not in ("Internal", "Restricted"):
        rep.errors.append("Meta.confidentiality must be Internal or Restricted (bank data is never Public)")
    try:
        if meta.get("as_of_date"):
            dt.date.fromisoformat(meta["as_of_date"][:10])
    except ValueError:
        rep.errors.append("Meta.as_of_date must be a date (YYYY-MM-DD)")
    if not meta.get("approved_by"):
        rep.warnings.append("Meta.approved_by is empty: limits are not shown as approved")

    for i, r in enumerate(table("Policy_Limits"), 2):
        lid = str(r.get("limit_id") or "").strip()
        unit = str(r.get("unit") or "").strip()
        if not lid:
            rep.errors.append(f"Policy_Limits row {i}: limit_id is empty")
            continue
        if lid in data.limits:
            rep.errors.append(f"Policy_Limits row {i}: duplicate limit_id {lid}")
        if unit not in UNITS:
            rep.errors.append(f"Policy_Limits row {i} ({lid}): unit must be one of {sorted(UNITS)}")
        thr: Decimal | str | None
        try:
            thr = str(r.get("threshold") or "").strip() if unit == "rating" else _dec(r.get("threshold"))
        except InvalidOperation:
            rep.errors.append(f"Policy_Limits row {i} ({lid}): threshold {r.get('threshold')!r} is not a number")
            continue
        if thr in (None, ""):
            rep.errors.append(f"Policy_Limits row {i} ({lid}): threshold is empty")
            continue
        if isinstance(thr, Decimal) and thr < 0:
            rep.errors.append(f"Policy_Limits row {i} ({lid}): threshold is negative")
        if unit == "%" and isinstance(thr, Decimal) and thr > 100:
            rep.errors.append(f"Policy_Limits row {i} ({lid}): a percentage above 100")
        if not str(r.get("clause_ref") or "").strip():
            rep.warnings.append(f"Policy_Limits {lid}: no clause_ref; the rule will show 'clause not given'")
        if lid not in LIMIT_RULES:
            rep.warnings.append(f"Policy_Limits {lid}: not mapped to a policy rule (kept for reference only)")
        data.limits[lid] = Limit(lid, str(r.get("description") or ""), thr, unit,
                                 str(r.get("clause_ref") or "clause not given").strip(),
                                 str(r.get("applies_to") or "both").strip())

    for i, r in enumerate(table("CME_Position"), 2):
        key = str(r.get("key") or "").strip()
        try:
            lim, used = _dec(r.get("limit_inr")), _dec(r.get("utilised_inr"))
        except InvalidOperation:
            rep.errors.append(f"CME_Position row {i} ({key}): amounts must be numbers in rupees")
            continue
        if key not in CME_KEYS | CME_OPTIONAL:
            rep.warnings.append(f"CME_Position row {i}: unknown key {key!r} (expected {sorted(CME_KEYS | CME_OPTIONAL)})")
            continue
        if key in CME_OPTIONAL and used is None:
            rep.warnings.append(f"CME_Position {key}: left blank; the RBI direct-CME check goes to manual review")
            continue
        if key in CME_OPTIONAL and lim is None:
            if used < 0:
                rep.errors.append(f"CME_Position {key}: negative amount")
            data.cme[key] = (None, used)
            continue
        if lim is None or used is None:
            rep.errors.append(f"CME_Position {key}: limit_inr and utilised_inr are both required")
            continue
        if lim < 0 or used < 0:
            rep.errors.append(f"CME_Position {key}: negative amount")
        if used > lim:
            rep.warnings.append(f"CME_Position {key}: utilised {used} already exceeds the limit {lim}")
        data.cme[key] = (lim, used)
    for k in CME_KEYS - set(data.cme):
        rep.warnings.append(f"CME_Position: no '{k}' row; the matching limit check goes to manual review")

    for i, r in enumerate(table("Exposures"), 2):
        typ = str(r.get("type") or "").strip().lower()
        name = str(r.get("name") or "").strip()
        if typ not in EXPOSURE_TYPES or not name:
            rep.errors.append(f"Exposures row {i}: type must be one of {sorted(EXPOSURE_TYPES)} and name is required")
            continue
        try:
            lim, ex, sh = _dec(r.get("limit_inr")), _dec(r.get("existing_inr")), _dec(r.get("holding_shares"))
        except InvalidOperation:
            rep.errors.append(f"Exposures row {i} ({name}): amounts must be numbers")
            continue
        if ex is None:
            rep.errors.append(f"Exposures row {i} ({name}): existing_inr is required (0 if none)")
            continue
        if ex < 0 or (lim is not None and lim < 0):
            rep.errors.append(f"Exposures row {i} ({name}): negative amount")
        if lim is not None and ex > lim:
            rep.warnings.append(f"Exposures {name}: existing {ex} already exceeds its limit {lim}")
        data.exposures.append(Exposure(typ, name, lim, ex, sh, str(r.get("note") or "")))

    for r in table("Proposal"):
        key = str(r.get("key") or "").strip()
        try:
            v = _dec(r.get("value_inr"))
        except InvalidOperation:
            rep.errors.append(f"Proposal {key}: value_inr is not a number")
            continue
        if key and v is not None:
            if v < 0:
                rep.errors.append(f"Proposal {key}: negative amount")
            data.proposal[key] = v
    if "Bank_Capital" in wb.sheetnames:
        for i, r in enumerate(table("Bank_Capital"), 2):
            key = str(r.get("key") or "").strip()
            try:
                v = _dec(r.get("value_inr"))
            except InvalidOperation:
                rep.errors.append(f"Bank_Capital row {i} ({key}): value_inr is not a number")
                continue
            if key not in CAPITAL_KEYS:
                rep.warnings.append(f"Bank_Capital row {i}: unknown key {key!r} (expected {sorted(CAPITAL_KEYS)})")
            elif v is not None:
                if v <= 0:
                    rep.errors.append(f"Bank_Capital {key}: must be positive")
                data.capital[key] = v
    else:
        rep.warnings.append("no Bank_Capital sheet: RBI capital-market-exposure checks go to manual review")
    if rep.errors:
        return rep, None
    rep.summary = {"data_version": data.version, "as_of_date": meta.get("as_of_date"),
                   "confidentiality": meta.get("confidentiality"), "synthetic": data.synthetic,
                   "limits": len(data.limits), "cme_rows": len(data.cme), "exposures": len(data.exposures),
                   "sha256": data.sha256}
    return rep, data


def load(path: str | pathlib.Path) -> InternalData:
    rep, data = validate(path)
    if data is None:
        raise InternalDataError("; ".join(rep.errors))
    return data


def _norm(s: str) -> str:
    s = re.sub(r"\b(limited|ltd|private|pvt|india)\b\.?", " ", s.lower())
    return re.sub(r"[^a-z0-9]+", " ", s).strip()


def match_exposure(data: InternalData, typ: str, name: str | None) -> Exposure | None:
    if not name:
        return None
    n = _norm(name)
    return next((e for e in data.exposures if e.type == typ and _norm(e.name) == n), None)


# ---------------------------------------------------------------- template and SYNTHETIC sample

def _sheet(wb: Workbook, name: str, rows: list[list[Any]], first: bool = False) -> None:
    ws = wb.active if first else wb.create_sheet(name)
    ws.title = name
    cols = SHEETS.get(name) or OPTIONAL_SHEETS[name]
    ws.append(cols)
    for c in ws[1]:
        c.font = Font(bold=True)
        c.fill = PatternFill("solid", fgColor="E7E3F0")
    for r in rows:
        ws.append(r)
    ref = f"A1:{chr(64 + len(cols))}{max(2, len(rows) + 1)}"
    t = Table(displayName=f"tbl_{name.lower()}", ref=ref)
    t.tableStyleInfo = TableStyleInfo(name="TableStyleLight9", showRowStripes=True)
    ws.add_table(t)
    for col, w in zip("ABCDEF", (28, 48, 18, 18, 40, 30), strict=False):
        ws.column_dimensions[col].width = w
    ws.freeze_panes = "A2"


PS_LIMITS = [  # thresholds as worded in the UC2 problem statement, Task 4; clause references pending the extract
    ["min_issuer_rating", "Issuer rating at least", "BBB-", "rating", "PENDING – policy extract not received", "both"],
    ["min_mcap_inr", "Post-issue market capitalisation at least", 20000000000, "INR",
     "PENDING – policy extract not received", "both"],
    ["min_free_float_pct", "Post-issue free float at least", 10, "%", "PENDING – policy extract not received", "both"],
    ["max_bank_holding_pct", "Bank holding below (% of post-issue capital)", 1, "%",
     "PENDING – policy extract not received", "both"],
    ["max_group_allotment_inr", "Industry / group allotment at most", 500000000, "INR",
     "PENDING – policy extract not received", "both"],
    ["stop_loss_pct", "Stop-loss below acquisition price", 5, "%", "PENDING – policy extract not received", "both"],
]


def build(path: pathlib.Path, synthetic: bool) -> pathlib.Path:
    wb = Workbook()
    meta = [["template_id", TEMPLATE_ID], ["template_version", TEMPLATE_VERSION],
            ["data_version", "SYNTHETIC-2026-09-30-v1" if synthetic else ""],
            ["as_of_date", "2026-09-30" if synthetic else ""], ["confidentiality", "Restricted"],
            ["prepared_by", "team TATHYA (SYNTHETIC stand-in)" if synthetic else ""], ["approved_by", ""],
            ["source_document", "SYNTHETIC – NOT AU BANK DATA. Thresholds as worded in the UC2 problem statement; "
                                "exposures invented for testing" if synthetic else ""],
            ["synthetic", "TRUE" if synthetic else "FALSE"]]
    _sheet(wb, "Meta", meta, first=True)
    _sheet(wb, "Policy_Limits", PS_LIMITS + ([["max_single_issuer_inr", "Single-issuer equity exposure limit",
                                               250000000, "INR", "SYNTHETIC", "both"]] if synthetic else []))
    _sheet(wb, "CME_Position", [["cme_aggregate", "Aggregate capital market exposure", 15000000000, 10200000000],
                                ["annual_ipo", "Annual IPO investment limit (FY27)", 3000000000, 1850000000],
                                ["direct_cme", "Direct investment in equity etc. (RBI direct CME)", None, 9000000000]]
           if synthetic else [["cme_aggregate", "Aggregate capital market exposure", None, None],
                              ["annual_ipo", "Annual IPO investment limit", None, None],
                              ["direct_cme", "Direct investment in equity etc. (RBI direct CME)", None, None]])
    _sheet(wb, "Exposures", [["industry", "Defence & Aerospace", 500000000, 280000000, None, "SYNTHETIC existing exposure"],
                             ["industry", "Electrical Equipment", 500000000, 120000000, None, "SYNTHETIC"],
                             ["issuer", "Example Holdings Limited", 250000000, 40000000, 52000, "SYNTHETIC"]]
           if synthetic else [])
    _sheet(wb, "Bank_Capital", [["tier1_capital", 150000000000, "SYNTHETIC Tier 1 capital (solo), last audited"],
                                ["eligible_capital_base", 150000000000, "SYNTHETIC eligible capital base"],
                                ["paid_up_capital_and_reserves", 170000000000, "SYNTHETIC paid-up capital + reserves"]]
           if synthetic else [["tier1_capital", None, "Tier 1 capital (solo), last audited balance sheet"],
                              ["eligible_capital_base", None, "as defined by RBI (effective Tier 1, last audited)"],
                              ["paid_up_capital_and_reserves", None, "for BR Act s.19(2)"]])
    _sheet(wb, "Proposal", [["application_amount", 200000000, "SYNTHETIC proposal: ₹20 cr at the upper band"]]
           if synthetic else [["application_amount", None, "entered by the analyst for each IPO"]])
    wb.properties.title = "TATHYA internal data" + (" – SYNTHETIC" if synthetic else " template")
    wb.properties.keywords = "TATHYA; Restricted"
    wb.properties.subject = "Board-approved policy limits and capital market exposure (Restricted)"
    path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(path)
    return path


if __name__ == "__main__":
    print(build(ROOT / "templates" / "internal_data_template.xlsx", synthetic=False))
    print(build(ROOT / "inputs" / "synthetic" / "internal_data_SYNTHETIC.xlsx", synthetic=True))
