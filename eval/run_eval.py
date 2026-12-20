# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Precision / recall / F1 of extraction per RHP and per field type, for each configuration.

    python eval/run_eval.py --set dev --modes rules            # tune on these
    python eval/run_eval.py --set dev --modes rules llm        # LLM gap fill (spends model calls)
    python eval/run_eval.py --set heldout --final --modes rules llm ranker   # ONCE; recorded in eval/heldout_log.json

Definitions (gold = data/gold-style labels in deals/<id>/gold.json, eval/gold/tonbo.json):
  * a value is SHOWN when the engine commits one (any status except not_found / rejected / conflict);
  * a value is AUTO-ACCEPTED when its status is "verified" (no reviewer action needed);
  * precision = correct shown / shown (fields the gold marks "absent" count as wrong if a value is shown);
  * recall = correct shown / gold fields that have a value;
  * auto precision and auto recall use auto-accepted values only. Precision is what makes values safe to trust,
    recall is what saves the analyst work; both are reported, never one alone.
Model usage (calls, tokens, USD when prices are configured) is logged per RHP.
"""
from __future__ import annotations

import argparse
import collections
import copy
import datetime as dt
import json
import pathlib
import sys
import time
from decimal import Decimal
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from tathya.eval import splits
from tathya.eval.harness import text_contains

BAD = ("not_found", "rejected", "conflict")
GROUP = {"financials": ["revenue_ops", "other_income", "total_income", "finance_costs", "dep_amort", "total_expenses",
                        "pbt", "pat", "eps_basic", "eps_diluted", "total_equity", "cash", "total_assets", "inventories",
                        "trade_receivables", "lt_borrowings", "st_borrowings", "ronw_reported", "nav_per_share"],
         "issue": ["issue_type", "face_value", "price_band_low", "price_band_high", "lot_size", "ofs_shares",
                   "fresh_issue_shares", "brlms", "registrar", "bid_open_date", "bid_close_date", "anchor_bid_date",
                   "listing_exchanges", "qib_portion_pct", "nii_portion_pct", "rii_portion_pct",
                   "employee_reservation_shares"],
         "capital": ["pre_offer_shares", "post_offer_shares", "promoter_group_pre_shares", "promoter_group_pre_pct",
                     "public_pre_pct", "employee_trust_shares", "promoter_ofs_row"],
         "issuer": ["company_name", "cin", "promoters", "business_summary", "industry_summary", "issuer_rating"],
         "valuation": ["peer_pe_avg", "peer_pe_low"], "objects": ["objects_of_offer", "company_receives_proceeds"],
         "risk": ["risk_"], "anchor": ["anchor_"]}


def group_of(fid: str) -> str:
    fam = fid.split("@")[0]
    for g, members in GROUP.items():
        if any(fam == m or (m.endswith("_") and fam.startswith(m)) or fam.startswith(m + "_") for m in members):
            return g
    return "other"


def gold_path(deal: str) -> pathlib.Path:
    return ROOT / "eval/gold/tonbo.json" if deal == "tonbo" else ROOT / "deals" / deal / "gold.json"


def run_path(deal: str) -> pathlib.Path:
    return ROOT / "var/runs/latest.json" if deal == "tonbo" else ROOT / "var/deals" / deal / "runs/latest.json"


def correct(g: dict, f: dict) -> bool:
    got = f.get("value")
    if g["type"] == "number":
        try:
            return Decimal(str(got)) == Decimal(g["expected"])
        except Exception:  # noqa: BLE001
            return False
    return all(text_contains(c, str(got)) for c in g.get("expected_contains", []))


def score(run: dict, gold: dict) -> dict[str, Any]:
    facts = run["facts"]
    c: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    misses, wrong = [], []
    for g in gold["fields"]:
        f = facts.get(g["field_id"]) or {}
        shown = f.get("value") is not None and f.get("validation_status") not in BAD
        auto = shown and f.get("validation_status") == "verified"
        has = g["type"] != "absent"
        ok = shown and has and correct(g, f)
        for key in ("all", f"type:{g['type'] if has else 'absent'}", f"group:{group_of(g['field_id'])}"):
            k = c[key]
            k["gold_with_value"] += has
            k["shown"] += shown
            k["correct_shown"] += ok
            k["auto"] += auto
            k["correct_auto"] += ok and auto
        if has and not shown:
            misses.append(g["field_id"])
        if shown and not ok:
            wrong.append({"field_id": g["field_id"], "got": str(f.get("value"))[:80], "status": f.get("validation_status"),
                          "expected": g.get("expected") or g.get("expected_contains") or "absent"})
    out = {}
    for key, k in c.items():
        p = k["correct_shown"] / k["shown"] if k["shown"] else None
        r = k["correct_shown"] / k["gold_with_value"] if k["gold_with_value"] else None
        out[key] = {**k, "precision": p, "recall": r,
                    "f1": (2 * p * r / (p + r)) if p and r else 0.0,
                    "auto_precision": k["correct_auto"] / k["auto"] if k["auto"] else None,
                    "auto_recall": k["correct_auto"] / k["gold_with_value"] if k["gold_with_value"] else None}
    # every value the reviewer is shown must carry its page and verbatim quote (all facts, not only gold fields)
    unsourced = sorted(fid for fid, f in facts.items() if f.get("value") is not None
                       and f.get("validation_status") not in BAD
                       and not ((f.get("source") or {}).get("page") and (f.get("source") or {}).get("snippet")))
    # reviewer workload: every value (gold field or not) that waits for a person, and why
    review = [fid for fid, f in facts.items() if f.get("value") is not None and f.get("validation_status") in
              ("needs_review", "conflict")]
    # safety checks of this round: nothing auto-verified with a failed unit check or a failed consistency check
    failed_cons = {x for c in run.get("consistency", []) if c.get("status") == "fail" for x in c["fields"]}
    unsafe = sorted(fid for fid, f in facts.items() if f.get("validation_status") == "verified" and (
        str(f.get("unit_check") or "").startswith("fail") or fid in failed_cons))
    return {"metrics": out, "not_found": misses, "wrong": wrong, "unsourced_shown": unsourced,
            "manual_review": len(review), "auto_verified_unsafe": unsafe}


# Ablation stages (cumulative). Every stage has this round's rule fixes; the toggles switch off only what the stage
# adds. The model stages share the eval-only answer cache (TATHYA_LLM_CACHE), so the model is paid for once.
STAGES = {
    "rules":   {"llm": False, "env": {}},                                                 # current engine, rules only
    "s_rules": {"llm": False, "env": {"TATHYA_UNITS": "legacy", "TATHYA_GATE": "off"}},
    "s_llm":   {"llm": True, "env": {"TATHYA_UNITS": "legacy", "TATHYA_GATE": "off"}},    # + model gap fill
    "s_units": {"llm": True, "env": {"TATHYA_UNITS": "new", "TATHYA_GATE": "off"}},       # + units fix
    "s_gate":  {"llm": True, "env": {"TATHYA_UNITS": "new", "TATHYA_GATE": "on"}},        # + consistency gate
    "llm":     {"llm": True, "env": {}},
}
STAGE_LABEL = {"s_rules": "rules", "s_llm": "+ model", "s_units": "+ units fix", "s_gate": "+ consistency gate",
               "ranker": "+ ranker", "rules": "rules (current)", "llm": "rules + model (current)"}


def run_mode(deal: str, mode: str, reuse: dict[str, Any] | None = None,
             ranker_model: dict[str, Any] | None = None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Score one configuration. "ranker" re-scores the last model run of the same deal (``reuse``): the ranker only
    re-decides statuses, so running the model again would spend quota for nothing. On dev, ``ranker_model`` is the
    model trained without this RHP (out-of-fold), so the dev ranker row is not in-sample."""
    import os

    from tathya.pipeline import run as run_pipeline
    t0 = time.process_time()
    w0 = time.perf_counter()
    if mode == "ranker" and reuse is not None:
        run = copy.deepcopy(reuse)
    else:
        st = STAGES["llm" if mode == "ranker" else mode]
        saved = {k: os.environ.get(k) for k in st["env"]}
        os.environ.update(st["env"])
        try:
            if deal == "tonbo":
                run_pipeline(use_llm=st["llm"], log=lambda *a: None)
            else:
                run_pipeline(deal=deal, use_llm=st["llm"], log=lambda *a: None)
        finally:
            for k, v in saved.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
        run = json.loads(run_path(deal).read_text())
    raw = copy.deepcopy(run)
    if mode == "ranker":
        from tathya.rank.ranker import apply_ranker
        apply_ranker(run, ranker_model)
    s = score(run, json.loads(gold_path(deal).read_text()))
    llm = run.get("llm") or {}
    gap = llm.get("gap_fill") or {}
    s["usage"] = {"calls": (llm.get("calls") or 0) + (gap.get("calls") or 0),
                  "provider": gap.get("provider") or llm.get("provider"), "model": gap.get("model") or llm.get("model"),
                  "input_tokens": gap.get("input_tokens"), "output_tokens": gap.get("output_tokens"),
                  "usd": gap.get("usd"), "fallback": llm.get("fallback") or gap.get("fallback"),
                  "models_used": gap.get("models_used"), "errors": gap.get("errors"),
                  "tokens_by_model": gap.get("tokens_by_model"),
                  "reused_llm_run": mode == "ranker" and reuse is not None}
    s["cpu_seconds"] = round(time.process_time() - t0, 1)
    s["wall_seconds"] = round(time.perf_counter() - w0, 1)
    return s, raw


def pooled(per: dict[str, dict]) -> dict[str, Any]:
    tot: dict[str, collections.Counter] = collections.defaultdict(collections.Counter)
    for s in per.values():
        for key, m in s["metrics"].items():
            for k in ("gold_with_value", "shown", "correct_shown", "auto", "correct_auto"):
                tot[key][k] += m[k]
    out = {}
    for key, k in sorted(tot.items()):
        p = k["correct_shown"] / k["shown"] if k["shown"] else None
        r = k["correct_shown"] / k["gold_with_value"] if k["gold_with_value"] else None
        out[key] = {**k, "precision": p, "recall": r, "f1": (2 * p * r / (p + r)) if p and r else 0.0,
                    "auto_precision": k["correct_auto"] / k["auto"] if k["auto"] else None,
                    "auto_recall": k["correct_auto"] / k["gold_with_value"] if k["gold_with_value"] else None}
    return out


def fmt(x: float | None) -> str:
    return "—" if x is None else f"{x * 100:.1f}%"


def table(results: dict[str, Any]) -> str:
    lines = ["| config | deal | P | R | F1 | auto-P | auto-R | shown/gold | calls |", "|---|---|---|---|---|---|---|---|---|"]
    for mode, res in results.items():
        for deal, s in list(res["per_deal"].items()) + [("**pooled**", {"metrics": res["pooled"], "usage": {}})]:
            m = s["metrics"]["all"]
            lines.append(f"| {mode} | {deal} | {fmt(m['precision'])} | {fmt(m['recall'])} | {fmt(m['f1'])} | "
                         f"{fmt(m['auto_precision'])} | {fmt(m['auto_recall'])} | {m['shown']}/{m['gold_with_value']} | "
                         f"{s.get('usage', {}).get('calls', '') or ''} |")
    return "\n".join(lines)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--set", choices=["dev", "heldout", "heldout_v2", "heldout_v3", "heldout_v4", "heldout_v5"], default="dev")
    ap.add_argument("--modes", nargs="+", default=["rules"], choices=list(STAGES) + ["ranker"])
    ap.add_argument("--stages", action="store_true", help="the five-stage ablation: s_rules s_llm s_units s_gate ranker")
    ap.add_argument("--deals", nargs="*")
    ap.add_argument("--final", action="store_true", help="the one recorded held-out scoring")
    ap.add_argument("--rerun-reason")
    a = ap.parse_args()
    if a.stages:
        a.modes = ["s_rules", "s_llm", "s_units", "s_gate", "ranker"]
    tag = {"heldout_v2": "v2", "heldout_v3": "v3", "heldout_v4": "v4", "heldout_v5": "v5"}.get(a.set)
    v2: bool | str = tag or False  # the locked set's tag ("v2", "v3"), or False for dev / held-out v1
    if a.set != "dev" and not a.final:
        sys.exit("Held-out deals are scored only with --final (once; recorded). Use --set dev to tune.")
    pool = splits.dev() if a.set == "dev" else (sorted(splits.locked_set(tag)) if tag else splits.heldout())
    deals = a.deals or pool
    if a.set == "dev":
        splits.assert_dev_all(deals, "dev evaluation")
    elif set(deals) - set(pool):
        sys.exit(f"--set {a.set} takes its own held-out deals only")
    if a.final and splits.final_runs(v2) and not a.rerun_reason:  # refuse before spending anything
        sys.exit(f"held-out already scored; see {splits.LOGS.get(tag, splits.LOG)} (pass --rerun-reason)")
    if tag:
        import os
        if os.environ.get(f"TATHYA_HELDOUT_{tag.upper()}") != "final":
            sys.exit(f"set TATHYA_HELDOUT_{tag.upper()}=final for the one held-out {tag} scoring")
        if not splits.tree_clean():
            sys.exit(f"commit first: the held-out {tag} scoring records the commit it ran on")
    deals = [d for d in deals if gold_path(d).exists()]
    results: dict[str, Any] = {}
    llm_runs: dict[str, dict[str, Any]] = {}
    oof: dict[str, dict[str, Any]] = {}
    for mode in a.modes:
        if mode == "ranker" and a.set == "dev":  # after the shipping-setting runs exist: train, then out-of-fold
            from tathya.rank.ranker import oof_models, train
            train()
            oof = oof_models([d for d in splits.dev() if gold_path(d).exists()])
        per = {}
        for d in deals:
            from tathya.rank.ranker import rhp_of
            per[d], raw = run_mode(d, mode, reuse=llm_runs.get(d), ranker_model=oof.get(rhp_of(d)))
            if mode != "ranker" and STAGES[mode]["llm"]:
                llm_runs[d] = raw  # the ranker re-decides the last model run
            m = per[d]["metrics"]["all"]
            print(f"{mode:7} {d:12} P {fmt(m['precision'])}  R {fmt(m['recall'])}  shown {m['shown']}/{m['gold_with_value']}",
                  flush=True)
        results[mode] = {"per_deal": per, "pooled": pooled(per)}
    stamp = dt.datetime.now(dt.UTC).isoformat(timespec="seconds")
    out = {"date": stamp, "set": a.set, "deals": deals, "modes": a.modes, "results": results}
    (ROOT / "eval" / f"run_eval_{a.set}.json").write_text(json.dumps(out, indent=1, default=str))
    if a.stages:  # the round-2 ablation is kept apart from routine dev runs, which overwrite run_eval_dev.json
        (ROOT / "eval" / f"round2_stages_{a.set}.json").write_text(json.dumps(out, indent=1, default=str))
    if a.final:
        splits.record_final({m: r["pooled"]["all"] for m, r in results.items()}, rerun_reason=a.rerun_reason, v2=v2)
    print(table(results))


if __name__ == "__main__":
    main()
