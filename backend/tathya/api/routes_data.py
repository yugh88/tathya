# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""External + internal data endpoints (AU Treasury session, 14-Dec-2026: 13:11 "marrying data of external and internal
data … is the most tedious part"; 22:55 / 24:26 documents downloaded by hand from the exchange IPO page).

  POST /api/dealpacks               import a deal pack (several files or one .zip): analyst, reviewer
  GET  /api/dealpacks               imported deal packs and their documents: every role
  GET  /api/internal                internal data versions and the current one's contents: Restricted roles only
  POST /api/internal                upload a new version (validated first): reviewer, approver
  POST /api/internal/{sha}/current  make an earlier version current again: approver
  GET  /api/internal/template       the blank template: every role (it holds no bank data)

Every write is rate-limited and recorded in the hash-chained audit log. Internal data never leaves these endpoints for
a model: nothing here calls the model gateway, and tests/test_egress.py proves no request is made.
"""
from __future__ import annotations

import json
import pathlib
import tempfile

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from tathya.api import app as A
from tathya.audit.chain import AuditChain
from tathya.ingest import dealpack
from tathya.internal import store as istore
from tathya.internal.workbook import InternalDataError, validate

router = APIRouter()
MAX_PACK = 4  # a pack may be up to 4 × the single-file upload cap (a zip of an RHP and its exchange documents)


def _audit():
    return AuditChain(A.VAR / "audit" / "audit.jsonl")


def packs_root() -> pathlib.Path:
    return A.VAR / "packs"


@router.post("/api/dealpacks")
async def import_dealpack(files: list[UploadFile] = File(...), deal: str = Form(...), as_of: str = Form(""),
                          issuer: str = Form(""), urls: str = Form("{}"), kinds: str = Form("{}"),
                          who: dict = Depends(A.current)) -> dict:
    A._role(who, "analyst", "reviewer")
    A.LIMITER.take(f"upload:{who['user']}", *A.LIMITS["upload"])
    try:
        url_map, kind_map = json.loads(urls or "{}"), json.loads(kinds or "{}")
        assert isinstance(url_map, dict) and isinstance(kind_map, dict)
    except (ValueError, AssertionError):
        raise HTTPException(422, "urls and kinds must be JSON objects keyed by file name") from None
    for u in url_map.values():
        if u and not str(u).startswith(("https://", "http://")):
            raise HTTPException(422, "source URLs must be http(s) links")
    if as_of:
        try:
            __import__("datetime").date.fromisoformat(as_of)
        except ValueError:
            raise HTTPException(422, "as-of date must be YYYY-MM-DD") from None
    if not dealpack.SLUG.match(deal):
        raise HTTPException(422, "deal name: lowercase letters, digits and underscores, 2–48 characters")
    total = 0
    written: list[pathlib.Path] = []
    with tempfile.TemporaryDirectory(prefix="tathya_upload_") as tmp:
        d = pathlib.Path(tmp)
        for f in files[: dealpack.MAX_FILES]:
            name = A._SAFE_NAME.sub("_", pathlib.Path(f.filename or "file").name).strip(" .") or "file"
            data = await f.read(A.MAX_UPLOAD * MAX_PACK + 1)
            total += len(data)
            if total > A.MAX_UPLOAD * MAX_PACK:
                raise HTTPException(413, "deal pack too large")
            (d / name).write_bytes(data)
            written.append(d / name)
        src = written[0] if len(written) == 1 and written[0].suffix.lower() == ".zip" else d
        try:
            rep = dealpack.import_pack(src, deal, urls=url_map, kinds=kind_map, as_of=as_of or None,
                                       issuer=issuer or None, imported_by=who["user"], root=packs_root())
        except dealpack.PackError as e:
            raise HTTPException(422, str(e)) from None
    _audit().append(actor=f"user:{who['user']}", action="dealpack_import", subject=deal,
                    after={"imported": [(x["file"], x["kind"], x["sha256"]) for x in rep.imported],
                           "rejected": rep.rejected, "duplicates": len(rep.duplicates), "board": rep.board},
                    reason="manual download from the exchange IPO page", version=1)
    return rep.as_dict()


@router.get("/api/dealpacks")
def list_dealpacks(who: dict = Depends(A.current)) -> list[dict]:
    return dealpack.list_packs(packs_root())


def _need_restricted(who: dict) -> None:
    if not A.can_see_restricted(who):
        raise HTTPException(403, "internal data is visible to " + ", ".join(sorted(A.RESTRICTED_ROLES)) + " only")


@router.get("/api/internal")
def internal_data(who: dict = Depends(A.current)) -> dict:
    _need_restricted(who)
    from tathya.pipeline import _load_config

    data, origin = istore.resolve(_load_config())
    cur = None
    if data is not None:
        cur = {"version": data.version, "as_of_date": data.meta.get("as_of_date"), "synthetic": data.synthetic,
               "confidentiality": data.confidentiality, "approved_by": data.meta.get("approved_by") or None,
               "source_document": data.meta.get("source_document"), "sha256": data.sha256,
               "limits": [{"limit_id": x.limit_id, "description": x.description, "threshold": str(x.threshold),
                           "unit": x.unit, "clause_ref": x.clause_ref, "applies_to": x.applies_to}
                          for x in data.limits.values()],
               "cme": [{"key": k, "limit_inr": None if v[0] is None else str(v[0]), "utilised_inr": str(v[1]),
                        "headroom_inr": None if v[0] is None else str(v[0] - v[1])} for k, v in data.cme.items()],
               "capital": {k: str(v) for k, v in data.capital.items()},
               "exposures": [{"type": e.type, "name": e.name, "limit_inr": None if e.limit_inr is None else str(e.limit_inr),
                              "existing_inr": str(e.existing_inr), "note": e.note} for e in data.exposures],
               "proposal": {k: str(v) for k, v in data.proposal.items()}}
    _audit().append(actor=f"user:{who['user']}", action="internal_data_viewed",
                    subject=cur["version"] if cur else None, reason="Restricted data read", version=1)
    return {"origin": origin, "current": cur, "versions": istore.versions(), "never_sent_to_models": True}


@router.post("/api/internal")
async def upload_internal(file: UploadFile = File(...), who: dict = Depends(A.current)) -> dict:
    _need_restricted(who)
    A._role(who, "reviewer", "approver")
    A.LIMITER.take(f"upload:{who['user']}", *A.LIMITS["upload"])
    data = await file.read(A.MAX_UPLOAD + 1)
    A.validate_document("internal.xlsx", data)  # signature, structure, size, no macros
    with tempfile.TemporaryDirectory(prefix="tathya_internal_") as tmp:
        p = pathlib.Path(tmp) / "upload.xlsx"
        p.write_bytes(data)
        try:
            entry = istore.add_version(p, who["user"], who["role"])
        except InternalDataError as e:
            rep, _ = validate(p)
            raise HTTPException(422, "the workbook did not validate: " + "; ".join(rep.errors)) from e
    _audit().append(actor=f"user:{who['user']}", action="internal_data_upload", subject=entry["data_version"],
                    after={"sha256": entry["sha256"], "as_of": entry["as_of_date"], "synthetic": entry["synthetic"],
                           "confidentiality": entry["confidentiality"]},
                    reason="new internal data version made current", version=1)
    return entry


@router.post("/api/internal/{sha}/current")
def make_current(sha: str, who: dict = Depends(A.current)) -> dict:
    _need_restricted(who)
    A._role(who, "approver")
    try:
        e = istore.make_current(sha)
    except KeyError:
        raise HTTPException(404, "no such internal data version") from None
    _audit().append(actor=f"user:{who['user']}", action="internal_data_current", subject=e["data_version"],
                    after={"sha256": sha}, reason="version made current", version=1)
    return e


@router.get("/api/internal/template")
def internal_template(who: dict = Depends(A.current)) -> FileResponse:
    p = dealpack.ROOT / "templates" / "internal_data_template.xlsx"  # a repo asset, holds no bank data
    return FileResponse(p, filename="TATHYA_internal_data_template.xlsx",
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


class FinalSize(BaseModel):
    amount_inr: str = Field(min_length=1, max_length=20)
    reason: str = Field(min_length=5, max_length=1000)


def _amount(x: str | None):
    from decimal import Decimal, InvalidOperation
    if x is None:
        return None
    try:
        v = Decimal(x.replace(",", ""))
    except InvalidOperation:
        raise HTTPException(422, "amount must be a number in rupees") from None
    if not v.is_finite() or v <= 0 or v > Decimal("1e13"):
        raise HTTPException(422, "amount must be positive and below ₹1,00,000 crore")
    return v


@router.get("/api/sizing")
def sizing_view(run: str | None = None, amount: str | None = None, who: dict = Depends(A.current)) -> dict:
    """Sizing calculator at the upper band: headroom under every limit in whole lots, the binding limit, and the
    position for an amount the reviewer types. Restricted (it reads the bank's limits); every view is audited."""
    _need_restricted(who)
    from tathya.analysis.sizing import sizing
    r = A._view(run, None, who)
    out = sizing(r, _amount(amount))
    _audit().append(actor=f"user:{who['user']}", action="sizing_viewed", subject=r["run_id"], before=None,
                    after={"amount": amount}, reason="sizing calculator (internal limits)", version=1)
    finals = [a for a in A._store().actions(r["run_id"]) if a.kind == "final_size"]
    out["final"] = finals[-1].__dict__ if finals else None
    return out


@router.post("/api/sizing/final")
def sizing_final(body: FinalSize, run: str | None = None, who: dict = Depends(A.current)) -> dict:
    """A reviewer or approver records the application size decided; refused if it breaches a checkable limit."""
    _need_restricted(who)
    from tathya.analysis.sizing import sizing
    r = A._load(run)
    calc = sizing(A._view(run, None, who), _amount(body.amount_inr))
    app_ = calc.get("application") or {}
    payload = {"amount_inr": app_.get("amount_entered_inr"), "lots": app_.get("lots"), "shares": app_.get("shares"),
               "amount_applied_inr": app_.get("amount_applied_inr"), "price_upper_band": calc.get("price_upper_band"),
               "breaches": app_.get("breaches", []), "unchecked_limits": calc.get("incomplete", []),
               "synthetic_limits": calc.get("synthetic_limits")}
    return A._act(A._store().final_size, r, payload, body.reason, who["user"], who["role"])
