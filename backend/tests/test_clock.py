# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Time to IC-ready (DECISIONS 54): measured from the records, idle gaps capped, stops at the first approval."""
from __future__ import annotations

import datetime as dt
from types import SimpleNamespace as A

from tathya.review.clock import active_seconds, deal_clock
from tathya.review.timing import IDLE_CAP_S

T0 = dt.datetime(2026, 12, 17, 9, 0, tzinfo=dt.UTC)


def at(minutes: float) -> str:
    return (T0 + dt.timedelta(minutes=minutes)).isoformat()


def act(kind: str, minutes: float, run_version: int = 1):
    return A(kind=kind, timestamp=at(minutes), run_version=run_version, version=1)


JOB = {"created": at(0), "seconds": 41.5,
       "stages": [{"stage": "parse", "started_s": 0.5, "ended_s": 30.0}, {"stage": "draft", "started_s": 40.0}]}


def test_running_clock_counts_to_now_and_caps_idle_gaps():
    acts = [act("accept", 5), act("accept", 6), act("correct", 60)]  # a 54-minute coffee break between the last two
    c = deal_clock({}, acts, JOB, now=T0 + dt.timedelta(hours=2), current_version=1)
    assert c["state"] == "running" and c["ic_ready_at"] is None
    assert c["elapsed_seconds"] == 7200 and c["machine_seconds"] == 41.5
    assert c["review_active_seconds"] == 60 + IDLE_CAP_S
    assert c["machine_stages"] == [{"stage": "parse", "seconds": 29.5}]  # an unfinished stage is not reported


def test_clock_stops_at_the_first_approval_of_the_current_version():
    acts = [act("accept", 5), act("resolve", 8), act("approve", 20, run_version=1),
            act("correct", 30, run_version=2), act("approve", 45, run_version=2)]
    old = deal_clock({}, acts, JOB, now=T0 + dt.timedelta(hours=5), current_version=1)
    assert old["state"] == "ic_ready" and old["elapsed_seconds"] == 20 * 60
    new = deal_clock({}, acts, JOB, now=T0 + dt.timedelta(hours=5), current_version=2)
    assert new["ic_ready_at"] == at(45) and new["elapsed_seconds"] == 45 * 60
    st = {s["stage"]: s for s in new["human_stages"]}
    assert st["evidence"]["actions"] == 2 and st["exceptions"]["actions"] == 1 and st["review"]["actions"] == 2


def test_without_a_job_the_run_start_is_used():
    c = deal_clock({"started_at": at(0), "seconds": 8.0}, [], None, now=T0 + dt.timedelta(minutes=10))
    assert c["elapsed_seconds"] == 600 and c["machine_seconds"] == 8.0 and c["review_active_seconds"] == 0


def test_active_seconds_is_order_free():
    ts = [T0 + dt.timedelta(minutes=m) for m in (3, 0, 1)]
    assert active_seconds(ts) == 180
