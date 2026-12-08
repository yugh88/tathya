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
    if cmd in ("eval", "all"):
        from tathya.eval.harness import main as ev

        ev()
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
