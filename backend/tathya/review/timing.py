# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Team time study, read from the review action log.

Manual test: a person times themselves finding fields in the RHP by hand (their own PDF viewer, not this app);
seconds per field x the gold field count gives the 'read RHP & locate fields' hours. Timed review: from a
'review_start' action to the next approval. Active time caps each gap between actions at IDLE_CAP_S, so a coffee
break is not counted as review time. Plain deterministic arithmetic; nothing here touches a model."""
from __future__ import annotations

import datetime as dt
import json
from decimal import ROUND_HALF_UP, Decimal

ROOT = __import__("pathlib").Path(__file__).resolve().parents[3]

IDLE_CAP_S = 300
# Ten fields an analyst looks up for every IPO: cover page, offer terms, shareholding and the financial statements.
MANUAL_FIELDS = [
    ("lot_size", "Minimum bid lot (equity shares)"),
    ("face_value", "Face value per equity share (₹)"),
    ("price_band_low", "Price band: floor price (₹)"),
    ("price_band_high", "Price band: cap price (₹)"),
    ("bid_open_date", "Bid / offer opening date"),
    ("registrar", "Registrar to the offer"),
    ("cin", "Company CIN"),
    ("post_offer_shares", "Equity shares outstanding after the offer"),
    ("promoter_group_pre_pct", "Promoter & promoter group pre-offer holding (%)"),
    ("eps_diluted@FY2025", "Diluted EPS for FY2025 (₹)"),
]


# Time study 3: a timed sample of each remaining manual stage, scaled to the stage's size in the run.
# key = the baseline stage name; (unit, sample task shown to the person, how the total is counted)
STAGES = {
    "build IPO Working": ("ratio", "Build 5 ratios in Excel from the RHP figures (e.g. P/E at floor, EBITDA margin FY2026, "
                          "RoE FY2026, PAT CAGR FY2024–26, post-issue market cap)", "metrics"),
    "anchor & market data": ("anchor row", "Type 5 anchor investor rows (name, shares, amount) from the anchor letter into a sheet",
                             "anchor_rows"),
    "policy & limit checks": ("rule", "Check 2 policy rules by hand against the numbers (e.g. free float ≥ 10%, "
                              "post-issue market cap ≥ ₹2,000 cr)", "rules"),
    "draft IC note": ("section", "Write 1 IC-note section by hand (e.g. Issue details) from the RHP", "sections"),
}
IC_NOTE_SECTIONS = 10


def stage_totals(run: dict | None) -> dict[str, int]:
    run = run or {}
    n = {"metrics": len(run.get("metrics", [])),
         "anchor_rows": sum(1 for k in run.get("facts", {}) if k.startswith("anchor_row_")),
         "rules": len((run.get("policy") or {}).get("tests", [])), "sections": IC_NOTE_SECTIONS}
    return {k: n[v[2]] for k, v in STAGES.items()}


def _ts(s: str) -> dt.datetime:
    return dt.datetime.fromisoformat(s.replace("Z", "+00:00"))


def gold_field_count() -> int:
    p = ROOT / "eval" / "gold" / "tonbo.json"
    g = json.loads(p.read_text()) if p.exists() else []
    return len(g if isinstance(g, list) else g.get("fields", []))


def _q(x: Decimal, places: str = "0.1") -> float:
    return float(x.quantize(Decimal(places), rounding=ROUND_HALF_UP))


def summary(actions: list, now: dt.datetime | None = None, run: dict | None = None) -> dict:
    now = now or dt.datetime.now(dt.UTC)
    out: dict = {"idle_cap_seconds": IDLE_CAP_S, "manual": None, "review": None,
                 "manual_fields": [{"field_id": f, "label": label} for f, label in MANUAL_FIELDS]}
    tests = [a for a in actions if a.kind == "timing" and a.subject == "manual_test"]
    if tests:
        t = tests[-1]
        rows = t.after["fields"]
        secs = [Decimal(str(r["seconds"])) for r in rows]
        per = sum(secs) / len(secs)
        n = gold_field_count()
        facts = (run or {}).get("facts", {})
        out["manual"] = {
            "by": t.user, "at": t.timestamp, "n_timed": len(rows), "total_seconds": _q(sum(secs)),
            "seconds_per_field": _q(per), "n_fields_total": n,
            "extrapolated_hours": _q(per * n / 3600, "0.01"),
            "rows": [dict(r, engine_value=(facts.get(r["field_id"]) or {}).get("value")) for r in rows],
        }
    totals = stage_totals(run)
    out["stage_tasks"] = [{"stage": k, "unit": u, "task": t, "total": totals[k]} for k, (u, t, _) in STAGES.items()]
    out["stages"] = {}
    for a in actions:
        if a.kind == "timing" and a.subject == "stage_sample":
            k, items, sec = a.after["stage"], a.after["items"], Decimal(str(a.after["seconds"]))
            per = sec / items
            out["stages"][k] = {"by": a.user, "at": a.timestamp, "items": items, "seconds": _q(sec),
                                "seconds_per_item": _q(per), "total_items": totals.get(k, 0),
                                "extrapolated_hours": _q(per * totals.get(k, 0) / 3600, "0.01")}
    starts = [a for a in actions if a.kind == "timing" and a.subject == "review_start"]
    if starts:
        s = starts[-1]
        later = [a for a in actions if a.seq > s.seq and a.kind != "timing"]
        appr = next((a for a in later if a.kind == "approve"), None)
        work = [a for a in later if appr is None or a.seq <= appr.seq]
        points = [_ts(s.timestamp)] + [_ts(a.timestamp) for a in work]
        if appr is None:
            points.append(now)
        gaps = [Decimal(str((b - a).total_seconds())) for a, b in zip(points, points[1:], strict=False)]
        active = sum((min(g, Decimal(IDLE_CAP_S)) for g in gaps), Decimal(0))
        touched = {a.subject for a in work if a.kind in ("accept", "correct", "mark_na", "resolve")}
        out["review"] = {
            "started_by": s.user, "started_at": s.timestamp, "approved": appr is not None,
            "approved_by": appr.user if appr else None, "approved_at": appr.timestamp if appr else None,
            "actions": len(work), "fields_touched": len(touched),
            "sections_marked": len({a.subject for a in work if a.kind == "section_status"}),
            "users": sorted({a.user for a in work} | {s.user}),
            "wall_seconds": _q(Decimal(str((points[-1] - points[0]).total_seconds()))),
            "active_seconds": _q(active),
        }
        # A spot-check review touches a sample of fields; scale the measured rate to every fact in the run.
        n_facts = sum(1 for f in (run or {}).get("facts", {}).values() if f.get("value") is not None)
        if touched and n_facts:
            rate = active / len(touched)
            out["review"].update({"seconds_per_field": _q(rate), "n_facts": n_facts,
                                  "full_review_hours": _q(rate * n_facts / 3600, "0.01")})
    return out


def study(store, runs_dir) -> dict:
    """The team time study can span runs (a new run may be created between tests): latest result of each test wins."""
    runs = list(dict.fromkeys(x.run_id for x in store.actions() if x.kind == "timing"))
    out: dict = {}
    for rid in runs:  # oldest first
        rp = runs_dir / f"{rid}.json"
        if not rp.exists():
            continue
        part = summary(store.actions(rid), run=json.loads(rp.read_text()))
        for k in ("idle_cap_seconds", "manual_fields", "stage_tasks"):
            out[k] = part.get(k)
        for k in ("manual", "review"):
            if part.get(k) and (k != "review" or part[k].get("approved")):
                out[k] = dict(part[k], run_id=rid)
        out.setdefault("stages", {}).update({k: dict(v, run_id=rid) for k, v in part.get("stages", {}).items()})
    out.setdefault("manual", None)
    out.setdefault("review", None)
    out.setdefault("stages", {})
    return out
