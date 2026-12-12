"""TATHYA reviewer API (FastAPI).

Read endpoints serve the latest run with reviewer overlays applied; write endpoints go through ReviewStore
(role checks, mandatory reasons, maker ≠ checker) and are mirrored into the hash-chained audit log.
Originals are never modified. Page images come from the read-only WORM store.
"""
from __future__ import annotations

import csv
import datetime as dt
import functools
import io
import json
import os
import pathlib
import threading

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field

from tathya.audit.chain import AuditChain
from tathya.review.store import ReviewError, ReviewStore

ROOT = pathlib.Path(__file__).resolve().parents[3]
VAR = pathlib.Path(os.environ.get("TATHYA_VAR", ROOT / "var"))
JWT_SECRET = os.environ.get("TATHYA_JWT_SECRET") or "dev-only-" + str(ROOT)  # production: set via secret manager
PROD = os.environ.get("TATHYA_ENV") == "production"
if PROD and not os.environ.get("TATHYA_JWT_SECRET"):
    raise RuntimeError("TATHYA_JWT_SECRET must be set in production")

# argon2id at the OWASP Password Storage minimum (19 MiB, t=2, p=1): the library default (64 MiB, p=4) took ~1.7 s per
# sign-in on the hosted demo's shared CPU. Production sign-in is AU SSO + MFA, so this hash only guards the demo accounts.
_ph = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
# Hosted prototype (TATHYA_PUBLIC_DEMO=1): fictional demo accounts with the published demo password, on public data and
# SYNTHETIC limits only. A real deployment leaves it unset and uses SSO + MFA; production then refuses the default password.
PUBLIC_DEMO = os.environ.get("TATHYA_PUBLIC_DEMO") == "1"
_demo_pw = os.environ.get("TATHYA_DEMO_PASSWORD") or ("" if PROD and not PUBLIC_DEMO else "tathya-demo")
USERS = {u: {"role": r, "name": n, "hash": _ph.hash(_demo_pw) if _demo_pw else None}
         for u, r, n in (("asha", "analyst", "Asha (DCM analyst)"), ("ravi", "reviewer", "Ravi (reviewer)"),
                         ("meera", "approver", "Meera (approver)"), ("audit", "auditor", "Internal audit (read-only)"))}

app = FastAPI(title="TATHYA reviewer API", version="0.1.0",
              description="Prototype – not an official AU Bank product. Inputs for IC decision; no investment advice.")
app.add_middleware(CORSMiddleware, allow_origins=[o for o in os.environ.get("TATHYA_CORS", "http://localhost:3000").split(",") if o],
                   allow_methods=["GET", "POST"], allow_headers=["Authorization", "Content-Type"])
_lock = threading.Lock()


@app.on_event("startup")
def _fetch_retriever() -> None:
    """Fetch and checksum the fine-tuned retriever in the background; the API serves at once (BM25 until ready)."""
    from tathya.locate.embed import ensure_model
    threading.Thread(target=ensure_model, name="retriever-fetch", daemon=True).start()


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer",
                         "Cache-Control": "no-store"})
    return resp


# ---------------------------------------------------------------- auth
class Login(BaseModel):
    username: str = Field(max_length=40)
    password: str = Field(max_length=200)


def _token(user: str) -> str:
    exp = dt.datetime.now(dt.UTC) + dt.timedelta(hours=8)
    return jwt.encode({"sub": user, "role": USERS[user]["role"], "exp": exp}, JWT_SECRET, algorithm="HS256")


def current(request: Request) -> dict:
    h = request.headers.get("Authorization", "")
    if not h.startswith("Bearer "):
        raise HTTPException(401, "login required")
    try:
        claims = jwt.decode(h[7:], JWT_SECRET, algorithms=["HS256"])
    except jwt.PyJWTError:
        raise HTTPException(401, "invalid or expired token") from None
    if claims.get("sub") not in USERS:
        raise HTTPException(401, "unknown user")
    return {"user": claims["sub"], "role": USERS[claims["sub"]]["role"], "name": USERS[claims["sub"]]["name"]}


@app.post("/api/auth/login")
def login(body: Login) -> dict:
    u = USERS.get(body.username)
    if not u or not u["hash"]:
        raise HTTPException(401, "invalid credentials")
    try:
        _ph.verify(u["hash"], body.password)
    except VerifyMismatchError:
        raise HTTPException(401, "invalid credentials") from None
    return {"token": _token(body.username), "user": body.username, "role": u["role"], "name": u["name"]}


@app.get("/api/me")
def me(who: dict = Depends(current)) -> dict:
    return who


# ---------------------------------------------------------------- data access
def _run() -> dict:
    p = VAR / "runs" / "latest.json"
    if not p.exists():
        raise HTTPException(404, "no run yet – POST /api/runs")
    return json.loads(p.read_text())


def _store() -> ReviewStore:
    return ReviewStore(VAR)


def _effective(run: dict, st: ReviewStore) -> dict:
    ov = st.overrides(run["run_id"])
    acts = st.actions(run["run_id"])
    accepted = {a.subject for a in acts if a.kind == "accept"}
    for fid, f in run["facts"].items():
        f["original_value"] = f.get("value")
        if fid in ov:
            f["value"] = ov[fid].after
            f["review"] = {"kind": ov[fid].kind, "by": ov[fid].user, "reason": ov[fid].reason, "at": ov[fid].timestamp,
                           "version": ov[fid].version}
        elif fid in accepted:
            f["review"] = {"kind": "accept"}
    resolved = {a.reason.split(":", 1)[0] for a in acts if a.kind == "resolve"}
    for e in run["exceptions"]:
        if e["exc_id"] in resolved:
            e["status"] = "resolved"
    status = {a.subject: a.after for a in acts if a.kind == "section_status"}
    approvals = [a.__dict__ for a in acts if a.kind == "approve"]
    run["review"] = {"section_status": status, "approvals": approvals, "actions": len(acts)}
    return run


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "run": (VAR / "runs" / "latest.json").exists()}


@app.get("/api/deals")
def deals(who: dict = Depends(current)) -> list[dict]:
    run = _effective(_run(), _store())
    facts = [f for f in run["facts"].values() if f.get("value") is not None]
    conf = sum(f.get("confidence", 0) for f in facts) / len(facts) if facts else 0
    open_exc = sum(1 for e in run["exceptions"] if e["status"] == "open")
    if run["review"]["approvals"]:
        status = "Approved (draft for IC)"
    elif run["policy"]["blocked"]:
        status = "Blocked"
    elif open_exc:
        status = "Needs review"
    else:
        status = "Ready"
    cfg = run["config"].get("deal", {})
    return [{"id": cfg.get("id"), "issuer": run["facts"].get("company_name", {}).get("value") or cfg.get("issuer"),
             "board": cfg.get("board"), "as_of": cfg.get("as_of"), "run_id": run["run_id"], "started_at": run["started_at"],
             "status": status, "conclusion": run["policy"]["conclusion"], "open_exceptions": open_exc,
             "exceptions": len(run["exceptions"]), "facts": len(facts), "metrics": len(run["metrics"]),
             "avg_confidence": round(conf, 3), "synthetic_limits": bool(run["proposal"].get("synthetic")),
             "policy_version": run["policy"]["version"], "seconds": run["seconds"]}]


@app.get("/api/run")
def get_run(who: dict = Depends(current)) -> dict:
    run = _effective(_run(), _store())
    if who["role"] == "analyst" and run["proposal"].get("synthetic") is False:
        run["proposal"] = {k: ("•••" if "limit" in k or "utilised" in k else v) for k, v in run["proposal"].items()}
    return run


@app.get("/api/facts/{field_id}/history")
def fact_history(field_id: str, who: dict = Depends(current)) -> list[dict]:
    run = _run()
    return [a.__dict__ for a in _store().versions(run["run_id"], field_id)]


# ---------------------------------------------------------------- page images (WORM store, read-only)
@functools.lru_cache(maxsize=256)
def _page_png(path: str, page: int, zoom: float) -> tuple[bytes, float, float]:
    import pymupdf

    with pymupdf.open(path) as d:
        if page < 1 or page > d.page_count:
            raise HTTPException(404, "page out of range")
        pg = d[page - 1]
        pix = pg.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom))
        return pix.tobytes("png"), pg.rect.width, pg.rect.height


def _doc_path(doc_id: str) -> pathlib.Path:
    run = _run()
    d = next((x for x in run["documents"] if x["doc_id"] == doc_id), None)
    if d is None:
        raise HTTPException(404, "unknown document")
    p = VAR / "store" / "originals" / f"{d['sha256']}{pathlib.Path(d['filename']).suffix.lower()}"
    if not p.exists():
        raise HTTPException(404, "original not in store")
    return p


@app.get("/api/docs/{doc_id}/pages/{page}.png")
def page_png(doc_id: str, page: int, zoom: float = 1.5, who: dict = Depends(current)) -> Response:
    zoom = max(0.5, min(zoom, 3.0))
    png, _, _ = _page_png(str(_doc_path(doc_id)), page, round(zoom, 2))
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})


@app.get("/api/docs/{doc_id}/pages/{page}")
def page_meta(doc_id: str, page: int, who: dict = Depends(current)) -> dict:
    _, w, h = _page_png(str(_doc_path(doc_id)), page, 1.5)
    return {"doc_id": doc_id, "page": page, "width": w, "height": h}


# ---------------------------------------------------------------- reviewer actions
class Correct(BaseModel):
    value: str = Field(max_length=4000)
    reason: str = Field(max_length=1000)


class Reason(BaseModel):
    reason: str = Field(default="", max_length=1000)


class Resolve(BaseModel):
    field_id: str
    value: str = Field(max_length=4000)
    reason: str = Field(max_length=1000)


class SectionStatus(BaseModel):
    status: str
    reason: str = Field(default="", max_length=1000)


class TimingIn(BaseModel):
    subject: str = Field(max_length=40)
    payload: dict = Field(default_factory=dict)


class Comment(BaseModel):
    subject: str = Field(max_length=200)
    text: str = Field(max_length=2000)


def _act(fn, *a) -> dict:
    with _lock:
        try:
            return fn(*a).__dict__
        except ReviewError as e:
            raise HTTPException(403 if "may not" in str(e) or "maker-checker" in str(e) else 422, str(e)) from None


@app.post("/api/facts/{field_id}/correct")
def correct(field_id: str, body: Correct, who: dict = Depends(current)) -> dict:
    return _act(_store().correct, _run(), field_id, body.value, body.reason, who["user"], who["role"])


@app.post("/api/facts/{field_id}/accept")
def accept(field_id: str, who: dict = Depends(current)) -> dict:
    return _act(_store().accept, _run(), field_id, who["user"], who["role"])


@app.post("/api/facts/{field_id}/na")
def mark_na(field_id: str, body: Reason, who: dict = Depends(current)) -> dict:
    return _act(_store().mark_na, _run(), field_id, body.reason, who["user"], who["role"])


@app.post("/api/exceptions/{exc_id}/resolve")
def resolve(exc_id: str, body: Resolve, who: dict = Depends(current)) -> dict:
    return _act(_store().resolve_conflict, _run(), exc_id, body.field_id, body.value, body.reason, who["user"], who["role"])


@app.post("/api/sections/{name}/status")
def section_status(name: str, body: SectionStatus, who: dict = Depends(current)) -> dict:
    return _act(_store().section_status, _run(), name, body.status, who["user"], who["role"], body.reason)


@app.post("/api/comments")
def comment(body: Comment, who: dict = Depends(current)) -> dict:
    return _act(_store().comment, _run(), body.subject, body.text, who["user"], who["role"])


@app.post("/api/approve")
def approve(body: Reason, who: dict = Depends(current)) -> dict:
    return _act(_store().approve, _run(), who["user"], who["role"], body.reason)


@app.get("/api/actions")
def actions(who: dict = Depends(current)) -> list[dict]:
    return [a.__dict__ for a in _store().actions(_run()["run_id"])]


@app.get("/api/note")
def note(who: dict = Depends(current)) -> dict:
    """IC-note section model (same builder as the .docx): verified facts, calculated facts, narrative, sources, status."""
    from tathya.outputs.build import Ctx, _sections, section_completeness

    run = _run()
    secs = _sections(Ctx(run, _store()))
    return {"sections": secs, "completeness": section_completeness(secs), "policy": run["policy"]}


# ---------------------------------------------------------------- regenerate & outputs
@app.post("/api/regenerate")
def regenerate(who: dict = Depends(current)) -> dict:
    if who["role"] == "auditor":
        raise HTTPException(403, "auditor is read-only")
    from tathya.outputs.build import build_all

    with _lock:
        r = build_all(var=VAR, pdf=True)
    AuditChain(VAR / "audit" / "audit.jsonl").append(actor=f"user:{who['user']}", action="regenerate_outputs",
                                                     subject=r["run_id"], after={"outdir": pathlib.Path(r["outdir"]).name},
                                                     reason="reviewer requested regeneration", version=1)
    return {"run_id": r["run_id"], "completeness": r["completeness"], "files": _outputs_list()}


def _outputs_list() -> list[dict]:
    d = VAR / "outputs" / "latest"
    if not d.exists():
        return []
    return [{"name": p.name, "bytes": p.stat().st_size,
             "modified": dt.datetime.fromtimestamp(p.stat().st_mtime, dt.UTC).isoformat(timespec="seconds")}
            for p in sorted(d.iterdir()) if p.is_file()]


@app.get("/api/outputs")
def outputs(who: dict = Depends(current)) -> list[dict]:
    return _outputs_list()


@app.get("/api/outputs/{name}")
def output_file(name: str, who: dict = Depends(current)) -> FileResponse:
    d = (VAR / "outputs" / "latest").resolve()
    p = (d / name).resolve()
    if p.parent != d or not p.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(p, filename=p.name)


@app.post("/api/runs")
def new_run(who: dict = Depends(current)) -> dict:
    if who["role"] not in ("analyst", "reviewer"):
        raise HTTPException(403, "only analyst/reviewer can start a run")
    from tathya.pipeline import run as run_pipeline
    from tathya.pipeline import save_run

    with _lock:
        r = run_pipeline(use_llm=False, log=lambda *a: None)
        save_run(r, VAR / "runs")
    return {"run_id": r.run_id, "facts": len(r.facts), "exceptions": len(r.exceptions.items), "conclusion": r.policy.conclusion}


# ---------------------------------------------------------------- ingestion (upload with metadata)
MAX_UPLOAD = 64 * 1024 * 1024


@app.post("/api/ingest")
async def ingest(file: UploadFile = File(...), owner: str = Form(...), confidentiality: str = Form(...),
                 version_date: str = Form(""), doc_type: str = Form(""), who: dict = Depends(current)) -> dict:
    if who["role"] not in ("analyst", "reviewer"):
        raise HTTPException(403, "only analyst/reviewer can upload")
    if confidentiality not in ("Public", "Internal", "Confidential", "Restricted"):
        raise HTTPException(422, "confidentiality must be Public/Internal/Confidential/Restricted")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, "file exceeds 64 MB")
    import hashlib
    import tempfile

    from tathya.ingest.registry import QuarantineError, quarantine_check

    name = pathlib.Path(file.filename or "upload").name.replace("..", "_")
    ok, reason = True, ""
    with tempfile.TemporaryDirectory() as td:
        tmp = pathlib.Path(td) / name
        tmp.write_bytes(data)
        try:
            quarantine_check(tmp)
        except QuarantineError as e:
            ok, reason = False, str(e)
    sha = hashlib.sha256(data).hexdigest()
    AuditChain(VAR / "audit" / "audit.jsonl").append(actor=f"user:{who['user']}", action="upload" if ok else "upload_rejected",
                                                     subject=name, after={"sha256": sha, "confidentiality": confidentiality,
                                                                          "owner": owner}, reason=reason or "", version=1)
    if not ok:
        raise HTTPException(422, f"quarantine rejected the file: {reason}")
    dest = ROOT / "inputs" / "uploads"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / name).write_bytes(data)
    (dest / f"{name}.meta.json").write_text(json.dumps({"source_owner": owner, "confidentiality": confidentiality,
                                                        "version_date": version_date or None, "doc_type": doc_type or None,
                                                        "uploaded_by": who["user"], "sha256": sha}))
    return {"file": name, "sha256": sha, "bytes": len(data), "quarantine": "passed",
            "next": "POST /api/runs to re-run the pipeline over inputs/"}


# ---------------------------------------------------------------- audit
@app.get("/api/audit")
def audit(who: dict = Depends(current), limit: int = 500) -> dict:
    ch = AuditChain(VAR / "audit" / "audit.jsonl")
    ok, seq, msg = AuditChain.verify(ch.events)
    ev = [json.loads(e.model_dump_json()) for e in ch.events[-max(1, min(limit, 5000)):]]
    return {"intact": ok, "broken_at": seq, "message": msg, "events": len(ch.events), "head": ch.head, "items": ev[::-1]}


@app.get("/api/audit/export.csv")
def audit_csv(who: dict = Depends(current)) -> Response:
    ch = AuditChain(VAR / "audit" / "audit.jsonl")
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["seq", "actor", "action", "timestamp", "subject", "source_file", "page_or_section", "before", "after", "reason",
                "version", "prev_hash", "hash"])
    for e in ch.events:
        w.writerow([e.seq, e.actor, e.action, e.timestamp.isoformat(), e.subject, e.source_file, e.page_or_section,
                    json.dumps(e.before, default=str), json.dumps(e.after, default=str), e.reason, e.version, e.prev_hash, e.hash])
    return Response(buf.getvalue(), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=audit_trail.csv"})


# ---------------------------------------------------------------- productivity & eval
@app.post("/api/timing")
def timing_record(body: TimingIn, who: dict = Depends(current)) -> dict:
    return _act(_store().timing, _run(), body.subject, body.payload, who["user"], who["role"])


@app.get("/api/metrics/timing")
def timing_metrics(who: dict = Depends(current)) -> dict:
    from tathya.review.timing import study, summary

    run = _run()
    out = summary(_store().actions(run["run_id"]), run=run)  # for the current run's task lists and live review timer
    merged = study(_store(), VAR / "runs")
    study_file = ROOT / "eval" / "timing_study.json"  # a test excluded from the study, with its reason
    if not (out["review"] and not out["review"].get("approved")):  # keep a running timer visible; else latest results
        out["review"] = merged["review"] or out["review"]
    out["manual"] = merged["manual"] or out["manual"]
    out["stages"] = {**merged["stages"], **out["stages"]}
    if study_file.exists() and json.loads(study_file.read_text()).get("stages_excluded"):
        out["stages_excluded"] = json.loads(study_file.read_text())["stages_excluded"]
        out["stages"] = {}
    if study_file.exists() and out.get("manual"):
        reason = json.loads(study_file.read_text()).get("manual_excluded")
        if reason and json.loads(study_file.read_text()).get("manual", {}).get("at") == out["manual"]["at"]:
            out["manual"]["excluded"] = reason
    return out


@app.get("/api/metrics/eval")
def eval_metrics(who: dict = Depends(current)) -> dict:
    p = ROOT / "eval" / "metrics.json"
    return json.loads(p.read_text()) if p.exists() else {}


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception) -> JSONResponse:  # never leak stack traces
    return JSONResponse({"detail": "internal error"}, status_code=500)

