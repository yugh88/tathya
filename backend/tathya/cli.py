"""Command line: python -m tathya.cli {ingest|eval|outputs|all}"""
from __future__ import annotations

import sys


def _load_env() -> None:
    """Read KEY=VALUE pairs from the repo .env into os.environ (values are never printed)."""
    import os
    import pathlib

    env = pathlib.Path(__file__).resolve().parents[2] / ".env"
    if env.exists():
        for line in env.read_text().splitlines():
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


def main(argv: list[str]) -> int:
    _load_env()
    cmd = argv[1] if len(argv) > 1 else "ingest"
    if cmd in ("ingest", "all"):
        from tathya.pipeline import run

        r = run(use_llm=None if "--llm" in argv else ("--llm" in argv))
        print(f"{r.run_id}: {len(r.facts)} facts, {len(r.metrics.records)} metrics, "
              f"{len(r.exceptions.items)} exceptions, policy={r.policy.conclusion} in {r.seconds:.1f}s")
    if cmd in ("outputs", "all"):
        from tathya.outputs.build import main as out_main

        out_main()
    if cmd == "timing":  # export the team time study for the deck
        import json

        from tathya.review.store import ROOT, ReviewStore
        from tathya.review.timing import summary

        st = ReviewStore()
        timed = [x.run_id for x in st.actions() if x.kind == "timing"]  # the run the team study was done on
        rp = ROOT / "var" / "runs" / (f"{timed[-1]}.json" if timed else "latest.json")
        run = json.loads((rp if rp.exists() else ROOT / "var" / "runs" / "latest.json").read_text())
        out = summary(st.actions(run["run_id"]), run=run)
        if "--exclude-manual" in argv and out.get("manual"):  # e.g. answers were known before the stopwatch ran
            i = argv.index("--exclude-manual") + 1
            out["manual_excluded"] = argv[i] if i < len(argv) else "excluded"
        (ROOT / "eval" / "timing_study.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
        print(json.dumps({k: out[k] for k in ("manual", "review")}, indent=1, ensure_ascii=False))
    if cmd in ("eval", "all"):
        from tathya.eval.harness import main as ev

        ev()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
