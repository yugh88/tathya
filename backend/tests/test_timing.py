# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Team time study: manual stopwatch test and timed review, read from the review log."""
import datetime as dt

import pytest

from tathya.review.store import ReviewError, ReviewStore
from tathya.review.timing import IDLE_CAP_S, summary


def _run():
    return {"run_id": "RUN-T", "facts": {"lot_size": {"value": "21", "unit": "shares"}}, "exceptions": [],
            "policy": {"blocked": True}}


def _at(st, seq, ts):  # rewrite timestamps so the test controls the clock
    acts = st.actions()
    acts[seq - 1].timestamp = ts
    st.path.write_text("".join(__import__("json").dumps(a.__dict__) + "\n" for a in acts))


def test_manual_test_extrapolates_from_seconds_per_field(tmp_path):
    st, run = ReviewStore(tmp_path), _run()
    st.timing(run, "manual_test", {"fields": [{"field_id": "lot_size", "seconds": 40, "answer": "21"},
                                              {"field_id": "cin", "seconds": 80, "answer": "x"}]}, "asha", "analyst")
    m = summary(st.actions("RUN-T"), run=run)["manual"]
    assert m["seconds_per_field"] == 60.0 and m["n_timed"] == 2
    assert m["extrapolated_hours"] == round(60 * m["n_fields_total"] / 3600, 2)
    assert m["rows"][0]["engine_value"] == "21"


def test_timed_review_stops_at_approval_and_caps_idle_gaps(tmp_path):
    st, run = ReviewStore(tmp_path), _run()
    st.timing(run, "review_start", {}, "asha", "analyst")
    st.accept(run, "lot_size", "asha", "analyst")
    st.approve(run, "meera", "approver")
    st.comment(run, "x", "after approval: not counted", "ravi", "reviewer")
    t0 = dt.datetime(2026, 12, 9, 10, 0, tzinfo=dt.UTC)
    for seq, mins in ((1, 0), (2, 2), (3, 22), (4, 40)):
        _at(st, seq, (t0 + dt.timedelta(minutes=mins)).isoformat().replace("+00:00", "Z"))
    r = summary(st.actions("RUN-T"), run=run)["review"]
    assert r["approved"] and r["approved_by"] == "meera" and r["actions"] == 2 and r["fields_touched"] == 1
    assert r["wall_seconds"] == 22 * 60
    assert r["active_seconds"] == 120 + IDLE_CAP_S  # the 20-minute gap counts as the idle cap only
    assert r["seconds_per_field"] == 120 + IDLE_CAP_S and r["n_facts"] == 1  # one field touched, one fact in the run


def test_timing_rules(tmp_path):
    st, run = ReviewStore(tmp_path), _run()
    with pytest.raises(ReviewError):
        st.timing(run, "review_start", {}, "audrey", "auditor")
    with pytest.raises(ReviewError):
        st.timing(run, "manual_test", {"fields": [{"field_id": "a", "seconds": -1}]}, "asha", "analyst")
    with pytest.raises(ReviewError):
        st.timing(run, "other", {}, "asha", "analyst")
    st.timing(run, "review_start", {}, "asha", "analyst")
    assert st.audit.events[-1].action == "review:timing"


def test_stage_sample_scales_to_stage_size(tmp_path):
    st, run = ReviewStore(tmp_path), _run()
    run["metrics"] = [{}] * 94
    st.timing(run, "stage_sample", {"stage": "build IPO Working", "items": 5, "seconds": 600}, "asha", "analyst")
    g = summary(st.actions("RUN-T"), run=run)["stages"]["build IPO Working"]
    assert g["seconds_per_item"] == 120 and g["total_items"] == 94 and g["extrapolated_hours"] == round(120 * 94 / 3600, 2)
    with pytest.raises(ReviewError):
        st.timing(run, "stage_sample", {"stage": "make tea", "items": 1, "seconds": 60}, "asha", "analyst")
    with pytest.raises(ReviewError):
        st.timing(run, "stage_sample", {"stage": "draft IC note", "items": 0, "seconds": 60}, "asha", "analyst")
