# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""One state per run, at a version: every screen and every output reads it from here.

Version 1 is the run as extracted. Each value-changing reviewer action (correct, mark N.A., resolve a conflict) creates
the next version. Calculations and policy checks are derived from the facts. `derive()` recomputes them for a version
with the same Decimal engine and policy engine as the pipeline (no new arithmetic), and stores a snapshot per version.
Until that has happened for the current version, they are STALE. Outputs are built into a folder per run and version
with a manifest that names both. Originals are never modified: the run file stays as extracted.
"""
from __future__ import annotations

import contextlib
import copy
import datetime as dt
import functools
import hashlib
import json
import pathlib
import re
from decimal import Decimal, InvalidOperation
from typing import Any

from tathya.review.store import Action, ReviewStore

VALUE_KINDS = ("correct", "mark_na", "resolve")
RUN_ID = re.compile(r"^RUN-\d{8}T\d{6}Z$")
NUMERIC_UNITS_SKIP = (None, "text", "date")


class StateError(ValueError):
    pass


# ---------------------------------------------------------------- runs
def run_path(var: pathlib.Path, run_id: str | None) -> pathlib.Path:
    if run_id in (None, "", "latest"):
        return var / "runs" / "latest.json"
    if not RUN_ID.match(run_id):
        raise StateError("malformed run id")
    return var / "runs" / f"{run_id}.json"


def load_run(var: pathlib.Path, run_id: str | None = None) -> dict:
    p = run_path(var, run_id)
    if not p.exists():
        raise FileNotFoundError(run_id or "latest")
    return json.loads(p.read_text())


@functools.lru_cache(maxsize=1024)
def _summary(path: str, mtime: float) -> dict:
    r = json.loads(pathlib.Path(path).read_text())
    deal = r.get("config", {}).get("deal", {})
    facts = r.get("facts", {})
    return {"run_id": r["run_id"], "started_at": r.get("started_at"), "deal_id": deal.get("id"),
            "issuer": (facts.get("company_name") or {}).get("value") or deal.get("issuer"), "board": deal.get("board"),
            "as_of": deal.get("as_of"), "origin": r.get("origin", "pipeline"), "fields": len(facts),
            "found": sum(1 for f in facts.values() if f.get("value") is not None),
            "conclusion": r.get("policy", {}).get("conclusion")}


def list_runs(var: pathlib.Path) -> list[dict]:
    """Every saved run, newest first (summaries cached by file mtime)."""
    out = []
    for p in (var / "runs").glob("RUN-*.json"):
        try:
            out.append(_summary(str(p), p.stat().st_mtime))
        except (OSError, ValueError, KeyError):
            continue
    return sorted(out, key=lambda s: s["run_id"], reverse=True)


# ---------------------------------------------------------------- versions
def value_actions(acts: list[Action]) -> list[Action]:
    return [a for a in sorted(acts, key=lambda a: a.seq) if a.kind in VALUE_KINDS]


def current_version(acts: list[Action]) -> int:
    return 1 + len(value_actions(acts))


def actions_at(acts: list[Action], version: int) -> list[Action]:
    """Actions that make up a version: everything before the action that created the next version."""
    va = value_actions(acts)
    if version >= len(va) + 1:
        return sorted(acts, key=lambda a: a.seq)
    cut = va[version - 1].seq  # the (version)-th value action creates version+1
    return [a for a in sorted(acts, key=lambda a: a.seq) if a.seq < cut]


def overrides_of(acts: list[Action]) -> dict[str, Action]:
    latest: dict[str, Action] = {}
    for a in sorted(acts, key=lambda a: a.seq):
        if a.kind in VALUE_KINDS:
            latest[a.subject] = a
    return latest


def versions_table(acts: list[Action]) -> list[dict]:
    """One row per version: who created it, how, and when."""
    rows = [{"version": 1, "kind": "extracted", "subject": None, "user": "system", "at": None, "reason": "run as extracted"}]
    for i, a in enumerate(value_actions(acts), 2):
        rows.append({"version": i, "kind": a.kind, "subject": a.subject, "user": a.user, "at": a.timestamp,
                     "before": a.before, "after": a.after, "reason": a.reason})
    return rows


# ---------------------------------------------------------------- derived (calculations + policy) per version
def _derived_dir(var: pathlib.Path) -> pathlib.Path:
    return var / "runs" / "derived"


def derived_versions(var: pathlib.Path, run_id: str) -> list[int]:
    d = _derived_dir(var)
    return sorted(int(p.stem.rsplit(".v", 1)[1]) for p in d.glob(f"{run_id}.v*.json")) if d.exists() else []


def load_derived(var: pathlib.Path, run_id: str, version: int) -> dict | None:
    """The newest snapshot at or below `version`; version 1 is the run file itself (None here)."""
    vs = [v for v in derived_versions(var, run_id) if v <= version]
    if not vs:
        return None
    return json.loads((_derived_dir(var) / f"{run_id}.v{vs[-1]}.json").read_text())


def _fact_record(d: dict):
    from tathya.models import ExtractedFieldRecord

    d = dict(d)
    v = d.get("value")
    if isinstance(v, str) and d.get("unit") not in NUMERIC_UNITS_SKIP:
        with contextlib.suppress(InvalidOperation):
            d["value"] = Decimal(v.replace(",", ""))
    return ExtractedFieldRecord.model_validate(d)


def derive(run: dict, acts: list[Action], version: int, var: pathlib.Path) -> dict:
    """Recompute calculations, issuer-printed cross-checks and policy tests for `version`, with the pipeline's own
    engines. A reviewer value enters as CORRECTED (not VERIFIED), so the policy engine still treats it as an input a
    checker must confirm; N.A. enters as no value."""
    from tathya.calc.metrics import Proposal, compute_metrics
    from tathya.models import ValidationStatus
    from tathya.pipeline import ROOT, certified_cross_checks, policy_inputs
    from tathya.policy.engine import PolicyEngine
    from tathya.validate.verify import ExceptionBook

    if version > current_version(acts):
        raise StateError(f"version {version} does not exist yet")
    facts = {k: _fact_record(v) for k, v in run["facts"].items()}
    for fid, a in overrides_of(actions_at(acts, version)).items():
        f = facts.get(fid)
        if f is None:
            continue
        upd: dict[str, Any] = {"extractor": f"reviewer:{a.user}", "confidence": 1.0}
        if a.kind == "mark_na":
            upd.update(value=None, validation_status=ValidationStatus.NOT_APPLICABLE)
        else:
            val: Any = a.after
            if isinstance(val, str) and f.unit not in NUMERIC_UNITS_SKIP:
                with contextlib.suppress(InvalidOperation):
                    val = Decimal(val.replace(",", ""))
            upd.update(value=val, validation_status=ValidationStatus.CORRECTED)
        facts[fid] = f.model_copy(update=upd)
    pd = run["proposal"]
    prop = Proposal(**{k: (Decimal(v) if isinstance(v, str) and k != "source" else v) for k, v in pd.items()
                       if k in Proposal.__dataclass_fields__})
    ms = compute_metrics(facts, prop)
    checks = certified_cross_checks(facts, ms, ExceptionBook())
    pol = PolicyEngine(ROOT / run["config"]["policy"]["file"]).evaluate(policy_inputs(facts, ms, prop),
                                                                         board=run["config"]["deal"]["board"])
    snap = {"run_id": run["run_id"], "version": version, "derived_at": _now(),
            "metrics": [json.loads(m.model_dump_json()) for m in ms.records],
            "policy": {"version": pol.policy_version, "status": pol.policy_status, "conclusion": pol.conclusion,
                       "blocked": pol.blocked, "block_reasons": pol.block_reasons,
                       "tests": [json.loads(t.model_dump_json()) for t in pol.tests]},
            "cross_checks": checks}
    d = _derived_dir(var)
    d.mkdir(parents=True, exist_ok=True)
    (d / f"{run['run_id']}.v{version}.json").write_text(json.dumps(snap, indent=1, default=str))
    return snap


# ---------------------------------------------------------------- outputs per version
def outputs_dir(var: pathlib.Path, run_id: str, version: int) -> pathlib.Path:
    return var / "outputs" / run_id / f"v{version}"


def outputs_manifest(var: pathlib.Path, run_id: str) -> dict | None:
    """Manifest of the newest stamped outputs for a run (None if never built with a stamp)."""
    base = var / "outputs" / run_id
    if not base.exists():
        return None
    ms = sorted((p for p in base.glob("v*/manifest.json")), key=lambda p: int(p.parent.name[1:]))
    return json.loads(ms[-1].read_text()) if ms else None


def write_manifest(outdir: pathlib.Path, run_id: str, version: int, approval: dict | None) -> dict:
    files = [{"name": p.name, "bytes": p.stat().st_size, "sha256": hashlib.sha256(p.read_bytes()).hexdigest()}
             for p in sorted(outdir.iterdir()) if p.is_file() and p.name != "manifest.json"]
    m = {"run_id": run_id, "version": version, "built_at": _now(), "approval": approval, "files": files}
    (outdir / "manifest.json").write_text(json.dumps(m, indent=1))
    return m


# ---------------------------------------------------------------- what a change makes stale
POLICY_DEPS = {"issuer_rating": "issuer_rating", "issuer_rating_outlook": "issuer_rating_outlook",
               "mcap_post_issue_lower": "mcap_low", "acquisition_price": "price_band_high"}


def stale_items(run: dict, changed: set[str]) -> tuple[list[str], list[str]]:
    """Calculations whose inputs (directly or through another calculation) include a changed field, and the policy
    tests that read a changed field or a stale calculation (`pipeline.policy_inputs` mapping)."""
    stale: set[str] = set()
    grew = True
    while grew:
        grew = False
        for m in run["metrics"]:
            if m["metric_id"] not in stale and any(i.get("field_id") in changed | stale for i in m.get("inputs", [])):
                stale.add(m["metric_id"])
                grew = True
    fys = sorted({f["period"] for f in run["facts"].values() if (f.get("period") or "").startswith("FY")})

    def dep(name: str) -> str:
        if name.startswith("pat_fy_minus_") and fys:
            k = int(name.rsplit("_", 1)[1])
            return f"pat@{fys[-k]}" if k <= len(fys) else name
        return POLICY_DEPS.get(name, name)

    rules = [t["rule_id"] for t in run["policy"]["tests"]
             if any(dep(n) in changed | stale for n in t.get("inputs", {}) if not n.startswith("_"))]
    return sorted(stale), rules


# ---------------------------------------------------------------- the effective view every screen reads
def approval_for(acts: list[Action], version: int) -> dict | None:
    ap = [a for a in acts if a.kind == "approve" and getattr(a, "run_version", None) == version]
    return {"by": ap[-1].user, "at": ap[-1].timestamp, "version": version} if ap else None


def effective(run: dict, store: ReviewStore, var: pathlib.Path, version: int | None = None) -> dict:
    """The run at `version` (default: current) with reviewer overlays, the calculations and policy derived for that
    version (or the newest earlier ones, flagged STALE), and a `state` block every screen shows."""
    run = copy.deepcopy(run)
    acts_all = store.actions(run["run_id"])
    cur = current_version(acts_all)
    v = cur if version is None else version
    if not 1 <= v <= cur:
        raise StateError(f"version {v} does not exist (current is {cur})")
    acts = actions_at(acts_all, v)
    ov = overrides_of(acts)
    accepted = {a.subject for a in acts if a.kind == "accept"}
    for fid, f in run["facts"].items():
        f["original_value"] = f.get("value")
        if fid in ov:
            a = ov[fid]
            f["value"] = a.after
            f["review"] = {"kind": a.kind, "by": a.user, "reason": a.reason, "at": a.timestamp,
                           "version": getattr(a, "run_version", None) or a.version}
        elif fid in accepted:
            f["review"] = {"kind": "accept"}
    resolved = {a.reason.split(":", 1)[0] for a in acts if a.kind == "resolve"}
    for e in run["exceptions"]:
        if e["exc_id"] in resolved:
            e["status"] = "resolved"
    snap = load_derived(var, run["run_id"], v)
    derived_at = snap["version"] if snap else 1
    if snap:
        run["metrics"], run["policy"], run["cross_checks"] = snap["metrics"], snap["policy"], snap["cross_checks"]
    man = outputs_manifest(var, run["run_id"])
    out_v = man["version"] if man else None
    run["review"] = {"section_status": {a.subject: a.after for a in acts if a.kind == "section_status"},
                     "approvals": [a.__dict__ for a in acts if a.kind == "approve"], "actions": len(acts)}
    va = value_actions(acts_all)
    changed = {a.subject for a in va[derived_at - 1:v - 1]}  # value actions that created versions after the snapshot
    s_metrics, s_rules = stale_items(run, changed)
    run["state"] = {
        "run_id": run["run_id"], "version": v, "current_version": cur, "viewing_old": v < cur,
        "derived_version": derived_at, "outputs_version": out_v,
        "stale": {"calculations": bool(s_metrics), "policy": bool(s_rules), "outputs": out_v != v,
                  "metrics": s_metrics, "rules": s_rules, "changed_fields": sorted(changed)},
        "approval": approval_for(acts_all, v),
        "approved_versions": sorted({a.run_version for a in acts_all if a.kind == "approve" and a.run_version}),
        # users who edited or reviewed this run: maker-checker bars them from approving it (ReviewStore.approve)
        "makers": sorted({a.user for a in acts_all if a.kind in ("correct", "resolve", "section_status", "mark_na", "accept", "narrative")}),
        "versions": versions_table(acts_all),
    }
    return run


def _now() -> str:
    return dt.datetime.now(dt.UTC).isoformat(timespec="seconds").replace("+00:00", "Z")
