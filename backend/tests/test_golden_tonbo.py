# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Golden regression on the real Tonbo filings (skipped if inputs/public is absent, e.g. in CI)."""
import json
import pathlib

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
RHP = list((ROOT / "inputs" / "public").glob("tonbo_RHP*.pdf"))
pytestmark = pytest.mark.skipif(not RHP, reason="public inputs not downloaded (scripts/fetch_public.sh)")


@pytest.fixture(scope="module")
def run_and_gold(tmp_path_factory):
    from tathya.pipeline import run

    var = tmp_path_factory.mktemp("var")  # never the working var/: its latest run, review state and audit chain stay as they are
    if (ROOT / "var" / "cache").is_dir():  # parsed pages are cached by SHA-256: same bytes, same pages
        (var / "cache").symlink_to(ROOT / "var" / "cache")
    r = run(use_llm=False, log=lambda *a: None, var=var)
    run_json = json.loads((var / "runs" / "latest.json").read_text())
    gold = json.loads((ROOT / "eval" / "gold" / "tonbo.json").read_text())
    return r, run_json, gold


def test_extraction_accuracy_at_least_95(run_and_gold):
    from tathya.eval.harness import extraction_accuracy

    ex = extraction_accuracy(run_and_gold[1], run_and_gold[2])
    assert ex["accuracy"] >= 0.95, ex["misses"]
    assert ex["critical_correct"] == ex["critical_n"]


def test_numeric_100_and_certified(run_and_gold):
    from tathya.eval.harness import numeric_accuracy

    nu = numeric_accuracy(run_and_gold[1], run_and_gold[2])
    assert nu["correct"] == nu["n"], [r for r in nu["rows"] if not r["ok"]]
    assert nu["certified_match"] == nu["certified_n"] >= 9


def test_citations_complete_and_policy_blocked(run_and_gold):
    from tathya.eval.harness import policy_eval, traceability

    tr = traceability(run_and_gold[1])
    assert tr["coverage"] == 1.0 and tr["citations_rejected"] == 0
    po = policy_eval(run_and_gold[1])
    assert po["blocked"] and po["correct"] == po["rules_in_policy"]


def test_as_of_guard_and_no_fabrication(run_and_gold):
    r = run_and_gold[0]
    assert r.facts["issuer_rating"].value is None and r.facts["issuer_rating"].validation_status == "not_found"
    used = {f.source.file for f in r.facts.values() if f.source}
    assert "tonbo_jmfl_55F3FDCC.pdf" not in used  # basis-of-allotment ad is after the as-of date
    assert r.metrics.get("fresh_proceeds_high").result == 0  # OFS-only: company receives nothing
