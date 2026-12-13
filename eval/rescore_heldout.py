# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Re-score the recorded held-out final against the CURRENT gold, without running the engine again.

The engine's outputs from the one final run are kept in eval/heldout_runs/<deal>_{rules,llm}.json ("ranker" = the
llm run with the ranker applied, as in eval/run_eval.py). Only gold corrections (each listed in the deal's gold.json
under "corrections") can change these scores; the recorded scores stay in eval/run_eval_heldout.json.
Writes eval/run_eval_heldout_corrected.json.
    backend/.venv/bin/python eval/rescore_heldout.py
"""
from __future__ import annotations

import copy
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval"))

from run_eval import gold_path, pooled, score
from tathya.rank.ranker import apply_ranker


def main() -> None:
    rec = json.loads((ROOT / "eval" / "run_eval_heldout.json").read_text())
    out = {"recorded": rec["date"], "deals": rec["deals"], "results": {}, "corrections": {}}
    for mode in rec["modes"]:
        per = {}
        for d in rec["deals"]:
            run = json.loads((ROOT / "eval" / "heldout_runs" / f"{d}_{'rules' if mode == 'rules' else 'llm'}.json").read_text())
            run = copy.deepcopy(run)
            if mode == "ranker":
                apply_ranker(run)
            gold = json.loads(gold_path(d).read_text())
            s = score(run, gold)
            s["usage"] = rec["results"][mode]["per_deal"][d].get("usage")
            s["cpu_seconds"] = rec["results"][mode]["per_deal"][d].get("cpu_seconds")
            per[d] = s
            if gold.get("corrections"):
                out["corrections"][d] = gold["corrections"]
        out["results"][mode] = {"per_deal": per, "pooled": pooled(per)}
    (ROOT / "eval" / "run_eval_heldout_corrected.json").write_text(json.dumps(out, indent=1, default=str))
    for mode in rec["modes"]:
        a, b = rec["results"][mode]["pooled"]["all"], out["results"][mode]["pooled"]["all"]
        print(f"{mode:7} recorded P {a['precision']:.3f} R {a['recall']:.3f} | corrected gold P {b['precision']:.3f} "
              f"R {b['recall']:.3f} auto-P {b['auto_precision']:.3f} auto-R {b['auto_recall']:.3f}")


if __name__ == "__main__":
    main()
