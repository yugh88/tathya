# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Time to IC-ready for one deal (brief 7.1), from the records TATHYA already keeps. No timer runs in a browser.

- Start: the upload time of the RHP (analysis job), else the run's own start time.
- Machine time: the analysis job's measured stage times (register ... draft), else the pipeline's run time.
- Human stages: reviewer actions grouped by stage (evidence, exceptions, analysis, review). Active time caps each gap
  between consecutive actions at IDLE_CAP_S, as in the team time study, so idle time is not counted as work.
- IC-ready: the first approval of the current version. Until then the clock is running and elapsed time runs to now.
Plain deterministic arithmetic on timestamps; nothing here touches a model.
"""
from __future__ import annotations

import datetime as dt
from typing import Any

from tathya.review.timing import IDLE_CAP_S

STAGE_OF = {  # reviewer action kind -> journey stage
    "correct": "evidence", "accept": "evidence", "mark_na": "evidence", "suggest": "evidence",
    "resolve": "exceptions",
    "final_size": "analysis", "narrative": "analysis",
    "section_status": "review", "comment": "review", "approve": "review",
}
HUMAN_STAGES = ["evidence", "exceptions", "analysis", "review"]


def _ts(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    t = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    return t if t.tzinfo else t.replace(tzinfo=dt.UTC)


def active_seconds(times: list[dt.datetime]) -> float:
    """Sum of gaps between consecutive actions, each capped at IDLE_CAP_S."""
    t = sorted(times)
    return float(sum(min((b - a).total_seconds(), IDLE_CAP_S) for a, b in zip(t, t[1:], strict=False)))


def deal_clock(run: dict[str, Any], actions: list[Any], job: dict[str, Any] | None = None,
               now: dt.datetime | None = None, current_version: int | None = None) -> dict[str, Any]:
    now = now or dt.datetime.now(dt.UTC)
    start = _ts((job or {}).get("created")) or _ts(run.get("started_at")) or now
    machine = (job or {}).get("seconds") or run.get("seconds") or 0.0
    machine_stages = [{"stage": s["stage"], "seconds": round(s["ended_s"] - s["started_s"], 2)}
                      for s in (job or {}).get("stages", []) if s.get("started_s") is not None and s.get("ended_s") is not None]
    acts = [a for a in actions if a.kind in STAGE_OF]
    by_stage: dict[str, list[dt.datetime]] = {s: [] for s in HUMAN_STAGES}
    for a in acts:
        by_stage[STAGE_OF[a.kind]].append(_ts(a.timestamp))
    approvals = [a for a in acts if a.kind == "approve"
                 and (current_version is None or getattr(a, "run_version", None) == current_version)]
    ready = min((_ts(a.timestamp) for a in approvals), default=None)
    end = ready or now
    stages = [{"stage": s, "actions": len(ts), "first_at": min(ts).isoformat() if ts else None,
               "last_at": max(ts).isoformat() if ts else None, "active_seconds": round(active_seconds(ts), 1)}
              for s, ts in by_stage.items()]
    return {
        "state": "ic_ready" if ready else "running",
        "started_at": start.isoformat(), "ic_ready_at": ready.isoformat() if ready else None,
        "elapsed_seconds": round(max(0.0, (end - start).total_seconds()), 1),
        "machine_seconds": round(float(machine), 2), "machine_stages": machine_stages,
        "review_active_seconds": round(active_seconds([_ts(a.timestamp) for a in acts if _ts(a.timestamp) <= end]), 1),
        "human_stages": stages,
        "idle_cap_seconds": IDLE_CAP_S,
        "note": "elapsed = upload to first approval of the current version (wall clock); active review time counts "
                f"each gap between reviewer actions up to {IDLE_CAP_S // 60} minutes",
    }
