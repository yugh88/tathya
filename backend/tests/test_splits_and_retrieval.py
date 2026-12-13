# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
import json

import pytest

from tathya.eval import splits


def test_heldout_deals_are_refused_for_tuning(monkeypatch):
    held = splits.heldout()
    assert not set(held) & set(splits.dev())
    s = splits.splits()
    assert set(s["heldout_v1_seen"]) <= set(splits.dev())  # v1 was scored once, then moved to dev
    assert s["heldout_v2"]["status"].startswith("LOCKED")
    monkeypatch.setattr(splits, "heldout", lambda: ["some_v2_deal"])
    with pytest.raises(splits.HeldOutError, match="LOCKED held-out"):
        splits.assert_dev("some_v2_deal", "ranker training")
    splits.assert_dev(splits.dev()[0], "ranker training")  # dev passes


def test_final_heldout_run_is_recorded_once(tmp_path, monkeypatch):
    monkeypatch.setattr(splits, "LOG", tmp_path / "heldout_log.json")
    splits.record_final({"rules": {"precision": 1.0}})
    with pytest.raises(splits.HeldOutError, match="already scored"):
        splits.record_final({"rules": {"precision": 1.0}})
    splits.record_final({"rules": {"precision": 0.9}}, rerun_reason="crash fix only, no tuning")
    log = json.loads((tmp_path / "heldout_log.json").read_text())
    assert len(log) == 2 and log[1]["rerun_reason"] == "crash fix only, no tuning"


class _P:
    def __init__(self, n, text):
        self.number, self.text = n, text


def test_retrieval_searches_preferred_sections_first():
    from tathya.locate.retrieve import Retriever
    from tathya.locate.sections import SectionIndex

    pages = [_P(i, "filler text about the company") for i in range(1, 41)]
    pages[9] = _P(10, "SUMMARY RESTATED STATEMENT OF PROFIT AND LOSS Revenue from operations 1,234.56 Finance costs")
    pages[29] = _P(30, "Note 21 Revenue from operations revenue from operations revenue from operations detail")
    idx = SectionIndex(ranges={"summary_financials": (9, 12), "restated_financials": (25, 35)}, toc_pages=[],
                       method="test")
    top = Retriever(pages, idx).top_pages("revenue_ops@FY2026", k=3)
    assert top[0][0] == 10  # summary statement beats the notes that repeat the label more often
    assert all(p in range(9, 13) or p in range(25, 36) for p, _ in top)
