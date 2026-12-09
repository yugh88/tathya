"""Generalisation beyond the reference RHP, and calibration of the engine's confidence scores.

Three numbers are kept apart because they mean different things:
  * first runs (eval/generalisation/first_runs.json): each new RHP's score before any fix made in response to it,
    with gold labelled beforehand. This is the honest "will it work on another IPO?" answer.
  * current dev scores: the same RHPs after fixes, re-run now (optimistic; shows the gap closed, not generality).
  * LLM gap fill (var/deals/<id>/llm_score.json): the model path on a deal whose rules it was never tuned on.
Calibration pools every prediction the deterministic engine made across all labelled RHPs and asks whether a
stated confidence of c means "right about c of the time" (reliability table + Brier score).
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

from tathya.eval.harness import extraction_accuracy

ROOT = pathlib.Path(__file__).resolve().parents[3]
BINS = [(0.0, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 0.95), (0.95, 1.0001)]


def _classify(run: dict, gold: dict) -> dict[str, Any]:
    ex = extraction_accuracy(run, gold)
    facts = run["facts"]
    st = lambda f: (facts.get(f) or {}).get("validation_status")  # noqa: E731
    rows = ex["rows"]
    wrong = [r for r in rows if not r["ok"] and r["got"] is not None and st(r["field_id"]) not in ("not_found", None)]
    return {"correct": ex["correct"], "n": ex["n"], "accuracy": ex["accuracy"],
            "missing": sum(1 for r in rows if not r["ok"] and r not in wrong),
            "wrong_verified": [r["field_id"] for r in wrong if st(r["field_id"]) == "verified"],
            "wrong_flagged": [r["field_id"] for r in wrong if st(r["field_id"]) != "verified"],
            "rows": rows}


def _predictions(run: dict, rows: list[dict]) -> list[tuple[float, bool]]:
    """(confidence, correct) for every field where the engine committed to a value."""
    out = []
    for r in rows:
        f = run["facts"].get(r["field_id"])
        if f is None or r["got"] is None or f.get("validation_status") in ("not_found", "rejected", "conflict"):
            continue
        out.append((float(f.get("confidence") or 0), bool(r["ok"])))
    return out


def calibration(preds: list[tuple[float, bool]]) -> dict[str, Any]:
    table = []
    for lo, hi in BINS:
        b = [(c, ok) for c, ok in preds if lo <= c < hi]
        if b:
            table.append({"bin": f"{lo:.2f}–{min(hi, 1):.2f}", "n": len(b), "mean_conf": sum(c for c, _ in b) / len(b),
                          "accuracy": sum(ok for _, ok in b) / len(b)})
    brier = sum((c - ok) ** 2 for c, ok in preds) / len(preds) if preds else None
    wrong = sum(not ok for _, ok in preds)
    return {"predictions": len(preds), "wrong": wrong, "brier": brier, "table": table,
            "fit": "not fitted" if wrong < 10 else "fit isotonic",
            "note": f"Only {wrong} wrong committed values across all RHPs: too few to fit a calibrator honestly. "
                    "Confidence is reported as-is; misses surface as NOT FOUND, not as low-confidence values."}


def main(rerun: bool = True) -> dict[str, Any]:
    from tathya.pipeline import run as run_pipeline

    first = json.loads((ROOT / "eval" / "generalisation" / "first_runs.json").read_text())["runs"]
    deals: dict[str, Any] = {}
    preds: list[tuple[float, bool]] = []
    tonbo_run = json.loads((ROOT / "var" / "runs" / "latest.json").read_text())
    t = _classify(tonbo_run, json.loads((ROOT / "eval" / "gold" / "tonbo.json").read_text()))
    preds += _predictions(tonbo_run, t.pop("rows"))
    deals["tonbo"] = {**t, "role": "reference (anchors developed here)"}
    for d in sorted(p for p in (ROOT / "deals").iterdir() if (p / "gold.json").exists()):
        if rerun:
            run_pipeline(deal=d.name, use_llm=False, log=lambda *a: None)
        run = json.loads((ROOT / "var" / "deals" / d.name / "runs" / "latest.json").read_text())
        gold = json.loads((d / "gold.json").read_text())
        c = _classify(run, gold)
        preds += _predictions(run, c.pop("rows"))
        fr = next((f for f in first if f["deal"] == d.name), None)
        entry = {**c, "case": gold.get("case"), "first_run": fr,
                 "role": "held-out (never tuned on)" if fr and fr.get("still_heldout") else "dev (fixed after its first run)"}
        ls = ROOT / "eval" / "generalisation" / f"{d.name}_llm_score.json"  # copied from var/deals/<id>/ after a model run
        if ls.exists():
            entry["llm_gap_fill"] = json.loads(ls.read_text())
        deals[d.name] = entry
    return {"deals": deals, "calibration": calibration(preds)}


def render(g: dict[str, Any]) -> list[str]:
    L = ["", "## Generalisation beyond Tonbo (other public RHPs)", "",
         "First runs are the honest measure: gold labelled first, scored before any fix (commit order in git).", "",
         "| RHP | role at first run | first run | wrong values | now (deterministic) | wrong now |", "|---|---|---|---|---|---|"]
    for name, d in g["deals"].items():
        fr = d.get("first_run")
        first = f"**{fr['correct']}/{fr['n']}** ({fr['correct'] / fr['n']:.0%})" if fr else "n/a"
        fw = ", ".join(fr["wrong_values"]) if fr and fr["wrong_values"] else ("0" if fr else "n/a")
        if fr and fr.get("crash"):
            ac = fr["after_crash_fix"]
            first = f"**crashed** ({fr['crash'].split(':')[0]}); after a generic crash fix **{ac['correct']}/{ac['n']}**"
            fw = ", ".join(ac["wrong_values"]) + " (" + ac["wrong_reason"] + ")"
        now_w = d["wrong_verified"] + d["wrong_flagged"]
        L.append(f"| {name} | {fr['role_at_first_run'] if fr else d['role']} | {first} | {fw} | {d['correct']}/{d['n']} "
                 f"({d['accuracy']:.0%}) | {', '.join(now_w) if now_w else '0'} |")
    for name, d in g["deals"].items():
        lg = d.get("llm_gap_fill")
        if lg:
            L += ["", f"LLM gap fill on {name} (model path never tuned on this RHP; public document only): "
                      f"**{lg['correct']}/{lg['n']}** fields correct ({lg['correct_verified']} verified by rules, "
                      f"{lg['correct_needs_review']} queued for review, of which "
                      f"{lg['llm'].get('filled', 0) + lg['llm'].get('gap_fill', {}).get('merge', {}).get('filled', 0)} "
                      "were found only by the model); wrong values verified: "
                      f"{len(lg['wrong_verified'])}, wrong but flagged for review: {len(lg['wrong_flagged'])}; "
                      f"model calls {lg['llm'].get('gap_fill', {}).get('calls', 'n/a')}."]
            gf = lg["llm"].get("gap_fill", {})
            if gf.get("fallback"):
                L += ["", f"**Partial run:** the gap fill stopped after {gf.get('calls')} calls ({gf['fallback']}: the "
                          "free-tier API allows 20 requests per model per day). It returned "
                          f"{gf.get('returned')} values, all verbatim-verified; the remaining missing fields were never "
                          "asked. This is a lower bound on what the model path recovers, not its ceiling."]
    c = g["calibration"]
    L += ["", "Reading: the rule-based extractor is precise (almost every value it commits to is right) but its recall on "
              "RHPs drafted differently is low; misses surface as NOT FOUND, never as guesses. Recall on new issuers "
              "comes from the model gap fill, whose values always go to a reviewer.", "",
          "## Confidence calibration (deterministic engine, all labelled RHPs pooled)", "",
          f"{c['predictions']} committed values, {c['wrong']} wrong; Brier score "
          f"{c['brier']:.4f}." if c["brier"] is not None else "no predictions", "",
          "| confidence bin | n | mean confidence | observed accuracy |", "|---|---|---|---|"]
    L += [f"| {b['bin']} | {b['n']} | {b['mean_conf']:.3f} | {b['accuracy']:.1%} |" for b in c["table"]]
    L += ["", c["note"]]
    return L


if __name__ == "__main__":
    out = main()
    print("\n".join(render(out)))
