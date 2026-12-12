"""Generalisation beyond the reference RHP, and calibration of the engine's confidence scores.

Three numbers are kept apart because they mean different things:
  * first runs (eval/generalisation/first_runs.json): each new RHP's score before any fix made in response to it,
    with gold labelled beforehand. This is the honest "will it work on another IPO?" answer.
  * current dev scores: the same RHPs after fixes, re-run now (optimistic; shows the gap closed, not generality).
  * LLM gap fill (var/deals/<id>/llm_score.json): the model path on a deal whose rules it was never tuned on.
  * held-out (eval/run_eval_heldout.json): scored ONCE by `eval/run_eval.py --set heldout --final`. This module never
    runs or scores a held-out RHP itself; it only renders that recorded run.
Calibration pools every prediction the deterministic engine made across all labelled RHPs and asks whether a
stated confidence of c means "right about c of the time" (reliability table + Brier score).
"""
from __future__ import annotations

import json
import pathlib
from typing import Any

from tathya.eval import splits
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
    dev = set(splits.dev())
    for d in sorted(p for p in (ROOT / "deals").iterdir() if (p / "gold.json").exists() and p.name in dev):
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
    return {"deals": deals, "calibration": calibration(preds), "first_run_snapshots": first_run_snapshots(),
            "heldout": heldout_final()}


def _run_eval():
    import importlib.util
    spec = importlib.util.spec_from_file_location("run_eval", ROOT / "eval" / "run_eval.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def first_run_snapshots() -> dict[str, Any]:
    """Score the frozen first-run JSONs (eval/generalisation/first_runs/, engine before any fix for those RHPs)
    against today's gold with the same scorer as eval/run_eval.py."""
    snap = ROOT / "eval" / "generalisation" / "first_runs"
    if not snap.exists():
        return {}
    score = _run_eval().score
    per, tot = {}, {"shown": 0, "correct_shown": 0, "gold_with_value": 0}
    for f in sorted(snap.glob("*.json")):
        gp = ROOT / "deals" / f.stem / "gold.json"
        if not gp.exists():
            continue
        gold = json.loads(gp.read_text())
        m = score(json.loads(f.read_text()), gold)["metrics"]["all"]
        per[f.stem] = {k: m[k] for k in tot} | {"precision": m["precision"], "recall": m["recall"]}
        latest = ROOT / "var" / "deals" / f.stem / "runs" / "latest.json"  # today's deterministic run (main() reran it)
        if latest.exists():
            n = score(json.loads(latest.read_text()), gold)["metrics"]["all"]
            per[f.stem]["now"] = {k: n[k] for k in ("precision", "recall", "correct_shown", "gold_with_value")}
        for k in tot:
            tot[k] += m[k]
    readme = (snap / "README.txt").read_text().splitlines()[0] if (snap / "README.txt").exists() else ""
    return {"per_deal": per, "pooled": {**tot, "precision": tot["correct_shown"] / tot["shown"] if tot["shown"] else None,
                                        "recall": tot["correct_shown"] / tot["gold_with_value"] if tot["gold_with_value"] else None},
            "engine": readme}


def heldout_final() -> dict[str, Any] | None:
    p = ROOT / "eval" / "run_eval_heldout.json"
    return json.loads(p.read_text()) if p.exists() else None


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
    L += render_first_runs(g.get("first_run_snapshots") or {}, g["deals"])
    L += render_heldout(g.get("heldout"))
    c = g["calibration"]
    L += ["", "Reading: on RHPs it was not tuned on, the rule extractor commits to fewer values and gets about 1 in 17 "
              "of them wrong (held-out, above); misses surface as NOT FOUND, never as estimates. Recall on new issuers "
              "comes mostly from the model gap fill, whose values always go to a reviewer.", "",
          "## Confidence calibration (deterministic engine, all labelled RHPs pooled)", "",
          f"{c['predictions']} committed values, {c['wrong']} wrong; Brier score "
          f"{c['brier']:.4f}." if c["brier"] is not None else "no predictions", "",
          "| confidence bin | n | mean confidence | observed accuracy |", "|---|---|---|---|"]
    L += [f"| {b['bin']} | {b['n']} | {b['mean_conf']:.3f} | {b['accuracy']:.1%} |" for b in c["table"]]
    L += ["", c["note"]]
    return L


def _pct(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def render_first_runs(fr: dict[str, Any], now: dict[str, Any]) -> list[str]:
    if not fr.get("per_deal"):
        return []
    L = ["", "### Dev RHPs: first run vs now", "",
         f"First run = the engine's frozen output on each RHP before any fix for it ({fr.get('engine', '')}; files in "
         "`eval/generalisation/first_runs/`), scored against today's gold. Now = the deterministic engine today, after "
         "fixes made on these same RHPs (dev: optimistic by construction).", "",
         "| RHP | first run P | first run R | now P | now R |", "|---|---|---|---|---|"]
    for d, m in fr["per_deal"].items():
        n = m.get("now")
        L.append(f"| {d} | {_pct(m['precision'])} | {_pct(m['recall'])} ({m['correct_shown']}/{m['gold_with_value']}) | "
                 + (f"{_pct(n['precision'])} | {_pct(n['recall'])} ({n['correct_shown']}/{n['gold_with_value']})"
                    if n else "n/a | n/a") + " |")
    p = fr["pooled"]
    L.append(f"| **pooled** | **{_pct(p['precision'])}** | **{_pct(p['recall'])}** ({p['correct_shown']}/{p['gold_with_value']}) | | |")
    return L


def render_heldout(h: dict[str, Any] | None) -> list[str]:
    L = ["", "## Held-out RHPs (scored once)", ""]
    if not h:
        return L + ["Not yet scored. `eval/run_eval.py --set heldout --final` runs it once and records it in "
                    "`eval/heldout_log.json`."]
    res = h["results"]
    log = splits.final_runs()
    entry = log[-1] if log else {}
    L += [f"Scored {h['date']} by `eval/run_eval.py --set heldout --final` on {', '.join(h['deals'])} at commit "
          f"`{entry.get('commit', '?')}` (`eval/heldout_log.json`). Extraction rules were frozen at `dec8bdc`, before "
          "any held-out page was reviewed; the changes since were made on dev evidence only (the two OCR precision "
          "guards in `2bad719` came from the dev scan) or are plumbing (model list, Gemini request format).", ""]
    if entry.get("rerun_reason"):
        L += [f"Note recorded with the run: {entry['rerun_reason']}", ""]
    L += [
          "| config | P (shown) | R | auto-verified P | auto-verified R | shown/gold | model calls | tokens in/out | "
          "USD at list price |", "|---|---|---|---|---|---|---|---|---|"]
    prices = json.loads((ROOT / "config" / "llm_prices.json").read_text())
    label = {"rules": "rules", "llm": "+ LLM gap fill", "ranker": "+ ranker"}
    for mode, r in res.items():
        m = r["pooled"]["all"]
        calls = sum((s.get("usage") or {}).get("calls") or 0 for s in r["per_deal"].values())
        tin = sum((s.get("usage") or {}).get("input_tokens") or 0 for s in r["per_deal"].values())
        tout = sum((s.get("usage") or {}).get("output_tokens") or 0 for s in r["per_deal"].values())
        reused = mode == "ranker" and any((s.get("usage") or {}).get("reused_llm_run") for s in r["per_deal"].values())
        usd, unpriced = 0.0, set()
        for s in r["per_deal"].values():
            for model, (i, o) in ((s.get("usage") or {}).get("tokens_by_model") or {}).items():
                rate = prices["per_million"].get(model)
                if rate:
                    usd += (i * rate["input"] + o * rate["output"]) / 1e6
                else:
                    unpriced.add(model)
        cost = "—" if not tin else f"${usd:.4f}" + (f" + unpriced {sorted(unpriced)}" if unpriced else "")
        L.append(f"| {label.get(mode, mode)} | {_pct(m['precision'])} | {_pct(m['recall'])} | {_pct(m['auto_precision'])} | "
                 f"{_pct(m['auto_recall'])} | {m['shown']}/{m['gold_with_value']} | "
                 + ("same run as + LLM" if reused else str(calls)) + f" | {tin:,}/{tout:,} | "
                 + ("same run" if reused else cost) + " |")
    cp = ROOT / "eval" / "run_eval_heldout_corrected.json"
    if cp.exists():
        cr = json.loads(cp.read_text())
        fixes = sorted({f for v in cr["corrections"].values() for c in v for f in c["fields"]})
        L += ["", f"Re-scored against corrected gold (`eval/rescore_heldout.py`; same engine outputs from "
                  f"`eval/heldout_runs/`, only gold changed): {len(fixes)} gold values corrected after the run "
                  f"({', '.join(cr['corrections'])}: {', '.join(fixes)}; reasons in each gold.json).", "",
              "| config | P (shown) | R | auto-verified P | auto-verified R | shown/gold |", "|---|---|---|---|---|---|"]
        for mode, r in cr["results"].items():
            m = r["pooled"]["all"]
            L.append(f"| {label.get(mode, mode)} | {_pct(m['precision'])} | {_pct(m['recall'])} | "
                     f"{_pct(m['auto_precision'])} | {_pct(m['auto_recall'])} | {m['shown']}/{m['gold_with_value']} |")
        L += ["", "The **+ ranker** row as recorded let the ranker promote values the engine had sent to review "
                  "(model-only values) to VERIFIED: a bug against the rule that model values always go to a reviewer. "
                  "Fixed after the run (the ranker can now only keep or withdraw VERIFIED; test "
                  "`test_ranker_never_promotes_a_value_the_engine_sent_to_review`); the re-scored row above applies "
                  "the fix to the same engine outputs."]
        res_c = cr["results"]
    else:
        res_c = res
    wrong_auto = [(d, w) for d, s in res_c[list(res_c)[-1]]["per_deal"].items() for w in s["wrong"]
                  if w["status"] == "verified"]
    L += ["", f"Wrong values that were auto-verified ({label.get(list(res_c)[-1])}, corrected gold): "
              f"**{len(wrong_auto)}**: " + "; ".join(f"{d} `{w['field_id']}`" for d, w in wrong_auto) + "."]
    L += ["", "| RHP | board | " + " | ".join(f"{label.get(m, m)} R" for m in res) + " | CPU s (rules) |",
          "|---|---|" + "---|" * len(res) + "---|"]
    first = next(iter(res.values()))["per_deal"]
    for d in first:
        L.append(f"| {d} | {splits.board(d)} | " + " | ".join(
            f"{_pct(res[m]['per_deal'][d]['metrics']['all']['recall'])} "
            f"({res[m]['per_deal'][d]['metrics']['all']['correct_shown']}/{res[m]['per_deal'][d]['metrics']['all']['gold_with_value']})"
            for m in res) + f" | {first[d].get('cpu_seconds', '')} |")
    fr = {f["deal"]: f for f in json.loads((ROOT / "eval" / "generalisation" / "first_runs.json").read_text())["runs"]}
    before = [d for d in first if d in fr]
    if before:
        L += ["", "Before/after on held-out RHPs that had an earlier recorded first run (an older engine, scored then on "
                  "the mandatory fields; `eval/generalisation/first_runs.json`):", "",
              "| RHP | first run (recorded) | " + " | ".join(f"final {label.get(m, m)}" for m in res) + " |",
              "|---|---|" + "---|" * len(res)]
        for d in before:
            f = fr[d].get("after_crash_fix") or fr[d]
            L.append(f"| {d} | {f['correct']}/{f['n']}" + (" (after a crash fix)" if fr[d].get("crash") else "") + " | "
                     + " | ".join(f"{res[m]['per_deal'][d]['metrics']['all']['correct_shown']}/"
                                  f"{res[m]['per_deal'][d]['metrics']['all']['gold_with_value']}" for m in res) + " |")
    for mode, r in res.items():
        partial = {d: (s["usage"].get("errors") or []) + ([s["usage"]["fallback"]] if s["usage"].get("fallback") else [])
                   for d, s in r["per_deal"].items()
                   if (s.get("usage") or {}).get("fallback") or "HTTP 429" in ((s.get("usage") or {}).get("errors") or [])}
        if mode == "llm" and partial:
            L += ["", f"**Partial:** the model path did not run fully on {', '.join(partial)} ("
                      f"{'; '.join(sorted({e for v in partial.values() for e in v}))}). Fields it never asked stay NOT FOUND."]
    L += ["", f"List prices: {prices['source']} (checked {prices['checked']}); the run itself used the free tier "
              "(billed USD 0)."]
    uns = {d: s.get("unsourced_shown") for m, r in res.items() for d, s in r["per_deal"].items() if s.get("unsourced_shown")}
    L += ["", "Values shown without a page and verbatim quote: " + (str(uns) if uns else "**0**") + "."]
    last = list(res)[-1]
    nf: dict[str, int] = {}
    for s in res[last]["per_deal"].values():
        for f in s["not_found"]:
            key = f.split("@")[0]
            nf[key] = nf.get(key, 0) + 1
    reasons_p = ROOT / "eval" / "notfound_reasons.json"
    reasons = json.loads(reasons_p.read_text()) if reasons_p.exists() else {}
    L += ["", f"Top 10 NOT FOUND fields ({label.get(last, last)}; count over held-out RHPs and periods; reasons from "
              "reading the pages after the run, `eval/notfound_reasons.json`):", "", "| field | misses | reason |", "|---|---|---|"]
    L += [f"| `{k}` | {v} | {reasons.get(k, 'not yet analysed')} |"
          for k, v in sorted(nf.items(), key=lambda x: (-x[1], x[0]))[:10]] or ["| none | | |"]
    return L


if __name__ == "__main__":
    out = main()
    print("\n".join(render(out)))
