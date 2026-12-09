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
