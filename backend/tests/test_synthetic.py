# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Synthetic edge cases (SYNTHETIC data built in code): every expected behaviour must hold."""
from tathya.eval.synthetic import main


def test_all_synthetic_edge_cases_behave_as_expected():
    out = main()
    assert out["passed"] == out["n"] >= 16, [r for r in out["rows"] if not r["ok"]]
