"""Command line: python -m tathya.cli {ingest|eval|outputs|all}"""
from __future__ import annotations

import sys


def main(argv: list[str]) -> int:
    cmd = argv[1] if len(argv) > 1 else "ingest"
    if cmd in ("ingest", "all"):
        from tathya.pipeline import run

        r = run(use_llm=None if "--llm" in argv else ("--llm" in argv))
        print(f"{r.run_id}: {len(r.facts)} facts, {len(r.metrics.records)} metrics, "
              f"{len(r.exceptions.items)} exceptions, policy={r.policy.conclusion} in {r.seconds:.1f}s")
    if cmd in ("outputs", "all"):
        from tathya.outputs.build import build_all

        for p in build_all():
            print("wrote", p)
    if cmd in ("eval", "all"):
        from tathya.eval.harness import main as ev

        ev()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
