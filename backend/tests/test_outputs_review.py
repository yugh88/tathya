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
    from tathya.outputs.ic_brief import PAGE_TITLES, doc_text

    text = doc_text(next((tmp_path / "out").glob("IC_Note_*.docx")))
    assert "Overall: needs your review." in text  # the placeholder policy keeps the conclusion with a person
    assert "Human only" in text and "SYNTHETIC" in text and "Approve" in text and "Need more info" in text
    assert all(t in text for t in PAGE_TITLES[1:]) and "DECISION SNAPSHOT" in text
    assert "p. 94" in text and "calc" in text  # figures carry their RHP page or "calc"


def test_ic_note_word_check_and_page_budget(tmp_path):
    """The build fails on an engineering word (RHP quotations exempt) and on a note longer than its budget."""
    import pymupdf

    from tathya.outputs.ic_brief import PAGE_TITLES, PageBudgetError, check_words, ic_brief_pages

    assert check_words("Revenue NOT FOUND; conclusion blocked; value verified", []) and \
        len(check_words("Revenue NOT FOUND; conclusion blocked; value verified", [])) == 3
    assert not check_words("Needs your review. Conditional. Not found in the RHP.", [])
    assert not check_words("The RHP says the data was verified.", ["The RHP says the data was verified."])
    pdf = pymupdf.open()
    for t in PAGE_TITLES + ["overflow"]:
        pdf.new_page().insert_text((72, 72), t)
    pdf.save(str(tmp_path / "six.pdf"))
    with pytest.raises(PageBudgetError):
        ic_brief_pages(tmp_path / "six.pdf", 5)
    pdf.delete_page(5)
    pdf.save(str(tmp_path / "five.pdf"))
    assert ic_brief_pages(tmp_path / "five.pdf", 5)["ic_note_within_budget"]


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
