# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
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
    L += ["", "Reading (held-out v1, as scored then): on RHPs it was not tuned on, the rule extractor committed to fewer "
              "values and got about 1 in 17 of them wrong; misses surfaced as NOT FOUND, never as estimates. Round 2 "
              "below fixes those causes and re-measures on a new held-out set."]
    L += render_round2()
    c = g["calibration"]
    L += ["", "## Confidence calibration (deterministic engine, all labelled RHPs pooled)", "",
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
    L = ["", "## Held-out v1 (seen, now dev): scored once", ""]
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




# ---------------- accuracy round 2 ----------------
STAGE_LABEL = {"s_rules": "rules", "s_llm": "+ model", "s_units": "+ units fix", "s_gate": "+ consistency gate",
               "ranker": "+ ranker"}


def _usage_cells(r: dict) -> tuple[str, str]:
    calls = sum((s.get("usage") or {}).get("calls") or 0 for s in r["per_deal"].values())
    tin = sum((s.get("usage") or {}).get("input_tokens") or 0 for s in r["per_deal"].values())
    tout = sum((s.get("usage") or {}).get("output_tokens") or 0 for s in r["per_deal"].values())
    return str(calls), f"{tin:,}/{tout:,}"


def _stage_table(st: dict) -> list[str]:
    L = ["| stage | P (shown) | R | auto-verified P | auto-verified R | shown/gold | manual review (values) | "
         "model calls | tokens in/out |", "|---|---|---|---|---|---|---|---|---|"]
    for mode, r in st["results"].items():
        m = r["pooled"]["all"]
        rev = sum(s.get("manual_review", 0) for s in r["per_deal"].values())
        calls, tok = _usage_cells(r) if mode != "ranker" else ("same run as + gate", "same run")
        L.append(f"| {STAGE_LABEL.get(mode, mode)} | {_pct(m['precision'])} | {_pct(m['recall'])} | "
                 f"{_pct(m['auto_precision'])} | {_pct(m['auto_recall'])} | {m['shown']}/{m['gold_with_value']} | "
                 f"{rev} | {calls} | {tok} |")
    return L


def _safety(st: dict) -> list[str]:
    last = list(st["results"])[-1]
    r = st["results"][last]["per_deal"]
    uns = sum(len(s.get("unsourced_shown", [])) for s in r.values())
    unsafe = [(d, f) for d, s in r.items() for f in s.get("auto_verified_unsafe", [])]
    wrong_auto = [(d, w["field_id"]) for d, s in r.items() for w in s["wrong"] if w["status"] == "verified"]
    return [f"Checks ({STAGE_LABEL.get(last, last)} stage): values shown without page + verbatim quote: **{uns}**; "
            f"auto-verified values with a failed unit check or a failed consistency check: **{len(unsafe)}**"
            + (f" ({', '.join(f'{d} `{f}`' for d, f in unsafe)})" if unsafe else "")
            + f"; wrong values auto-verified: **{len(wrong_auto)}**"
            + (f" ({'; '.join(f'{d} `{f}`' for d, f in wrong_auto)})" if wrong_auto else "") + "."]


def _review_table(st: dict) -> list[str]:
    modes = [m for m in ("s_gate", "ranker") if m in st["results"]]
    L = ["| RHP | board | " + " | ".join(f"manual review ({STAGE_LABEL[m]})" for m in modes)
         + " | auto-verified | NOT FOUND (gold has a value) |", "|---|---|" + "---|" * len(modes) + "---|---|"]
    last = st["results"][modes[-1]]["per_deal"]
    for d, s in last.items():
        m = s["metrics"]["all"]
        L.append(f"| {d} | {splits.board(d)} | " + " | ".join(str(st["results"][x]["per_deal"][d].get("manual_review", "—"))
                                                            for x in modes)
                 + f" | {m['auto']} | {len(s['not_found'])} |")
    return L


def render_round2() -> list[str]:
    L = ["", "## Accuracy round 2 (units, wrong-value causes, consistency gate, ranker)", "",
         "Splits: the 7 held-out v1 RHPs were scored once and are now dev (19 RHPs + 2 SYNTHETIC scans + 2 new SME "
         "RHPs). A new held-out set (v2) was registered and locked (by folder, deal name and sha256) before any of its "
         "pages were read; it is labelled from its pages after the code freeze and scored once."]
    v2 = splits.splits().get("heldout_v2", {})
    if v2.get("excluded"):
        L += ["", "Held-out v2 as supplied had 5 RHPs; " + "; ".join(f"**{k}** excluded: {v['reason']}"
                                                                    for k, v in v2["excluded"].items())
              + f". Held-out v2 is therefore {len(v2.get('deals', {}))} RHPs ("
              + ", ".join(f"{k} ({v['board']})" for k, v in v2.get("deals", {}).items()) + ") plus one SYNTHETIC scan."]
    causes = json.loads((ROOT / "eval" / "round2_wrong_causes.json").read_text())
    import sys
    sys.path.insert(0, str(ROOT / "eval"))
    from run_eval import score  # same scorer as every table here
    wrong = []
    for f in sorted((ROOT / "eval" / "heldout_runs").glob("*_rules.json")):
        d = f.name.replace("_rules.json", "")
        s = score(json.loads(f.read_text()), json.loads((ROOT / "deals" / d / "gold.json").read_text()))
        wrong += [(d, w["field_id"]) for w in s["wrong"]]
    by: dict[str, list[str]] = {}
    for d, fid in wrong:
        c = causes["values"].get(f"{d} {fid}") or causes["values"].get(f"{d} {fid.split('@')[0]}") or "unclassified"
        by.setdefault(c, []).append(f"{d} `{fid}`")
    L += ["", f"### Wrong rule values on the v1 RHPs ({len(wrong)} values, by cause; fixed generically)", "",
          "| cause | values | generic fix |", "|---|---|---|"]
    for c, vals in sorted(by.items(), key=lambda kv: -len(kv[1])):
        L.append(f"| {c} | {len(vals)}: {', '.join(vals)} | {causes['causes'].get(c, {}).get('fix', '')} |")
    L += ["", causes["not_seen_in_v1"]]
    loc = ROOT / "eval" / "statement_locate.json"
    if loc.exists():
        sl = json.loads(loc.read_text())
        found = sum(1 for d in sl.values() for k in d.values() if k["reason"] == "found")
        L += ["", f"### Statement location (`eval/statement_locate.json`): {found}/{2 * len(sl)} statements located "
                  "on dev", "", "Weak RHPs' reasons before the fix: ICEL, section heading 'Summary of our financial "
                  "information' unmatched and statements starting mid-page; Matangi, dd-mm-yyyy period header; "
                  "Shyamdhani, 'ANNEXURE 1:' headings; TMC balance sheet, plural 'STATEMENTS'. Remaining misses: "
                  + ", ".join(f"{d} {k} ({v['reason']})" for d, x in sl.items() for k, v in x.items()
                              if v["reason"] != "found") + "."]
    for name, title in (("dev", "Dev (all dev RHPs; tuned on: optimistic)"),
                        ("heldout_v2", "Held-out v2 (scored once)")):
        p = ROOT / "eval" / f"round2_stages_{name}.json"
        L += ["", f"### {title}", ""]
        if not p.exists():
            L += ["Not yet scored."]
            continue
        st = json.loads(p.read_text())
        L += [f"Run {st['date']} on {len(st['deals'])} RHPs: {', '.join(st['deals'])}.", "",
              "Each row adds one step to the one above, on the same code (switches `TATHYA_UNITS=legacy`, "
              "`TATHYA_GATE=off`): **rules** and **+ model** use the old unit handling (one scale per document, the "
              "model converts); **+ units fix** reads the unit declared on each table, the model reports the unit it "
              "saw and code scales; **+ consistency gate** sends every value in a failed check to manual review; "
              "**+ ranker** may withdraw VERIFIED (never grant it). Model answers come from the eval answer cache "
              "(`TATHYA_LLM_CACHE`, Gemini flash-lite models, Public documents only), so every model stage sees the "
              "same answers; tokens are counted when an answer is first asked and show 0 on a replay.", ""]
        L += _stage_table(st) + [""] + _safety(st) + ["", "Reviewer workload per RHP:", ""] + _review_table(st)
        if name == "heldout_v2":
            log = splits.final_runs(v2=True)
            if log:
                L += ["", f"Recorded in `eval/heldout_v2_log.json`: {log[-1]['date']}, commit `{log[-1]['commit']}`."]
            mp_ = ROOT / "eval" / "round2_v2_misses.json"
            if mp_.exists():
                ms = json.loads(mp_.read_text())
                L += ["", "**Result against the goal:** auto-verified precision on held-out v2 is below the 99% target. "
                          + ms["note"], "", "Wrong values that were auto-verified:", ""]
                L += [f"- {w['values']}: got {w['got']}, gold {w['gold']}. Cause: {w['cause']}. "
                      f"Missing check: {w['missing_check']}." for w in ms["wrong_auto_verified"]]
                L += ["", "Top remaining misses, with reasons:", ""]
                L += [f"{i}. **{m['what']}**: {m['reason']}." for i, m in enumerate(ms["top_misses"], 1)]
                L += ["", f"Ranker on v2: {ms['ranker']}"]
            loc = ROOT / "eval" / "statement_locate_heldout_v2.json"
            if loc.exists():
                sl = json.loads(loc.read_text())
                L += ["", "Statement location on v2 (`eval/statement_locate_heldout_v2.json`, diagnosed after the "
                          "scoring): " + "; ".join(f"{d} {k}: {v['reason']}" for d, x in sl.items()
                                                    for k, v in x.items()) + "."]
    mp = ROOT / "models" / "ranker.json"
    if mp.exists():
        m = json.loads(mp.read_text())
        if "loro_min_fold_precision" in m:
            folds = m["folds"]
            L += ["", "### Ranker (logistic regression, leave-one-RHP-out)", "",
                  f"Trained on {m['n_candidates']} candidate values ({m['n_wrong']} wrong) from the runs of the current "
                  f"engine (`engine_tree` {m.get('engine_tree')}) in its shipping setting on {len(m['deals'])} dev "
                  "deals; features include the unit check and the consistency results. Runs of earlier engine "
                  "versions and of the ablation stages are excluded: they hold errors this engine no longer makes "
                  "(e.g. lakh tables at the wrong scale) that look like correct VERIFIED values on every feature, and "
                  "kept they made the every-fold threshold unreachable (the ranker then withdrew everything). "
                  f"Threshold {m['threshold']:.3f}: the lowest at which auto-accepted precision is ≥ 99% in **every** "
                  f"fold (worst fold {_pct(m['loro_min_fold_precision'])}); at it, out-of-fold precision "
                  f"{_pct(m['loro_precision_at_threshold'])} and recall of correct candidates "
                  f"{_pct(m['loro_recall_of_correct_candidates'])}. The ranker only keeps or withdraws the engine's "
                  "VERIFIED, so it can raise precision but never recall. The dev '+ ranker' row uses, for each RHP, "
                  "a model whose weights and threshold were both chosen without it (the other RHPs' out-of-fold scores come "
                  "from models that did see it: a second-order leak). On dev the gate alone already auto-verifies "
                  "nothing wrong, so here the ranker only costs recall; whether it earns its place is a held-out "
                  "question.", "",
                  "| fold (RHP) | candidates | wrong | auto-accepted | wrong accepted | precision | recall |",
                  "|---|---|---|---|---|---|---|"]
            for d, f in folds.items():
                L.append(f"| {d} | {f['candidates']} | {f['wrong']} | {f['accepted']} | {f['accepted_wrong']} | "
                         f"{_pct(f['precision'])} | {_pct(f['recall'])} |")
    rf = ROOT / "eval" / "retrieval_finetune.json"
    if rf.exists():
        r = json.loads(rf.read_text())
        L += ["", "### Retrieval (Prompt 1b): page recall for the field's gold page", "",
              f"{r['cv']}, {r['conditions']['bm25']['n']} labelled field pages (scans excluded). Fine-tuned = "
              f"bge-small-en-v1.5 tuned on dev pages of the other folds ({r['epochs']} epochs).", "",
              "| retriever | recall@1 | recall@3 | recall@5 |", "|---|---|---|---|"]
        for k, c in r["conditions"].items():
            L.append(f"| {k} | {_pct(c['recall@1'])} | {_pct(c['recall@3'])} | {_pct(c['recall@5'])} |")
        L += ["", f"Kept: {r['best']} (shipped as an int8 ONNX model, release asset `retriever-bge-small-tathya-v1`, "
                  "sha256-checked at start-up, BM25 fallback logged). `eval/retrieval.json` also holds the shipped "
                  "model scored on the dev pages it was trained on (in-sample, not a generalisation number)."]
    return L


if __name__ == "__main__":
    out = main()
    print("\n".join(render(out)))
