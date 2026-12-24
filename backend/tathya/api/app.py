# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""TATHYA reviewer API (FastAPI).

Every screen reads one state: a run, keyed by run ID, at a version (tathya.review.state). Read endpoints take `run` (a
run ID; default the reference deal's latest run) and `v` (a version; default current). Write endpoints go through
ReviewStore (role checks, mandatory reasons, maker ≠ checker) in the API, not only in the UI, and are mirrored into the
hash-chained audit log. Originals are never modified. Page images come from the read-only WORM store.
"""
from __future__ import annotations

import collections
import csv
import datetime as dt
import functools
import io
import json
import logging
import os
import pathlib
import re
import secrets
import threading
import time
import uuid

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.exceptions import HTTPException as StarletteHTTPException

from tathya import storage
from tathya.audit.chain import AuditChain
from tathya.ownership import ownership
from tathya.review import state
from tathya.review.impact import impact as stale_impact
from tathya.review.store import ReviewError, ReviewStore
from tathya.secrets import get_secret, load_secrets

log = logging.getLogger("tathya.api")
ROOT = pathlib.Path(__file__).resolve().parents[3]
VAR = pathlib.Path(os.environ.get("TATHYA_VAR", ROOT / "var"))
PROD = os.environ.get("TATHYA_ENV") == "production"
# Hosted prototype (TATHYA_PUBLIC_DEMO=1): fictional demo accounts with the published demo password, on public data and
# SYNTHETIC limits only. A real deployment leaves it unset and uses SSO + MFA; production then refuses the default password.
PUBLIC_DEMO = os.environ.get("TATHYA_PUBLIC_DEMO") == "1"
ENV_LABEL = os.environ.get("TATHYA_ENV_LABEL") or ("Local" if not PROD else "Hosted")  # e.g. "AWS ap-south-1"

# ---------------------------------------------------------------- secrets (env or Parameter Store, never code)
load_secrets()
JWT_SECRET = get_secret("TATHYA_JWT_SECRET")
if JWT_SECRET is None:
    if PROD or PUBLIC_DEMO:
        raise RuntimeError("TATHYA_JWT_SECRET must come from the environment or Parameter Store")
    JWT_SECRET = secrets.token_urlsafe(48)  # local dev: a fresh secret per process (sessions end on restart)
    log.warning("TATHYA_JWT_SECRET not set: using a random per-process secret (local development only)")
elif (PROD or PUBLIC_DEMO) and (len(JWT_SECRET) < 32 or JWT_SECRET.startswith("dev-only-")):
    raise RuntimeError("TATHYA_JWT_SECRET is too short or a development value")
JWT_PREVIOUS = get_secret("TATHYA_JWT_SECRET_PREVIOUS")  # accepted for verification only, during a rotation

# argon2id at the OWASP Password Storage minimum (19 MiB, t=2, p=1): the library default (64 MiB, p=4) took ~1.7 s per
# sign-in on the hosted demo's shared CPU. Production sign-in is AU SSO + MFA, so this hash only guards the demo accounts.
_ph = PasswordHasher(time_cost=2, memory_cost=19456, parallelism=1)
_demo_pw = get_secret("TATHYA_DEMO_PASSWORD") or ("" if PROD and not PUBLIC_DEMO else "tathya-demo")
USERS = {u: {"role": r, "name": n, "hash": _ph.hash(_demo_pw) if _demo_pw else None}
         for u, r, n in (("asha", "analyst", "Asha (DCM analyst)"), ("ravi", "reviewer", "Ravi (reviewer)"),
                         ("meera", "approver", "Meera (approver)"), ("audit", "auditor", "Internal audit (read-only)"))}

app = FastAPI(title="TATHYA reviewer API", version="0.2.0",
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
    resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})
    resp.headers.setdefault("Cache-Control", "no-store")
    return resp


# ---------------------------------------------------------------- safe errors
@app.exception_handler(RequestValidationError)
async def bad_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    """Name the fields that are wrong, never echo what was sent."""
    where = sorted({".".join(str(x) for x in e.get("loc", [])[1:]) or "body" for e in exc.errors()})
    return JSONResponse({"detail": f"invalid request: {', '.join(where)}"}, status_code=422)


@app.exception_handler(StarletteHTTPException)
async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return JSONResponse({"detail": exc.detail if isinstance(exc.detail, str) else "request failed"},
                        status_code=exc.status_code, headers=getattr(exc, "headers", None))


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception) -> JSONResponse:  # never leak stack traces
    log.exception("unhandled error on %s", request.url.path)
    return JSONResponse({"detail": "internal error"}, status_code=500)


# ---------------------------------------------------------------- rate limiting (per process; the demo runs one)
class RateLimiter:
    def __init__(self) -> None:
        self.hits: dict[str, collections.deque] = collections.defaultdict(collections.deque)
        self.lock = threading.Lock()

    def _q(self, key: str, window: float) -> collections.deque:
        q, now = self.hits[key], time.monotonic()
        while q and q[0] <= now - window:
            q.popleft()
        return q

    def check(self, key: str, limit: int, window: float) -> None:
        with self.lock:
            q = self._q(key, window)
            if len(q) >= limit:
                retry = int(window - (time.monotonic() - q[0])) + 1
                raise HTTPException(429, "too many attempts; try again later", headers={"Retry-After": str(retry)})

    def hit(self, key: str, window: float) -> None:
        with self.lock:
            self._q(key, window).append(time.monotonic())

    def take(self, key: str, limit: int, window: float) -> None:
        self.check(key, limit, window)
        self.hit(key, window)

    def reset(self) -> None:
        with self.lock:
            self.hits.clear()


LIMITER = RateLimiter()
LIMITS = {  # (attempts, seconds); env overrides for load tests, e.g. TATHYA_RL_LOGIN_IP=100/300
    k: tuple(int(x) for x in os.environ.get(f"TATHYA_RL_{k.upper()}", v).split("/"))
    for k, v in {"login_ip": "20/300", "login_fail": "5/900", "upload": "6/600", "model": "10/3600"}.items()}


def _client(request: Request) -> str:
    if os.environ.get("TATHYA_TRUST_PROXY") == "1":  # behind Caddy on the EC2 host
        fwd = request.headers.get("X-Forwarded-For", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# ---------------------------------------------------------------- auth
class Login(BaseModel):
    username: str = Field(max_length=40)
    password: str = Field(max_length=200)


def _token(user: str) -> str:
    now = dt.datetime.now(dt.UTC)
    return jwt.encode({"sub": user, "iat": now, "exp": now + dt.timedelta(hours=8), "iss": "tathya"}, JWT_SECRET,
                      algorithm="HS256")


def current(request: Request) -> dict:
    h = request.headers.get("Authorization", "")
    if not h.startswith("Bearer "):
        raise HTTPException(401, "login required")
    claims = None
    for key in (JWT_SECRET, JWT_PREVIOUS):
        if not key:
            continue
        try:
            claims = jwt.decode(h[7:], key, algorithms=["HS256"])
            break
        except jwt.PyJWTError:
            continue
    if claims is None:
        raise HTTPException(401, "invalid or expired token")
    if claims.get("sub") not in USERS:
        raise HTTPException(401, "unknown user")
    # the role comes from the server's user table, never from the token: a forged "role" claim changes nothing
    return {"user": claims["sub"], "role": USERS[claims["sub"]]["role"], "name": USERS[claims["sub"]]["name"]}


@app.post("/api/auth/login")
def login(body: Login, request: Request) -> dict:
    LIMITER.take(f"login_ip:{_client(request)}", *LIMITS["login_ip"])
    LIMITER.check(f"login_fail:{body.username}", *LIMITS["login_fail"])
    u = USERS.get(body.username)
    ok = False
    if u and u["hash"]:
        try:
            ok = _ph.verify(u["hash"], body.password)
        except VerifyMismatchError:
            ok = False
    if not ok:
        LIMITER.hit(f"login_fail:{body.username}", LIMITS["login_fail"][1])
        raise HTTPException(401, "invalid credentials")
    return {"token": _token(body.username), "user": body.username, "role": u["role"], "name": u["name"]}


@app.get("/api/me")
def me(who: dict = Depends(current)) -> dict:
    return who


def _role(who: dict, *roles: str) -> None:
    if who["role"] not in roles:
        raise HTTPException(403, f"role '{who['role']}' may not do this")


# ---------------------------------------------------------------- data access: one state per run and version
def _load(run: str | None) -> dict:
    try:
        return state.load_run(VAR, run)
    except state.StateError:
        raise HTTPException(422, "malformed run id") from None
    except FileNotFoundError:
        raise HTTPException(404, "unknown run" if run else "no run yet") from None


def _store() -> ReviewStore:
    return ReviewStore(VAR)


def _latest_id() -> str | None:
    try:
        return state.load_run(VAR, None)["run_id"]
    except FileNotFoundError:
        return None


SECTION_TITLES = {
    "definitions": "Definitions and abbreviations", "summary": "Offer document summary", "risk_factors": "Risk factors",
    "the_offer": "The offer", "summary_financials": "Summary financial information",
    "general_information": "General information", "capital_structure": "Capital structure",
    "objects": "Objects of the offer", "basis_price": "Basis for offer price", "tax_benefits": "Statement of tax benefits",
    "industry": "Industry overview", "business": "Our business", "regulations": "Key regulations and policies",
    "history": "History and corporate matters", "management": "Our management", "promoters": "Promoters and promoter group",
    "group_companies": "Group companies", "dividend": "Dividend policy", "restated_financials": "Restated financial information",
    "other_financial": "Other financial information", "capitalisation": "Capitalisation statement",
    "mdna": "Management's discussion and analysis", "indebtedness": "Financial indebtedness",
    "litigation": "Outstanding litigation", "approvals": "Government approvals",
    "regulatory_disclosures": "Other regulatory and statutory disclosures", "terms": "Terms of the offer",
    "offer_structure": "Offer structure", "offer_procedure": "Offer procedure", "aoa": "Articles of association",
    "material_contracts": "Material contracts", "declaration": "Declaration"}
DOC_GROUP = {"anchor_filing": "Anchor allocation (exchange filing)", "price_band_ad": "Price band advertisement",
             "prospectus": "Prospectus (final)", "exchange_notice": "Exchange notice"}


@functools.lru_cache(maxsize=32)
def _section_ranges(sha: str, suffix: str) -> dict[str, list[int]]:
    """Section ranges for a run saved before they were stored on the run: rebuilt from the parse cache."""
    from tathya.ingest.parse import parse_pdf
    from tathya.locate.sections import build_index

    pages = parse_pdf(VAR / "store" / "originals" / f"{sha}{suffix}", VAR / "cache", sha, ocr=True)
    return {k: list(v) for k, v in build_index(pages).ranges.items()}


def _annotate(run: dict, store: ReviewStore) -> dict:
    """Each field gets the RHP section its cited page falls in (or its document, if not the RHP), for grouping, and
    any model answer still waiting in the review queue."""
    docs = {d["filename"]: d for d in run["documents"]}
    ranges = run.get("sections") or {}
    for d in run["documents"]:
        if d["doc_type"] == "rhp" and d["doc_id"] not in ranges:
            try:
                ranges[d["doc_id"]] = _section_ranges(d["sha256"], pathlib.Path(d["filename"]).suffix.lower())
            except Exception:  # noqa: BLE001 - grouping falls back to the document
                ranges[d["doc_id"]] = {}
    from tathya.extract.llm import GAP_FIELDS

    acts = store.actions(run["run_id"])
    last_value = {a.subject: a.seq for a in acts if a.kind in state.VALUE_KINDS}
    pending = {a.subject: a for a in acts if a.kind == "suggest"}
    for fid, f in run["facts"].items():
        s = f.get("source") or {}
        d = docs.get(s.get("file", ""))
        title, order = "Not located in the documents", 10_000
        if d and d["doc_type"] == "rhp":
            sid = next((k for k, (a, b) in ranges.get(d["doc_id"], {}).items() if a <= s.get("page", 0) <= b), None)
            title = SECTION_TITLES.get(sid, "Cover and front pages") if sid else "Cover and front pages"
            order = ranges.get(d["doc_id"], {}).get(sid, [0])[0] if sid else 0
        elif d:
            title, order = DOC_GROUP.get(d["doc_type"], d["filename"]), 5_000
        f["rhp_section"], f["section_order"] = title, order
        f["model_findable"] = fid in GAP_FIELDS  # "find with the model" covers these fields only
        sug = pending.get(fid)
        if sug and sug.seq > last_value.get(fid, 0):
            f["suggestion"] = {**(sug.after or {}), "by": sug.user, "at": sug.timestamp}
    return run


def _view(run_id: str | None, v: int | None, who: dict | None = None) -> dict:
    store = _store()
    try:
        r = state.effective(_load(run_id), store, VAR, v)
    except state.StateError as e:
        raise HTTPException(404, str(e)) from None
    r = _annotate(r, store)
    if who and not can_see_restricted(who):
        r = mask_restricted(r)
    return r


# ---------------------------------------------------------------- confidentiality: Restricted documents and their values
RESTRICTED_TYPES = {"investment_policy", "cme_summary"}  # the policy extract and the CME exposure summary
RESTRICTED_ROLES = {x.strip() for x in os.environ.get("TATHYA_RESTRICTED_ROLES", "reviewer,approver,auditor").split(",")}
MASK = "•••"
# policy checks and metrics computed from the CME summary (the bank's own exposures and limits)
RESTRICTED_RULES = {"R5_BANK_HOLDING", "R6_GROUP_CONC", "L1_ISSUER_LIMIT", "L2_ANNUAL_IPO_LIMIT", "L3_CME_LIMIT"}
RESTRICTED_METRICS = ("issuer_exposure_after", "annual_ipo_utilised_after", "cme_utilised_after",
                      "industry_group_exposure_after", "bank_holding_post_pct", "bank_shares", "direct_cme_after",
                      "bank_holding_shares_after", "bank_holding_paidup_after")


def is_restricted(d: dict) -> bool:
    return d.get("confidentiality") == "Restricted" or d.get("doc_type") in RESTRICTED_TYPES


def can_see_restricted(who: dict) -> bool:
    return who["role"] in RESTRICTED_ROLES


def mask_restricted(r: dict) -> dict:
    """The run as a role without Restricted access sees it: the register still lists the documents (so nothing
    silently disappears), but their checksums, values and everything computed from them are masked."""
    hidden = {d["filename"] for d in r["documents"] if is_restricted(d)}
    for d in r["documents"]:
        if is_restricted(d):
            d.update(sha256=MASK, masked=True, confidentiality="Restricted")
    for f in r["facts"].values():
        if (f.get("source") or {}).get("file") in hidden:
            f.update(value=MASK, raw_text=MASK, original_value=MASK, masked=True)
            f["source"] = {**f["source"], "snippet": MASK, "bbox": None}
    r["proposal"] = {k: (MASK if k not in ("synthetic", "source") else v) for k, v in r["proposal"].items()}
    r["proposal"]["masked"] = True
    for t in r["policy"]["tests"]:
        if t["rule_id"] in RESTRICTED_RULES or t.get("regime") == "rbi":  # RBI checks use the bank's capital
            t.update(actual=MASK, utilisation=None, headroom=None, masked=True,
                     reason="computed from Restricted documents; visible to " + ", ".join(sorted(RESTRICTED_ROLES)),
                     inputs={k: MASK for k in t.get("inputs", {})})
    for m in r["metrics"]:
        if m["metric_id"].split("@")[0].startswith(RESTRICTED_METRICS):
            m.update(result=MASK, display=MASK, masked=True, inputs=[{**i, "value": MASK} for i in m.get("inputs", [])])
    r["masked"] = {"restricted_documents": sorted(hidden), "visible_to": sorted(RESTRICTED_ROLES)}
    return r


# ---------------------------------------------------------------- exceptions: the six types of the problem statement
EXC_TYPES = {"conflict": "Conflicting values", "missing": "Missing fields", "stale": "Stale market data",
             "low_confidence": "Low confidence", "unsupported": "Unsupported calculation", "policy_breach": "Policy breach"}
_TYPE_OF = {"conflicting_values": "conflict", "conflict": "conflict", "missing_field": "missing",
            "stale_market_data": "stale", "low_confidence": "low_confidence", "unsupported_calculation": "unsupported",
            "policy_breach": "policy_breach", "policy_uncertain": "policy_breach"}
LOW_CONF = 0.75  # below this a critical field that no one has reviewed becomes a low-confidence exception


def exceptions_view(r: dict) -> list[dict]:
    """Every exception the system will not decide on its own: the run's own exceptions plus low-confidence critical
    fields and failed policy checks, each with what it blocks (calculations and rules that read it)."""
    out = []
    for e in r["exceptions"]:
        subj = e.get("subject") or ""
        metrics, rules = state.stale_items(r, {subj}) if subj in r["facts"] else ([], [])
        if e["type"] == "policy_uncertain":
            rules = [subj] if subj else rules
        out.append({**e, "kind": _TYPE_OF.get(e["type"], "missing"), "blocks": {"metrics": metrics, "rules": rules},
                    "derived": False})
    known = {e.get("subject") for e in r["exceptions"]}
    for fid, f in r["facts"].items():
        if fid in known or f.get("criticality") != "critical" or f.get("value") is None or f.get("masked"):
            continue
        if f.get("validation_status") != "verified" and (f.get("confidence") or 0) < LOW_CONF and not f.get("review"):
            metrics, rules = state.stale_items(r, {fid})
            out.append({"exc_id": f"LC-{fid}", "type": "low_confidence", "kind": "low_confidence", "severity": "medium",
                        "subject": fid, "message": f"{f['field_name']}: confidence {round((f.get('confidence') or 0) * 100)}%",
                        "candidates": [], "status": "open", "resolution": None,
                        "blocks": {"metrics": metrics, "rules": rules}, "derived": True})
    for t in r["policy"]["tests"]:
        if t.get("status") == "FAIL":
            out.append({"exc_id": f"PB-{t['rule_id']}", "type": "policy_breach", "kind": "policy_breach",
                        "severity": "critical", "subject": t["rule_id"], "message": f"{t['rule']}: {t.get('reason', '')}",
                        "candidates": [], "status": "open", "resolution": None,
                        "blocks": {"metrics": [], "rules": [t["rule_id"]]}, "derived": True})
    return out


def _parse_stats(d: dict) -> dict | None:
    """Text vs OCR pages for a parsed PDF, from the parse cache (None if it was never parsed, e.g. a spreadsheet)."""
    if d.get("masked"):
        return None
    p = VAR / "cache" / f"{d['sha256']}.pages.json"
    try:
        st = p.stat()
    except FileNotFoundError:
        return None
    return dict(_page_routes(str(p), st.st_mtime_ns, st.st_size))  # a copy: callers never touch the cached counts


@functools.lru_cache(maxsize=256)
def _page_routes(path: str, _mtime_ns: int, _size: int) -> dict:
    """Counted once per cache file: the file is named by the document's SHA-256, and mtime/size key any rewrite.
    Re-reading a 554-page parse on every Documents request made it the slowest endpoint under load (eval/load_test.json)."""
    pages = json.loads(pathlib.Path(path).read_text())
    ocr = [x for x in pages if x.get("route") == "ocr"]
    return {"text": sum(1 for x in pages if x.get("route") == "digital"), "ocr": len(ocr),
            "empty": sum(1 for x in pages if x.get("route") == "empty"),
            "low_confidence_ocr": sum(1 for x in ocr if (x.get("ocr_confidence") or 0) < 0.8)}


def summary_of(r: dict) -> dict:
    """Counts, stage status and stale items for the run at the version on screen: what the shell's rail and header show."""
    st = r["state"]
    facts = list(r["facts"].values())
    found = [f for f in facts if f.get("value") is not None]
    review = [f for f in facts if f.get("value") is not None and f.get("validation_status") != "verified" and not f.get("review")]
    exc = exceptions_view(r)
    open_exc = [e for e in exc if e["status"] == "open"]
    man = state.outputs_manifest(VAR, r["run_id"])
    stale = st["stale"]
    pol = r["policy"]
    stages = {
        "documents": {"count": len(r["documents"]), "done": True},
        "evidence": {"count": len(facts), "found": len(found), "needs_review": len(review), "done": not review},
        "exceptions": {"count": len(open_exc), "critical": sum(1 for e in open_exc if e["severity"] == "critical"),
                       "resolved": len(exc) - len(open_exc), "done": not open_exc},
        "analysis": {"count": len(r["metrics"]), "stale": len(stale["metrics"]),
                     "depends_on_open": sum(1 for m in r["metrics"] if m.get("exception_status") not in ("ok", None)),
                     "done": not stale["metrics"]},
        "policy": {"count": len(pol["tests"]), "blocked": pol["blocked"], "stale": len(stale["rules"]),
                   "done": not stale["rules"] and not pol["blocked"]},
        "outputs": {"count": len(man["files"]) if man else 0, "version": st["outputs_version"],
                    "done": st["outputs_version"] == st["version"]},
        "review": {"count": len(st["versions"]), "approved": bool(st["approval"]), "done": bool(st["approval"])},
    }
    cfg = r["config"].get("deal", {})
    return {"run_id": r["run_id"], "deal_id": cfg.get("id"), "board": cfg.get("board"), "as_of": cfg.get("as_of"),
            "issuer": (r["facts"].get("company_name") or {}).get("value") or cfg.get("issuer"),
            "version": st["version"], "current_version": st["current_version"], "viewing_old": st["viewing_old"],
            "stages": stages, "stale": stale, "conclusion": pol["conclusion"], "blocked": pol["blocked"],
            "block_reasons": pol.get("block_reasons", []), "approval": st["approval"], "makers": st["makers"]}


STARTED = dt.datetime.now(dt.UTC)


@app.get("/api/health")
def health() -> dict:
    return {"ok": True, "run": (VAR / "runs" / "latest.json").exists(), "environment": ENV_LABEL,
            "data": "public + synthetic data only", "api_version": app.version, **ownership()}


@app.get("/health")
def health_detail(response: Response) -> dict:
    """Unauthenticated liveness and readiness for the status page and uptime checks: no document, user or run data."""
    checks = {"reference_run": (VAR / "runs" / "latest.json").exists()}
    try:
        checks["audit_chain"] = AuditChain.verify(AuditChain(VAR / "audit" / "audit.jsonl").events)[0]
    except Exception:  # noqa: BLE001 - reported as a failed check, never as internals
        checks["audit_chain"] = False
    try:
        probe = VAR / ".health"
        probe.write_text(_now_iso())
        checks["storage_writable"] = True
    except OSError:
        checks["storage_writable"] = False
    ok = all(checks.values())
    if not ok:
        response.status_code = 503
    return {"ok": ok, "checks": checks, "environment": ENV_LABEL, "data": "public + synthetic data only", **ownership(),
            "api_version": app.version, "commit": os.environ.get("TATHYA_COMMIT", "")[:12] or None,
            "started_at": STARTED.isoformat(timespec="seconds"),
            "uptime_s": int((dt.datetime.now(dt.UTC) - STARTED).total_seconds())}


def _now_iso() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds")


@app.get("/api/runs")
def runs(who: dict = Depends(current)) -> list[dict]:
    """IPO workspaces: the newest run of each deal, plus how many earlier runs it has."""
    store = _store()
    by_deal: dict[str, list[dict]] = collections.defaultdict(list)
    for s in state.list_runs(VAR):
        by_deal[s["deal_id"] or s["run_id"]].append(s)
    out = []
    for runs_ in by_deal.values():
        s = dict(runs_[0])
        acts = store.actions(s["run_id"])
        cur = state.current_version(acts)
        approved = state.approval_for(acts, cur) is not None
        s.update(version=cur, earlier_runs=[r["run_id"] for r in runs_[1:6]], earlier_count=len(runs_) - 1,
                 approved=approved, status="Approved" if approved else "In review")
        out.append(s)
    for job in list(JOBS.values()):  # uploads still being read show as their own deal, "Extracting"
        if job.get("status") in ("running", "queued"):
            out.append({"run_id": None, "job_id": job["id"], "deal_id": job["id"], "issuer": job["file"],
                        "board": job["board"], "as_of": job["as_of"],
                        "status": "Extracting" if job["status"] == "running" else "Queued", "stage": job.get("stage"),
                        "started_at": job["created"]})
    return sorted(out, key=lambda s: s.get("run_id") or "~", reverse=True)


@app.get("/api/deals")  # kept for older clients and the eval harness: the reference deal only
def deals(who: dict = Depends(current)) -> list[dict]:
    run = _view(None, None)
    facts = [f for f in run["facts"].values() if f.get("value") is not None]
    conf = sum(f.get("confidence", 0) for f in facts) / len(facts) if facts else 0
    open_exc = sum(1 for e in run["exceptions"] if e["status"] == "open")
    status = ("Approved (draft for IC)" if run["state"]["approval"] else "Blocked" if run["policy"]["blocked"]
              else "Needs review" if open_exc else "Ready")
    cfg = run["config"].get("deal", {})
    return [{"id": cfg.get("id"), "issuer": run["facts"].get("company_name", {}).get("value") or cfg.get("issuer"),
             "board": cfg.get("board"), "as_of": cfg.get("as_of"), "run_id": run["run_id"], "started_at": run["started_at"],
             "status": status, "conclusion": run["policy"]["conclusion"], "open_exceptions": open_exc,
             "exceptions": len(run["exceptions"]), "facts": len(facts), "metrics": len(run["metrics"]),
             "avg_confidence": round(conf, 3), "synthetic_limits": bool(run["proposal"].get("synthetic")),
             "policy_version": run["policy"]["version"], "seconds": run["seconds"], "version": run["state"]["version"]}]


@app.get("/api/run")
def get_run(run: str | None = None, v: int | None = None, who: dict = Depends(current)) -> dict:
    return _view(run, v, who)


@app.get("/api/anchor-quality")
def anchor_quality_view(run: str | None = None, v: int | None = None, who: dict = Depends(current)) -> dict:
    """Anchor quality on the effective run (reviewer corrections applied): category mix, top-15 AMC and large global
    allocator participation, lock-in expiry, cited summary lines. Public data only; descriptive, not a score."""
    from tathya.analysis.anchors import anchor_quality
    return anchor_quality(_view(run, v, who)) or {"investors": [], "lines": [], "note": "no anchor allocation table in this run"}


@app.get("/api/valuation-indicator")
def valuation_indicator_view(run: str | None = None, v: int | None = None, who: dict = Depends(current)) -> dict:
    """Relative valuation at the upper band against the RHP's listed peers, banded by config/valuation_indicator.yaml.
    An indicator with stated thresholds, never a recommendation."""
    from tathya.analysis.valuation import valuation_indicator
    return valuation_indicator(_view(run, v, who)) or {}


@app.get("/api/summary")
def run_summary(run: str | None = None, v: int | None = None, who: dict = Depends(current)) -> dict:
    """The rail and header for one run at one version: counts per stage, done ticks, stale items, conclusion."""
    return summary_of(_view(run, v, who))


@app.get("/api/exceptions")
def list_exceptions(run: str | None = None, v: int | None = None, who: dict = Depends(current)) -> dict:
    items = exceptions_view(_view(run, v, who))
    counts = {k: sum(1 for e in items if e["kind"] == k and e["status"] == "open") for k in EXC_TYPES}
    return {"items": items, "types": EXC_TYPES, "open_by_type": counts,
            "open": sum(1 for e in items if e["status"] == "open"), "resolved": sum(1 for e in items if e["status"] != "open")}


@app.get("/api/documents")
def documents(run: str | None = None, who: dict = Depends(current)) -> dict:
    """Task 1 register with source-hierarchy rank and parse result per document, plus documents uploaded to this run."""
    r = _view(run, None, who)
    docs = [{**d, "parse": _parse_stats(d)} | ({"confidentiality": "Restricted"} if is_restricted(d) else {})
            for d in r["documents"]]
    from tathya.ingest.registry import HIERARCHY, sha256_file

    templates = []
    board = (r["config"].get("deal") or {}).get("board", "mainboard")
    for kind, rel in (r["config"].get("templates") or {}).items():
        if isinstance(rel, dict):  # per-board templates: the one this deal uses
            rel = rel.get(board) or rel.get("mainboard")
        p = ROOT / rel if rel else None
        if p and p.is_file():
            templates.append({"filename": p.name, "doc_type": f"{kind}_template", "confidentiality": "Internal",
                              "source_owner": "AU DCM (template)", "sha256": sha256_file(p), "hierarchy_rank": None,
                              "bytes": p.stat().st_size})
    ranks: dict[int, list[str]] = {}
    for k, v in HIERARCHY.items():
        ranks.setdefault(v, []).append(k)
    return {"documents": sorted(docs, key=lambda d: (d.get("hierarchy_rank") or 99, d["filename"])),
            "uploads": _uploads(r["run_id"]), "templates": templates, "masked": r.get("masked"),
            "hierarchy": [{"rank": k, "kinds": sorted(v)} for k, v in sorted(ranks.items())]}


@app.get("/api/facts/{field_id}/history")
def fact_history(field_id: str, run: str | None = None, who: dict = Depends(current)) -> list[dict]:
    r = _load(run)
    return [a.__dict__ for a in _store().versions(r["run_id"], field_id)]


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


def _doc_path(doc_id: str, run: str | None) -> pathlib.Path:
    d = next((x for x in _load(run)["documents"] if x["doc_id"] == doc_id), None)
    if d is None:
        raise HTTPException(404, "unknown document")
    p = VAR / "store" / "originals" / f"{d['sha256']}{pathlib.Path(d['filename']).suffix.lower()}"
    if not p.exists():
        raise HTTPException(404, "original not in store")
    return p


PAGE_SIZES = {"s": 0.6, "l": 1.5}  # thumbnail and reading size: each rendered once, then served from disk


def _page_file(path: pathlib.Path, page: int, size: str) -> bytes:
    zoom = PAGE_SIZES[size]
    cache = VAR / "cache" / "pages" / path.stem
    f = cache / f"{page}-{size}.png"
    if f.exists():
        return f.read_bytes()
    png, _, _ = _page_png(str(path), page, zoom)
    cache.mkdir(parents=True, exist_ok=True)
    tmp = f.with_suffix(f".{uuid.uuid4().hex}.tmp")
    tmp.write_bytes(png)
    tmp.replace(f)
    return png


@app.get("/api/docs/{doc_id}/pages/{page}.png")
def page_png(doc_id: str, page: int, size: str = "l", zoom: float | None = None, run: str | None = None,
             who: dict = Depends(current)) -> Response:
    d = next((x for x in _load(run)["documents"] if x["doc_id"] == doc_id), None)
    if d is not None and is_restricted(d) and not can_see_restricted(who):
        raise HTTPException(403, "restricted document")
    path = _doc_path(doc_id, run)
    if zoom is not None:  # older clients
        png, _, _ = _page_png(str(path), page, round(max(0.5, min(zoom, 3.0)), 2))
    else:
        png = _page_file(path, page, size if size in PAGE_SIZES else "l")
    return Response(png, media_type="image/png", headers={"Cache-Control": "private, max-age=86400, immutable"})


@app.get("/api/docs/{doc_id}/pages/{page}")
def page_meta(doc_id: str, page: int, run: str | None = None, who: dict = Depends(current)) -> dict:
    d = next((x for x in _load(run)["documents"] if x["doc_id"] == doc_id), None)
    if d is not None and is_restricted(d) and not can_see_restricted(who):
        raise HTTPException(403, "restricted document")
    _, w, h = _page_png(str(_doc_path(doc_id, run)), page, 1.5)
    return {"doc_id": doc_id, "page": page, "width": w, "height": h}


# ---------------------------------------------------------------- reviewer actions (each names its run)
class Correct(BaseModel):
    value: str = Field(max_length=4000)
    reason: str = Field(max_length=1000)


class Reason(BaseModel):
    reason: str = Field(default="", max_length=1000)


class Approve(BaseModel):
    reason: str = Field(default="", max_length=1000)
    version: int | None = Field(default=None, ge=1)  # the version the approver was shown


class Resolve(BaseModel):
    field_id: str = Field(max_length=120)
    value: str = Field(max_length=4000)
    reason: str = Field(max_length=1000)


class SectionStatus(BaseModel):
    status: str = Field(max_length=20)
    reason: str = Field(default="", max_length=1000)


class TimingIn(BaseModel):
    subject: str = Field(max_length=40)
    payload: dict = Field(default_factory=dict)


class Comment(BaseModel):
    subject: str = Field(max_length=200)
    text: str = Field(max_length=2000)


def _act(fn, *a, **kw) -> dict:
    with _lock:
        try:
            return fn(*a, **kw).__dict__
        except ReviewError as e:
            msg = str(e)
            code = 403 if ("may not" in msg or "maker-checker" in msg) else 409 if msg.startswith("stale") else 422
            raise HTTPException(code, msg) from None


def _with_impact(act: dict, run_id: str, who: dict, changed: set[str]) -> dict:
    """The action, the version it created, and what is now stale (this change, and everything since the last
    recompute) in calculations, policy checks, IC-note sections and IPO Working tabs."""
    from tathya.outputs.build import Ctx, _sections

    store = _store()
    eff = state.effective(_load(run_id), store, VAR)
    secs = _sections(Ctx(eff, store))
    since = set(eff["state"]["stale"]["changed_fields"])
    return {**act, "version": eff["state"]["current_version"], "impact": stale_impact(eff, changed, secs),
            "stale": stale_impact(eff, since, secs)}


@app.get("/api/impact")
def impact_preview(subject: str, run: str | None = None, who: dict = Depends(current)) -> dict:
    """What would turn STALE if this field changed: shown before a reviewer resolves or corrects it."""
    from tathya.outputs.build import Ctx, _sections

    store = _store()
    eff = state.effective(_load(run), store, VAR)
    out = stale_impact(eff, {subject}, _sections(Ctx(eff, store)))
    if not can_see_restricted(who):
        out["metrics"] = [m for m in out["metrics"] if not m.startswith(RESTRICTED_METRICS)]
        out["rules"] = [x for x in out["rules"] if x not in RESTRICTED_RULES and not x.startswith("RBI_")]
    return out


@app.post("/api/facts/{field_id}/correct")
def correct(field_id: str, body: Correct, run: str | None = None, who: dict = Depends(current)) -> dict:
    r = _load(run)
    act = _act(_store().correct, r, field_id, body.value, body.reason, who["user"], who["role"])
    return _with_impact(act, r["run_id"], who, {field_id})


@app.post("/api/facts/{field_id}/accept")
def accept(field_id: str, run: str | None = None, who: dict = Depends(current)) -> dict:
    return _act(_store().accept, _load(run), field_id, who["user"], who["role"])


@app.post("/api/facts/{field_id}/na")
def mark_na(field_id: str, body: Reason, run: str | None = None, who: dict = Depends(current)) -> dict:
    r = _load(run)
    act = _act(_store().mark_na, r, field_id, body.reason, who["user"], who["role"])
    return _with_impact(act, r["run_id"], who, {field_id})


@app.post("/api/exceptions/{exc_id}/resolve")
def resolve(exc_id: str, body: Resolve, run: str | None = None, who: dict = Depends(current)) -> dict:
    r = _load(run)
    act = _act(_store().resolve_conflict, r, exc_id, body.field_id, body.value, body.reason, who["user"], who["role"])
    return _with_impact(act, r["run_id"], who, {body.field_id})


@app.post("/api/sections/{name}/status")
def section_status(name: str, body: SectionStatus, run: str | None = None, who: dict = Depends(current)) -> dict:
    return _act(_store().section_status, _load(run), name, body.status, who["user"], who["role"], body.reason)


class Narrative(BaseModel):
    text: str = Field(min_length=1, max_length=4000)
    reason: str = Field(min_length=5, max_length=1000)


@app.post("/api/sections/{name}/narrative")
def section_narrative(name: str, body: Narrative, run: str | None = None, who: dict = Depends(current)) -> dict:
    r = _load(run)
    from tathya.outputs.build import Ctx, _sections

    if name not in {s["name"] for s in _sections(Ctx(state.effective(r, _store(), VAR), _store()))}:
        raise HTTPException(404, "unknown section")
    return _act(_store().narrative, r, name, body.text, body.reason, who["user"], who["role"])


@app.post("/api/comments")
def comment(body: Comment, run: str | None = None, who: dict = Depends(current)) -> dict:
    return _act(_store().comment, _load(run), body.subject, body.text, who["user"], who["role"])


@app.post("/api/approve")
def approve(body: Approve, run: str | None = None, who: dict = Depends(current)) -> dict:
    return _act(_store().approve, _load(run), who["user"], who["role"], body.reason, version=body.version)


@app.get("/api/actions")
def actions(run: str | None = None, who: dict = Depends(current)) -> list[dict]:
    return [a.__dict__ for a in _store().actions(_load(run)["run_id"])]


# ---------------------------------------------------------------- find a NOT FOUND field with the model
def _gateway():
    from tathya.llm.gateway import ModelGateway
    return ModelGateway()


@app.post("/api/facts/{field_id}/find")
def find_with_model(field_id: str, run: str | None = None, who: dict = Depends(current)) -> dict:
    """Ask the model for one NOT FOUND field, on the run's PUBLIC RHP pages only. The answer (quote checked against the
    page) goes into the review queue; it never changes a value."""
    _role(who, "analyst", "reviewer")
    r = _load(run)
    f = r["facts"].get(field_id)
    if f is None:
        raise HTTPException(404, "unknown field")
    if f.get("value") is not None:
        raise HTTPException(409, "this field already has a value; the model is asked only for NOT FOUND fields")
    from tathya.extract.llm import GAP_FIELDS, llm_gap_fill

    if field_id not in GAP_FIELDS:
        raise HTTPException(422, "the model path does not cover this field; locate it in the RHP by hand")
    rhps = [d for d in r["documents"] if d["doc_type"] == "rhp" and d["confidentiality"] == "Public"]
    if not rhps:
        raise HTTPException(403, "only Public documents are given to the model; this run has no Public RHP")
    gw = _gateway()
    if not gw.enabled:
        raise HTTPException(503, "the model path is off in this environment; nothing was sent")
    LIMITER.take(f"model:{who['user']}", *LIMITS["model"])
    from tathya.extract.common import Doc
    from tathya.ingest.parse import parse_pdf
    from tathya.models import DocumentRecord

    d = rhps[0]
    path = VAR / "store" / "originals" / f"{d['sha256']}.pdf"
    doc = Doc(DocumentRecord.model_validate(d), parse_pdf(path, VAR / "cache", d["sha256"], ocr=True), str(path))
    gap, stats = llm_gap_fill([(doc, [])], set(), gw, max_calls=1, log=lambda *a: None, only={field_id})
    rec = next((x for _, rs in gap for x in rs if x.field_id == field_id), None)
    answer = {"value": None if rec is None or rec.value is None else str(rec.value),
              "page": rec.source.page if rec and rec.source else None,
              "quote": rec.source.snippet if rec and rec.source else None,
              "quote_verified": bool(rec and rec.validation_status.value not in ("rejected", "not_found")),
              "status": "MANUAL REVIEW" if rec and rec.value is not None else "NOT FOUND",
              "provider": gw.provider, "model": gw.model, "document": d["filename"],
              "pages_sent": sorted(set(stats.get("pages_sent", []))), "error": stats.get("fallback")}
    act = _act(_store().suggest, r, field_id, answer, who["user"], who["role"])
    return {"field_id": field_id, "suggestion": answer, "action": act["seq"]}


def _job_for_run(run_id: str) -> dict | None:
    """The analysis job that produced a run (uploaded RHPs only), for its upload time and stage timings."""
    for j in JOBS.values():
        if j.get("run_id") == run_id:
            return j
    d = VAR / "analyses"
    for f in d.glob("*/job.json") if d.exists() else []:
        j = json.loads(f.read_text())
        if j.get("run_id") == run_id:
            return j
    return None


@app.get("/api/clock")
def clock(run: str | None = None, who: dict = Depends(current)) -> dict:
    """Time to IC-ready for one deal (DECISIONS 54): upload to first approval of the current version, machine stage
    times, and active reviewer time per stage from the action log."""
    from tathya.review.clock import deal_clock

    r = _load(run)
    acts = _store().actions(r["run_id"])
    return {"run_id": r["run_id"], **deal_clock(r, acts, _job_for_run(r["run_id"]),
                                                current_version=state.current_version(acts))}


@app.get("/api/pipeline")
def pipeline_view(who: dict = Depends(current)) -> dict:
    """Every deal with its journey stage (the first stage not done), open exceptions and its IC-ready clock (brief 7.2)."""
    from tathya.review.clock import deal_clock

    order = ["documents", "evidence", "exceptions", "analysis", "policy", "outputs", "review"]
    deals = []
    for d in runs(who):
        if not d.get("run_id"):
            deals.append({**d, "stage": "queued" if d["status"] == "Queued" else "extracting", "clock": None})
            continue
        s = summary_of(_view(d["run_id"], None, who))
        acts = _store().actions(d["run_id"])
        c = deal_clock(_load(d["run_id"]), acts, _job_for_run(d["run_id"]), current_version=state.current_version(acts))
        stage = next((k for k in order if not s["stages"][k]["done"]), "ic_ready")
        deals.append({"run_id": d["run_id"], "issuer": s["issuer"], "board": s["board"], "version": s["version"],
                      "status": d["status"], "stage": stage, "open_exceptions": s["stages"]["exceptions"]["count"],
                      "needs_review": s["stages"]["evidence"]["needs_review"], "conclusion": s["conclusion"],
                      "clock": {k: c[k] for k in ("state", "started_at", "ic_ready_at", "elapsed_seconds",
                                                   "machine_seconds", "review_active_seconds")}})
    return {"stages": ["queued", "extracting", *order, "ic_ready"], "deals": deals}


class AskIn(BaseModel):
    question: str = Field(min_length=3, max_length=500)


@app.post("/api/ask")
def ask_tathya(body: AskIn, run: str | None = None, who: dict = Depends(current)) -> dict:
    """Ask TATHYA (DECISIONS 52): a question about this deal, answered only from its verified facts and computed
    metrics, with record citations, or refused. The model never calculates, decides or changes a value; code checks
    every answer's citations and numbers before it is shown. Records come from the view this role may see."""
    from tathya.llm.ask import ask
    from tathya.models import DocumentRecord

    r = _view(run, None, who)
    gw = _gateway()
    if not gw.enabled:
        raise HTTPException(503, "the model path is off in this environment; nothing was sent")
    LIMITER.take(f"model:{who['user']}", *LIMITS["model"])
    docs = [DocumentRecord.model_validate(d) for d in r["documents"] if not d.get("masked")]
    try:
        out = ask(body.question, r, gw, docs)
    except Exception as e:  # noqa: BLE001 - a model failure is reported, never a 500
        out = {"refusal": "unavailable", "answer": None, "citations": [], "why": type(e).__name__}
    AuditChain(VAR / "audit" / "audit.jsonl").append(
        actor=f"user:{who['user']}", action="ask_tathya", subject=r["run_id"], page_or_section="Ask TATHYA",
        after={"question": body.question, "refusal": out.get("refusal"),
               "citations": [c["id"] for c in out.get("citations", [])], "model": gw.model,
               "prompt_version": out.get("prompt_version"), "records_sent": out.get("records_sent")},
        reason="question answered from the deal's records only; no value changed", version=1)
    return out


# ---------------------------------------------------------------- IC note, regenerate & outputs (stamped)
@app.get("/api/note")
def note(run: str | None = None, v: int | None = None, who: dict = Depends(current)) -> dict:
    """IC-note section model (same builder as the .docx) for the run at a version."""
    from tathya.outputs.build import Ctx, _sections, section_completeness

    r = _view(run, v, who)
    secs = _sections(Ctx(r, _store()))
    return {"sections": secs, "completeness": section_completeness(secs), "policy": r["policy"], "state": r["state"]}


@app.post("/api/regenerate")
def regenerate(run: str | None = None, who: dict = Depends(current)) -> dict:
    """Recompute calculations and policy checks for the current version, then rebuild every output from that state,
    stamped with run ID, version and approval."""
    _role(who, "analyst", "reviewer", "approver")
    from tathya.outputs.build import build_all

    r = _load(run)
    rid = r["run_id"]
    with _lock:
        store = _store()
        acts = store.actions(rid)
        cur = state.current_version(acts)
        state.derive(r, acts, cur, VAR)
        eff = state.effective(r, store, VAR, cur)
        outdir = state.outputs_dir(VAR, rid, cur)
        approval = state.approval_for(acts, cur)
        res = build_all(run=eff, outdir=outdir, var=VAR, pdf=True, stamp={"run_id": rid, "version": cur, "approval": approval},
                        update_latest=rid == _latest_id())  # var/outputs/latest follows the reference deal only
        man = state.write_manifest(outdir, rid, cur, approval)
        storage.upload_outputs(rid, cur, [outdir / f["name"] for f in man["files"]])  # private S3 on AWS; no-op locally
    AuditChain(VAR / "audit" / "audit.jsonl").append(
        actor=f"user:{who['user']}", action="regenerate_outputs", subject=rid, page_or_section=f"{rid} v{cur}",
        after={"version": cur, "files": [f["name"] for f in man["files"]], "approved": bool(approval)},
        reason="recomputed calculations and policy checks for this version; outputs rebuilt and stamped", version=1)
    return {"run_id": rid, "version": cur, "completeness": res["completeness"], "files": man["files"],
            "approval": approval}


@app.get("/api/outputs")
def outputs(run: str | None = None, who: dict = Depends(current)) -> dict:
    rid = _load(run)["run_id"]
    man = state.outputs_manifest(VAR, rid)
    return man or {"run_id": rid, "version": None, "files": []}


@app.get("/api/outputs/{name}")
def output_file(name: str, run: str | None = None, who: dict = Depends(current)) -> FileResponse:
    rid = _load(run)["run_id"]
    man = state.outputs_manifest(VAR, rid)
    if not man or name not in {f["name"] for f in man["files"]}:
        raise HTTPException(404, "not found")
    d = state.outputs_dir(VAR, rid, man["version"]).resolve()
    p = (d / name).resolve()
    if p.parent != d or not p.is_file():
        raise HTTPException(404, "not found")
    return FileResponse(p, filename=p.name.replace("_", " "))


@app.get("/api/outputs/{name}/link")
def output_link(name: str, run: str | None = None, who: dict = Depends(current)) -> dict:
    """A short-lived pre-signed URL for one generated file in the private bucket (AWS). 404 when S3 is not in use:
    the client then downloads through /api/outputs/{name}."""
    rid = _load(run)["run_id"]
    man = state.outputs_manifest(VAR, rid)
    if not man or name not in {f["name"] for f in man["files"]} or not storage.bucket():
        raise HTTPException(404, "not found")
    return {"url": storage.presigned(rid, man["version"], name), "expires_in": storage.PRESIGN_SECONDS}


@app.post("/api/runs")
def new_run(who: dict = Depends(current)) -> dict:
    """Re-run the reference deal's pipeline over inputs/ (deterministic)."""
    _role(who, "analyst", "reviewer")
    from tathya.pipeline import run as run_pipeline

    with _lock:
        r = run_pipeline(use_llm=False, log=lambda *a: None)
    return {"run_id": r.run_id, "facts": len(r.facts), "exceptions": len(r.exceptions.items), "conclusion": r.policy.conclusion}


# ---------------------------------------------------------------- analyse a new RHP (upload → staged run)
MAX_UPLOAD = int(os.environ.get("TATHYA_MAX_UPLOAD_MB", "64")) * 1024 * 1024
MAX_PAGES = int(os.environ.get("TATHYA_MAX_PAGES", "1200"))
STAGES = ["register", "parse", "locate", "extract", "verify", "calculate", "policy", "draft"]


class Cancelled(Exception):
    pass
JOBS: dict[str, dict] = {}
# Batch processing (brief 7.2): at most this many analyses parse at once; the rest wait as "queued" in upload order.
ANALYSIS_SLOTS = threading.BoundedSemaphore(max(1, int(os.environ.get("TATHYA_ANALYSIS_WORKERS", "2"))))
_SAFE_NAME = re.compile(r"[^A-Za-z0-9._ -]+")


def _job_dir(job_id: str) -> pathlib.Path:
    return VAR / "analyses" / job_id


def _save_job(job: dict) -> None:
    _job_dir(job["id"]).mkdir(parents=True, exist_ok=True)
    (_job_dir(job["id"]) / "job.json").write_text(json.dumps(job, indent=1))


def _coverage(facts: dict) -> dict:
    vals = list(facts.values())
    found = [f for f in vals if f.value is not None]
    return {"fields": len(vals), "found": len(found),
            "to_review": sum(1 for f in found if f.validation_status.value != "verified"),
            "not_found": len(vals) - len(found)}


def _draft_outputs(run_id: str) -> None:
    """Version 1 files for a new appraisal (no PDF here: LibreOffice is slow and optional; Regenerate adds it)."""
    from tathya.outputs.build import build_all

    r = _load(run_id)
    store = _store()
    with _lock:
        eff = state.effective(r, store, VAR, 1)
        outdir = state.outputs_dir(VAR, run_id, 1)
        build_all(run=eff, outdir=outdir, var=VAR, pdf=False, stamp={"run_id": run_id, "version": 1, "approval": None},
                  update_latest=False)
        state.write_manifest(outdir, run_id, 1, None)
    AuditChain(VAR / "audit" / "audit.jsonl").append(actor="system:analysis", action="regenerate_outputs", subject=run_id,
                                                     page_or_section=f"{run_id} v1", reason="first draft of a new appraisal")


def _analyse(job: dict, inputs: pathlib.Path, cfg: dict) -> None:
    job["status"] = "queued"
    _save_job(job)
    with ANALYSIS_SLOTS:
        if job.get("cancel"):
            job.update(status="cancelled", error="cancelled while queued; nothing was read")
            _save_job(job)
            return
        job["status"] = "running"
        job["queued_s"] = round(time.time() - dt.datetime.fromisoformat(job["created"]).timestamp(), 1)
        _analyse_now(job, inputs, cfg)


def _analyse_now(job: dict, inputs: pathlib.Path, cfg: dict) -> None:
    from tathya.pipeline import run as run_pipeline

    t0 = time.perf_counter()
    job["t0_epoch"] = time.time()  # lets the page run its own clock between polls
    # parse results are cached by SHA-256: a re-uploaded RHP skips parsing, so its time is not a cold-start time
    job["parse_cached"] = (VAR / "cache" / f"{job['sha256']}.pages.json").exists()

    seen: dict[str, dict] = {}

    def progress(stage: str, detail: str = "", records: list | None = None) -> None:
        if job.get("cancel") and stage != "draft":  # once the run is saved, it finishes
            raise Cancelled
        now = round(time.perf_counter() - t0, 2)
        if stage == "verified":  # live rows and counts; NOT FOUND is only known when every document is read
            for r in records or []:
                if r["value"] is not None:
                    seen[r["field_id"]] = {**r, "value": str(r["value"])}
            rows = list(seen.values())
            newest = [{**r, "value": r["value"] if len(r["value"]) <= 80 else r["value"][:77] + "…"} for r in rows[::-1]]
            job["live"] = {"verified": sum(1 for r in rows if r["status"] == "verified"),
                           "needs_review": sum(1 for r in rows if r["status"] != "verified"),
                           "rows": newest[:40]}
            _save_job(job)
            return
        if stage not in STAGES:
            return
        for s in job["stages"]:
            if s["stage"] == stage and s["started_s"] is None:
                s["started_s"] = now
            if s["started_s"] is not None and s.get("ended_s") is None and s["stage"] != stage:
                s["ended_s"] = now
        job["stage"] = stage
        job.setdefault("details", {}).setdefault(stage, [])
        if detail and detail not in job["details"][stage]:
            job["details"][stage].append(detail)
        _save_job(job)

    try:
        progress("register", job["file"])
        res = run_pipeline(inputs=inputs, use_llm=False, log=lambda *a: None, cfg=cfg, var=VAR, progress=progress,
                           save_latest=False, origin="analysis")
        progress("draft")
        try:
            _draft_outputs(res.run_id)
        except Exception:  # noqa: BLE001 - the run is saved; files can still be built with Regenerate
            log.exception("draft outputs for %s failed", res.run_id)
            job["draft_error"] = "the first draft files could not be built; use Regenerate on Outputs"
        for s in job["stages"]:
            if s["started_s"] is not None and s.get("ended_s") is None:
                s["ended_s"] = round(time.perf_counter() - t0, 2)
        job.update(status="done", run_id=res.run_id, coverage=_coverage(res.facts), seconds=round(time.perf_counter() - t0, 2),
                   pipeline_seconds=round(res.seconds, 2), conclusion=res.policy.conclusion, stage=None)
    except Cancelled:
        job.update(status="cancelled", error=f"cancelled during '{job.get('stage')}'; nothing was saved as a run")
    except Exception:  # noqa: BLE001 - the user sees which stage failed, never the internals
        log.exception("analysis %s failed", job["id"])
        job.update(status="failed", error=f"the analysis stopped during '{job.get('stage') or 'start'}'")
    _save_job(job)


# ---------------------------------------------------------------- documents added to a run (PDF, XLSX, DOCX only)
DOC_KINDS = {".pdf": b"%PDF-", ".xlsx": b"PK\x03\x04", ".docx": b"PK\x03\x04"}
OOXML_MAIN = {".xlsx": "xl/workbook.xml", ".docx": "word/document.xml"}
MAX_UNZIPPED = 256 * 1024 * 1024  # a spreadsheet or Word file larger than this unpacked is refused (zip bomb)


def _uploads_path(run_id: str) -> pathlib.Path:
    return VAR / "runs" / f"{run_id}.uploads.jsonl"


def _uploads(run_id: str) -> list[dict]:
    p = _uploads_path(run_id)
    return [json.loads(x) for x in p.read_text().splitlines() if x.strip()] if p.exists() else []


def validate_document(name: str, data: bytes) -> dict:
    """Content checks, not only the extension: signature, structure, page and size caps. Raises 413/415/422."""
    import zipfile

    ext = pathlib.Path(name).suffix.lower()
    if ext not in DOC_KINDS:
        raise HTTPException(415, "PDF, XLSX or DOCX only")
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, f"file exceeds {MAX_UPLOAD // (1024 * 1024)} MB")
    if not data.startswith(DOC_KINDS[ext]):
        raise HTTPException(415, f"{ext[1:].upper()} only: the file does not start with a {ext[1:].upper()} signature")
    if ext == ".pdf":
        import pymupdf

        try:
            with pymupdf.open(stream=data, filetype="pdf") as pdf:
                pages = pdf.page_count
        except Exception:  # noqa: BLE001 - any parse failure is a bad file
            raise HTTPException(422, "the PDF could not be read") from None
        if pages > MAX_PAGES:
            raise HTTPException(422, f"too many pages: {pages} (limit {MAX_PAGES})")
        return {"pages": pages}
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            infos = z.infolist()
            names = {i.filename for i in infos}
            if "[Content_Types].xml" not in names or OOXML_MAIN[ext] not in names:
                raise HTTPException(415, f"not a valid {ext[1:].upper()} file")
            if len(infos) > 5000 or sum(i.file_size for i in infos) > MAX_UNZIPPED:
                raise HTTPException(422, "the file unpacks to too much data")
            if ext == ".xlsx" and any(n.lower().endswith("vbaproject.bin") for n in names):
                raise HTTPException(415, "macro-enabled workbooks are not accepted")
    except zipfile.BadZipFile:
        raise HTTPException(415, f"not a valid {ext[1:].upper()} file") from None
    return {"pages": None}


@app.post("/api/documents")
async def add_document(request: Request, file: UploadFile = File(...), doc_type: str = Form("other"),
                       source_owner: str = Form(""), confidentiality: str = Form("Public"), version_date: str = Form(""),
                       run: str | None = None, who: dict = Depends(current)) -> dict:
    """Register one more document with a run (the run's own extraction is not changed: originals are immutable and
    a new appraisal is a new run). Stored read-only by checksum, recorded with who added it, audited."""
    _role(who, "analyst", "reviewer")
    LIMITER.take(f"upload:{who['user']}", *LIMITS["upload"])
    r = _load(run)
    if confidentiality not in ("Public", "Internal", "Confidential", "Restricted"):
        raise HTTPException(422, "confidentiality must be Public, Internal, Confidential or Restricted")
    if not re.fullmatch(r"[a-z_]{2,40}", doc_type):
        raise HTTPException(422, "invalid document type")
    if version_date:
        try:
            dt.date.fromisoformat(version_date)
        except ValueError:
            raise HTTPException(422, "version date must be YYYY-MM-DD") from None
    name = _SAFE_NAME.sub("_", pathlib.Path(file.filename or "document").name).strip(" .") or "document"
    data = await file.read(MAX_UPLOAD + 1)
    meta = validate_document(name, data)
    import hashlib

    from tathya.eval.splits import HeldOutError, assert_unlocked

    sha = hashlib.sha256(data).hexdigest()
    try:
        assert_unlocked(pathlib.Path(name), "ingestion", sha)
    except HeldOutError:
        raise HTTPException(422, "this file is a locked held-out RHP") from None
    from tathya.ingest.registry import HIERARCHY

    dest = VAR / "store" / "originals" / f"{sha}{pathlib.Path(name).suffix.lower()}"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        dest.chmod(0o444)
    rec = {"doc_id": f"DOC-{sha[:10]}", "filename": name, "doc_type": doc_type, "version_date": version_date or None,
           "source_owner": source_owner[:120] or f"uploaded by {who['user']}", "confidentiality": confidentiality,
           "sha256": sha, "ingested_at": _now_iso(), "pages": meta["pages"], "bytes": len(data),
           "hierarchy_rank": HIERARCHY.get(doc_type, 9), "added_by": who["user"], "status": "registered"}
    with _lock, _uploads_path(r["run_id"]).open("a") as fh:
        fh.write(json.dumps(rec) + "\n")
    AuditChain(VAR / "audit" / "audit.jsonl").append(
        actor=f"user:{who['user']}", action="document_registered", subject=rec["doc_id"],
        page_or_section=r["run_id"], after={"file": name, "sha256": sha, "type": doc_type, "confidentiality": confidentiality},
        reason="added to the run's register", version=1)
    return rec


SNAPSHOT_STALE_HOURS = float(os.environ.get("TATHYA_SNAPSHOT_STALE_HOURS", "24"))


def _snapshots_path(run_id: str) -> pathlib.Path:
    return VAR / "runs" / f"{run_id}.snapshots.jsonl"


def _snapshot_records(run_id: str) -> list[dict]:
    """Snapshot events in order: added, approved. Folded into one record per snapshot."""
    p = _snapshots_path(run_id)
    snaps: dict[str, dict] = {}
    if p.exists():
        for line in p.read_text().splitlines():
            if not line.strip():
                continue
            ev = json.loads(line)
            if ev["event"] == "added":
                snaps[ev["snap_id"]] = {k: v for k, v in ev.items() if k != "event"} | {"approved_by": None, "approved_at": None}
                for other in snaps.values():  # a refresh supersedes the earlier capture of the same source
                    if other["snap_id"] != ev["snap_id"] and other["source"] == ev["source"] and not other.get("superseded_by"):
                        other["superseded_by"] = ev["snap_id"]
            elif ev["event"] == "approved" and ev["snap_id"] in snaps:
                snaps[ev["snap_id"]] |= {"approved_by": ev["by"], "approved_at": ev["at"]}
    return list(snaps.values())


def snapshots_view(run_id: str, now: dt.datetime | None = None) -> dict:
    now = now or dt.datetime.now(dt.UTC)
    items = []
    for s_ in _snapshot_records(run_id):
        age = (now - dt.datetime.fromisoformat(s_["retrieved_at"].replace("Z", "+00:00"))).total_seconds() / 3600
        items.append(s_ | {"age_hours": round(age, 1), "stale": (not s_["static"]) and age > SNAPSHOT_STALE_HOURS,
                           "used": bool(s_["approved_by"]) and not s_.get("superseded_by")})
    return {"stale_after_hours": SNAPSHOT_STALE_HOURS, "items": items}


@app.get("/api/snapshots")
def get_snapshots(run: str | None = None, who: dict = Depends(current)) -> dict:
    r = _load(run)
    return snapshots_view(r["run_id"])


@app.post("/api/snapshots")
async def add_snapshot(file: UploadFile = File(...), source: str = Form(...), captures: str = Form(...),
                       retrieved_at: str = Form(...), static: bool = Form(False), run: str | None = None,
                       who: dict = Depends(current)) -> dict:
    """Register a capture of changeable public data (an exchange page saved as PDF, a newspaper advertisement):
    stored read-only by checksum with its retrieval time. Not used until a second person approves it."""
    _role(who, "analyst", "reviewer")
    LIMITER.take(f"upload:{who['user']}", *LIMITS["upload"])
    r = _load(run)
    source, captures = source.strip()[:120], captures.strip()[:200]
    if len(source) < 3 or len(captures) < 3:
        raise HTTPException(422, "say where the capture is from and what it shows")
    try:
        when = dt.datetime.fromisoformat(retrieved_at.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(422, "retrieval time must be an ISO date and time") from None
    if when.tzinfo is None:
        when = when.replace(tzinfo=dt.UTC)
    if when > dt.datetime.now(dt.UTC) + dt.timedelta(minutes=5):
        raise HTTPException(422, "retrieval time is in the future")
    name = _SAFE_NAME.sub("_", pathlib.Path(file.filename or "capture").name).strip(" .") or "capture"
    data = await file.read(MAX_UPLOAD + 1)
    meta = validate_document(name, data)
    import hashlib

    sha = hashlib.sha256(data).hexdigest()
    dest = VAR / "store" / "originals" / f"{sha}{pathlib.Path(name).suffix.lower()}"
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        dest.chmod(0o444)
    rec = {"event": "added", "snap_id": f"SNP-{len(_snapshot_records(r['run_id'])) + 1:03d}-{sha[:6]}",
           "source": source, "captures": captures, "retrieved_at": when.astimezone(dt.UTC).isoformat().replace("+00:00", "Z"),
           "static": bool(static), "file": name, "sha256": sha, "pages": meta["pages"],
           "added_by": who["user"], "added_at": _now_iso()}
    with _lock, _snapshots_path(r["run_id"]).open("a") as fh:
        fh.write(json.dumps(rec) + "\n")
    AuditChain(VAR / "audit" / "audit.jsonl").append(
        actor=f"user:{who['user']}", action="snapshot_added", subject=rec["snap_id"], page_or_section=r["run_id"],
        after={"source": source, "captures": captures, "retrieved_at": rec["retrieved_at"], "sha256": sha},
        reason="market snapshot registered; awaits approval", version=1)
    return next(i for i in snapshots_view(r["run_id"])["items"] if i["snap_id"] == rec["snap_id"])


@app.post("/api/snapshots/{snap_id}/approve")
def approve_snapshot(snap_id: str, run: str | None = None, who: dict = Depends(current)) -> dict:
    """A reviewer or approver who did not add the capture approves it for use (maker ≠ checker)."""
    _role(who, "reviewer", "approver")
    r = _load(run)
    snap = next((s_ for s_ in _snapshot_records(r["run_id"]) if s_["snap_id"] == snap_id), None)
    if not snap:
        raise HTTPException(404, "unknown snapshot")
    if snap["approved_by"]:
        raise HTTPException(409, "already approved")
    if snap["added_by"] == who["user"]:
        raise HTTPException(403, "maker-checker: the person who added a snapshot cannot approve it")
    with _lock, _snapshots_path(r["run_id"]).open("a") as fh:
        fh.write(json.dumps({"event": "approved", "snap_id": snap_id, "by": who["user"], "at": _now_iso()}) + "\n")
    AuditChain(VAR / "audit" / "audit.jsonl").append(
        actor=f"user:{who['user']}", action="snapshot_approved", subject=snap_id, page_or_section=r["run_id"],
        after={"source": snap["source"], "sha256": snap["sha256"]}, reason="approved for use", version=1)
    return next(i for i in snapshots_view(r["run_id"])["items"] if i["snap_id"] == snap_id)


@app.post("/api/analyses")
async def analyse(request: Request, file: UploadFile = File(...), board: str = Form("mainboard"), as_of: str = Form(""),
                  confidentiality: str = Form("Public"), who: dict = Depends(current)) -> dict:
    """Upload one RHP (PDF only, size and page caps, quarantine) and run the pipeline on it in the background.
    Poll GET /api/analyses/{id} for the stage; the run opens as its own workspace."""
    _role(who, "analyst", "reviewer")
    LIMITER.take(f"upload:{who['user']}", *LIMITS["upload"])
    if board not in ("mainboard", "sme"):
        raise HTTPException(422, "board must be mainboard or sme")
    if confidentiality not in ("Public", "Internal", "Confidential", "Restricted"):
        raise HTTPException(422, "confidentiality must be Public, Internal, Confidential or Restricted")
    try:
        day = dt.date.fromisoformat(as_of) if as_of else dt.date.today()
    except ValueError:
        raise HTTPException(422, "as-of must be a date (YYYY-MM-DD)") from None
    name = _SAFE_NAME.sub("_", pathlib.Path(file.filename or "rhp.pdf").name).strip(" .") or "rhp.pdf"
    if not name.lower().endswith(".pdf"):
        raise HTTPException(415, "PDF only")
    data = await file.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        raise HTTPException(413, f"file exceeds {MAX_UPLOAD // (1024 * 1024)} MB")
    if not data.startswith(b"%PDF-"):
        raise HTTPException(415, "PDF only: the file does not start with a PDF signature")
    job_id = "ANL-" + dt.datetime.now(dt.UTC).strftime("%Y%m%dT%H%M%S") + "-" + uuid.uuid4().hex[:6]
    sub = "public" if confidentiality == "Public" else "private"
    inputs = _job_dir(job_id) / "inputs"
    dest = inputs / sub / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(data)
    import hashlib

    import pymupdf

    from tathya.eval.splits import HeldOutError
    from tathya.ingest.registry import QuarantineError, quarantine_check

    sha = hashlib.sha256(data).hexdigest()
    try:
        quarantine_check(dest)
        with pymupdf.open(dest) as pdf:
            pages = pdf.page_count
        if pages > MAX_PAGES:
            raise QuarantineError(f"too many pages: {pages} (limit {MAX_PAGES})")
    except (QuarantineError, HeldOutError) as e:
        import shutil

        shutil.rmtree(_job_dir(job_id), ignore_errors=True)
        reason = "this file is a locked held-out RHP" if isinstance(e, HeldOutError) else str(e)
        AuditChain(VAR / "audit" / "audit.jsonl").append(actor=f"user:{who['user']}", action="upload_rejected", subject=name,
                                                         after={"sha256": sha}, reason=reason, version=1)
        raise HTTPException(422, f"quarantine rejected the file: {reason}") from None
    except Exception:  # noqa: BLE001 - unreadable PDF
        import shutil

        shutil.rmtree(_job_dir(job_id), ignore_errors=True)
        raise HTTPException(422, "quarantine rejected the file: not a readable PDF") from None
    meta = {"kind": "rhp", "source_owner": f"uploaded by {who['user']}", "confidentiality": confidentiality}
    if sub == "public":
        (inputs / "public" / "manifest.json").write_text(json.dumps([{"file": name, **meta}]))
    else:
        dest.with_name(name + ".meta.json").write_text(json.dumps({"source_owner": meta["source_owner"], "doc_type": "rhp",
                                                                   "confidentiality": confidentiality}))
    from tathya.pipeline import _load_config

    cfg = _load_config()
    cfg = {**cfg, "deal": {**cfg.get("deal", {}), "id": job_id, "issuer": f"Uploaded RHP ({name})", "board": board,
                           "as_of": day.isoformat()}}
    job = {"id": job_id, "status": "running", "stage": None, "file": name, "pages": pages, "sha256": sha, "board": board,
           "as_of": day.isoformat(), "confidentiality": confidentiality, "by": who["user"],
           "created": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
           "stages": [{"stage": s, "started_s": None} for s in STAGES]}
    JOBS[job_id] = job
    _save_job(job)
    AuditChain(VAR / "audit" / "audit.jsonl").append(actor=f"user:{who['user']}", action="upload", subject=name,
                                                     after={"sha256": sha, "pages": pages, "analysis": job_id,
                                                            "confidentiality": confidentiality},
                                                     reason="analyse a new RHP", version=1)
    threading.Thread(target=_analyse, args=(job, inputs, cfg), name=f"analyse-{job_id}", daemon=True).start()
    return job


@app.post("/api/analyses/{job_id}/cancel")
def cancel_analysis(job_id: str, who: dict = Depends(current)) -> dict:
    """Stop a queued analysis before it starts, or a running one at the next stage boundary. Nothing is saved as a run."""
    _role(who, "analyst", "reviewer")
    job = JOBS.get(job_id)
    if not job:
        raise HTTPException(404, "unknown or finished analysis")
    if job["status"] not in ("running", "queued"):
        raise HTTPException(409, f"analysis is {job['status']}")
    job["cancel"] = True
    AuditChain(VAR / "audit" / "audit.jsonl").append(actor=f"user:{who['user']}", action="analysis_cancelled",
                                                     subject=job_id, reason="cancelled by the user")
    return {"id": job_id, "cancel": True}


@app.get("/api/analyses/{job_id}")
def analysis(job_id: str, who: dict = Depends(current)) -> dict:
    if not re.fullmatch(r"ANL-\d{8}T\d{6}-[0-9a-f]{6}", job_id):
        raise HTTPException(422, "malformed analysis id")
    if job_id in JOBS:
        return JOBS[job_id]
    p = _job_dir(job_id) / "job.json"
    if not p.exists():
        raise HTTPException(404, "unknown analysis")
    return json.loads(p.read_text())


# ---------------------------------------------------------------- audit
@app.get("/api/audit")
def audit(who: dict = Depends(current), limit: int = 500, run: str | None = None) -> dict:
    ch = AuditChain(VAR / "audit" / "audit.jsonl")
    ok, seq, msg = AuditChain.verify(ch.events)
    ev = [json.loads(e.model_dump_json()) for e in ch.events]
    if run:
        rid = _load(run)["run_id"]
        ev = [e for e in ev if rid in json.dumps(e, default=str)]
    ev = ev[-max(1, min(limit, 5000)):]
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
def timing_record(body: TimingIn, run: str | None = None, who: dict = Depends(current)) -> dict:
    return _act(_store().timing, _load(run), body.subject, body.payload, who["user"], who["role"])


@app.get("/api/metrics/timing")
def timing_metrics(who: dict = Depends(current)) -> dict:
    from tathya.review.timing import study, summary

    run = _load(None)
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
    """Evaluation on the reference deal's gold set (eval/metrics.json). `deal` names it, so a screen showing another
    RHP can say that its accuracy has not been measured."""
    p = ROOT / "eval" / "metrics.json"
    if not p.exists():
        return {}
    from tathya.pipeline import _load_config

    return {**json.loads(p.read_text()), "deal": _load_config().get("deal", {}).get("id")}


# External + internal data (deal packs, internal data workbook): kept in their own module
from tathya.api.routes_data import router as _data_router  # noqa: E402

app.include_router(_data_router)
