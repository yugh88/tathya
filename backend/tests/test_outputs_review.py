# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Outputs and reviewer workflow (skipped without the public inputs)."""
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not (ROOT / "var" / "runs" / "latest.json").exists() or
                                not list((ROOT / "inputs" / "public").glob("tonbo_RHP*.pdf")),
                                reason="needs a pipeline run on the public inputs")


def test_reviewer_journey_all_steps_pass():
    from tathya.eval.harness import usability_journey

    j = usability_journey()
    assert j["passed"] == j["steps"] >= 10, [r for r in j["rows"] if not r[1]]


def test_outputs_complete_and_human_only_recommendation(tmp_path):
    import shutil

    from tathya.outputs.build import build_all

    (tmp_path / "runs").mkdir()
    shutil.copy(ROOT / "var" / "runs" / "latest.json", tmp_path / "runs" / "latest.json")
    r = build_all(outdir=tmp_path / "out", pdf=False, var=tmp_path)
    c = r["completeness"]
    assert c["ic_note_populated_pct"] >= 90 and c["item_populated_pct"] >= 90
    assert c["human_only_sections"] == ["Recommendation"]
    names = {p.name.split("_")[0] for p in (tmp_path / "out").iterdir()}
    assert {"IPO", "IC", "Exception", "Audit"} <= names
    from docx import Document

    text = "\n".join(p.text for p in Document(next((tmp_path / "out").glob("IC_Note_*.docx"))).paragraphs)
    assert "CONCLUSION BLOCKED" in "\n".join(c.text for t in Document(next((tmp_path / "out").glob("IC_Note_*.docx"))).tables
                                             for row in t.rows for c in row.cells)
    assert "Human only" in text and "SYNTHETIC" in text


def test_correction_requires_reason_and_numeric_check(tmp_path):
    from tathya.review.store import ReviewError, ReviewStore

    run = json.loads((ROOT / "var" / "runs" / "latest.json").read_text())
    st = ReviewStore(tmp_path)
    with pytest.raises(ReviewError):
        st.correct(run, "lot_size", "abc", "a valid reason here", "u1", "analyst")
    with pytest.raises(ReviewError):
        st.correct(run, "lot_size", "21", "no", "u1", "analyst")
    with pytest.raises(ReviewError):
        st.correct(run, "lot_size", "21", "viewer cannot edit", "u2", "auditor")
