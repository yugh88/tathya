# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Candidate ranker: decides which extracted values are auto-accepted and which go to a reviewer.

It never changes a value. For every value the engine shows, it scores how likely the value is right from features
that do not look at the value itself: where it was cited (the SEBI section it should sit in? the page retrieval
ranks first for this field?), which extractor produced it and whether a second one agreed, whether its verbatim
citation verified, and whether the cross-field consistency checks passed. A value is auto-accepted only when its
citation verified, no consistency check failed and its score clears a threshold chosen on DEV data so that
auto-accepted precision is at least 99% (leave-one-deal-out). Everything else is NEEDS REVIEW.

Model: L2 logistic regression (scikit-learn), stored as plain JSON coefficients (models/ranker.json), CPU-only.
Training data: every engine run stored for DEV deals (all engine versions), labelled with the dev gold; held-out
deals are refused (tathya.eval.splits.assert_dev).
    python -m tathya.rank.ranker train      (python -m tathya.rank.ranker compare: logistic vs LightGBM)
"""
from __future__ import annotations

import json
import math
import pathlib
from collections import defaultdict
from decimal import Decimal
from functools import lru_cache
from typing import Any

from tathya.eval import splits

ROOT = pathlib.Path(__file__).resolve().parents[3]
MODEL = ROOT / "models" / "ranker.json"
GROUPS = ["financials", "issue", "capital", "issuer", "valuation", "objects", "risk", "anchor"]
BAD = ("not_found", "rejected", "conflict")
FEATURES = ["bias", "engine_verified", "is_number", "confidence", "citation_ok", "cons_pass", "cons_fail", "llm", "llm_only",
            "agree_two", "disagree", "in_section", "retr_top1", "retr_top3", "per_period", "rhp", "unit_pass",
            "unit_fail", "cons_fail_n"] + \
           [f"g_{g}" for g in GROUPS]


@lru_cache(maxsize=64)
def _doc_ctx(sha: str) -> Any:
    from tathya.ingest.parse import Page, Word
    from tathya.locate.retrieve import Retriever
    from tathya.locate.sections import build_index
    for c in [ROOT / "var" / "cache"] + list((ROOT / "var" / "deals").glob("*/cache")):
        f = c / f"{sha}.pages.json"
        if f.exists():
            raw = json.loads(f.read_text())
            pages = [Page(**{**p, "words": [Word(**w) for w in p["words"]]}) for p in raw]
            idx = build_index(pages)
            return idx, Retriever(pages, idx)
    return None


def _group(fid: str) -> str:
    import sys
    sys.path.insert(0, str(ROOT / "eval"))
    from run_eval import group_of  # same grouping as the report
    return group_of(fid)


def features(run: dict, fid: str, f: dict) -> list[float]:
    from tathya.locate.retrieve import spec_for
    src = f.get("source") or {}
    docs = {d["filename"]: d for d in run.get("documents", [])}
    doc = docs.get(src.get("file") or "")
    page = src.get("page")
    in_sec = top1 = top3 = 0.0
    if doc and page and doc.get("doc_type") == "rhp":
        ctx = _doc_ctx(doc["sha256"])
        if ctx:
            idx, ret = ctx
            secs = spec_for(fid).get("sections", [])
            in_sec = float(any((s == "cover" and int(page) <= 3) or int(page) in idx.pages(s) for s in secs))
            top = [p for p, _ in ret.top_pages(fid, k=3)]
            top1 = float(bool(top) and top[0] == int(page))
            top3 = float(int(page) in top)
    cons = [c for c in run.get("consistency", []) if fid in c["fields"]]
    ext = f.get("extractor") or ""
    agr = f.get("agreement") or ""
    note = f.get("note") or ""
    g = _group(fid)
    row = {"bias": 1.0, "engine_verified": float(f.get("engine_status", f.get("validation_status")) == "verified"),
           "is_number": float(isinstance(f.get("value"), int | float) or _is_num(f.get("value"))),
           "confidence": float(f.get("confidence") or 0), "citation_ok": float("citation REJECTED" not in note),
           "cons_pass": float(sum(c["status"] == "pass" for c in cons) > 0),
           "cons_fail": float(sum(c["status"] == "fail" for c in cons) > 0),
           "llm": float(ext.startswith("llm")), "llm_only": float(agr == "llm_only"),
           "agree_two": float(agr == "deterministic+llm"), "disagree": float(agr == "extractors_disagree"),
           "in_section": in_sec, "retr_top1": top1, "retr_top3": top3, "per_period": float("@" in fid),
           "rhp": float(bool(doc) and doc.get("doc_type") == "rhp"),
           "unit_pass": float(f.get("unit_check") == "pass"),
           "unit_fail": float(str(f.get("unit_check") or "").startswith("fail")),
           "cons_fail_n": float(sum(c["status"] == "fail" for c in cons))}
    row.update({f"g_{x}": float(g == x) for x in GROUPS})
    return [row[k] for k in FEATURES]


def _is_num(v: Any) -> bool:
    try:
        Decimal(str(v))
        return True
    except Exception:  # noqa: BLE001
        return False


def _correct(g: dict, f: dict) -> bool:
    if g["type"] == "absent":
        return False
    if g["type"] == "number":
        try:
            return Decimal(str(f.get("value"))) == Decimal(g["expected"])
        except Exception:  # noqa: BLE001
            return False
    from tathya.eval.harness import text_contains  # the scorer's own rule (whole numbers, calendar dates)
    return all(text_contains(c, str(f.get("value"))) for c in g.get("expected_contains", []))


def _run_files(deal: str) -> list[pathlib.Path]:
    d = ROOT / "var" / "runs" if deal == "tonbo" else ROOT / "var" / "deals" / deal / "runs"
    return sorted(p for p in d.glob("RUN-*.json"))


def _engine_ok(run: dict, tree: str | None) -> bool:
    """Train only on runs of the current committed engine. Runs of earlier engine versions hold errors since fixed
    (e.g. a Notes column read as figures) that look like correct VERIFIED values on every feature: kept, they only
    teach the ranker that VERIFIED can't be trusted and make the every-fold threshold unreachable."""
    e = run.get("engine") or {}
    shipping = e.get("units", "on") != "legacy" and e.get("gate", "on") != "off"  # not an ablation stage's run
    return tree is not None and e.get("tree") == tree and not e.get("dirty") and shipping


def dataset(deals: list[str], tree: str | None = None) -> tuple[list[list[float]], list[int], list[str]]:
    splits.assert_dev_all(deals, "ranker training")
    if tree is None:
        from tathya.pipeline import engine_stamp
        tree = engine_stamp()["tree"]
    X: list[list[float]] = []
    y: list[int] = []
    grp: list[str] = []
    for deal in deals:
        gp = ROOT / "eval/gold/tonbo.json" if deal == "tonbo" else ROOT / "deals" / deal / "gold.json"
        if not gp.exists():
            continue
        gold = {g["field_id"]: g for g in json.loads(gp.read_text())["fields"]}
        seen: set[tuple] = set()
        for rf in _run_files(deal):
            try:
                run = json.loads(rf.read_text())
            except json.JSONDecodeError:
                continue
            if not _engine_ok(run, tree):
                continue
            for fid, f in run.get("facts", {}).items():
                g = gold.get(fid)
                if g is None or f.get("value") is None or f.get("validation_status") in BAD:
                    continue
                key = (fid, str(f.get("value")), (f.get("source") or {}).get("page"), f.get("extractor"),
                       f.get("agreement"))
                if key in seen:  # the same candidate from many identical runs counts once
                    continue
                seen.add(key)
                X.append(features(run, fid, f))
                y.append(int(_correct(g, f)))
                grp.append(deal)
    return X, y, grp


def _sigmoid(z: float) -> float:
    return 1 / (1 + math.exp(-max(-30.0, min(30.0, z))))


def predict(model: dict, x: list[float]) -> float:
    return _sigmoid(sum(w * v for w, v in zip(model["coef"], x, strict=True)))


def rhp_of(deal: str) -> str:
    """Folds are by document: a SYNTHETIC scan of an RHP is the same RHP (never train on one, test on the other)."""
    return deal[: -len("_scan")] if deal.endswith("_scan") else deal


def choose_threshold_per_fold(scores: list[float], y: list[int], folds: list[str], target: float = 0.99
                              ) -> dict[str, Any]:
    """Lowest threshold at which auto-accepted precision is >= target in EVERY leave-one-RHP-out fold (a fold that
    accepts nothing passes). Returns the threshold, the worst fold's precision and the share of correct candidates
    accepted (recall over candidates)."""
    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    n_f: dict[str, int] = defaultdict(int)
    tp_f: dict[str, int] = defaultdict(int)
    bad: set[str] = set()  # folds currently below target
    best: dict[str, Any] = {"threshold": 1.01, "min_fold_precision": None, "recall": 0.0, "accepted": 0,
                            "precision": None}
    acc = tp = 0
    k = 0
    while k < len(order):  # descending sweep; ties enter together
        s_ = scores[order[k]]
        while k < len(order) and scores[order[k]] == s_:
            i = order[k]
            fo = folds[i]
            n_f[fo] += 1
            tp_f[fo] += y[i]
            acc += 1
            tp += y[i]
            (bad.add if tp_f[fo] / n_f[fo] < target else bad.discard)(fo)
            k += 1
        if not bad:
            best = {"threshold": s_, "min_fold_precision": min(tp_f[f] / n_f[f] for f in n_f),
                    "recall": tp / max(1, sum(y)), "accepted": acc, "precision": tp / acc}
    return best


def choose_threshold(scores: list[float], y: list[int], target: float = 0.99) -> tuple[float, float, float]:
    """Lowest threshold whose accepted set has precision >= target; returns (t, precision, share accepted)."""
    best = (1.01, 1.0, 0.0)
    pairs = sorted(zip(scores, y, strict=True), reverse=True)
    tp = 0
    for n, (s, lab) in enumerate(pairs, start=1):
        tp += lab
        if tp / n >= target:
            best = (s, tp / n, n / len(pairs))
    return best


def train(deals: list[str] | None = None, C: float = 1.0) -> dict[str, Any]:
    from sklearn.linear_model import LogisticRegression
    deals = deals or [d for d in splits.dev()]
    X, y, grp = dataset(deals)
    if len(set(y)) < 2:
        raise RuntimeError("need both right and wrong candidates to train")
    oof = [0.0] * len(y)
    folds = [rhp_of(g) for g in grp]
    by: dict[str, list[int]] = defaultdict(list)
    for i, g in enumerate(folds):
        by[g].append(i)
    for d, idx in by.items():  # leave-one-RHP-out: the threshold is chosen on scores for unseen RHPs
        tr = [i for i in range(len(y)) if folds[i] != d]
        if len({y[i] for i in tr}) < 2:
            continue
        m = LogisticRegression(C=C, max_iter=2000, fit_intercept=False).fit([X[i] for i in tr], [y[i] for i in tr])
        for i, p in zip(idx, m.predict_proba([X[i] for i in idx])[:, 1], strict=True):
            oof[i] = float(p)
    sel = choose_threshold_per_fold(oof, y, folds)
    t = sel["threshold"]
    fold_stats = {}
    for d, idx in sorted(by.items()):
        acc = [i for i in idx if oof[i] >= t]
        fold_stats[d] = {"candidates": len(idx), "wrong": sum(1 - y[i] for i in idx), "accepted": len(acc),
                         "accepted_wrong": sum(1 - y[i] for i in acc),
                         "precision": (sum(y[i] for i in acc) / len(acc)) if acc else None,
                         "recall": sum(y[i] for i in acc) / max(1, sum(y[i] for i in idx))}
    full = LogisticRegression(C=C, max_iter=2000, fit_intercept=False).fit(X, y)
    model = {"kind": "logistic", "features": FEATURES, "coef": [float(c) for c in full.coef_[0]], "threshold": t,
             "target_precision": 0.99, "threshold_rule": "lowest threshold with auto-accepted precision >= 99% in "
             "every leave-one-RHP-out fold", "loro_min_fold_precision": sel["min_fold_precision"],
             "loro_precision_at_threshold": sel.get("precision"), "loro_recall_of_correct_candidates": sel["recall"],
             "folds": fold_stats, "n_candidates": len(y), "n_wrong": len(y) - sum(y), "deals": sorted(set(grp)),
             "engine_tree": __import__("tathya.pipeline", fromlist=["engine_stamp"]).engine_stamp()["tree"],
             "note": "trained on DEV deals only (held-out v2 refused), on runs of the current committed engine only "
                     "(engine_tree); folds by RHP (a scan shares its RHP's fold)"}
    MODEL.parent.mkdir(parents=True, exist_ok=True)
    MODEL.write_text(json.dumps(model, indent=1))
    return model


@lru_cache(maxsize=1)
def _dataset_cached(deals: tuple[str, ...]) -> tuple[list[list[float]], list[int], list[str]]:
    return dataset(list(deals))


def oof_models(deals: list[str]) -> dict[str, dict[str, Any]]:
    """One model per dev RHP, trained on the other RHPs only, with its threshold chosen (every-fold rule) on the
    other RHPs' out-of-fold scores, so neither the weights nor the threshold saw the RHP it is scored on. Used to
    score the ranker stage on dev. (The other RHPs' out-of-fold scores come from models that did see this RHP: a
    second-order leak, stated in the report.)"""
    from sklearn.linear_model import LogisticRegression
    stored = json.loads(MODEL.read_text())
    from tathya.pipeline import engine_stamp
    if stored.get("engine_tree") != engine_stamp()["tree"]:
        raise RuntimeError("models/ranker.json was trained on another engine's runs: run `ranker train` first")
    X, y, grp = _dataset_cached(tuple(deals))
    folds = [rhp_of(g) for g in grp]
    models, oof = {}, [0.0] * len(y)
    for r in sorted(set(folds)):
        tr = [i for i in range(len(y)) if folds[i] != r]
        te = [i for i in range(len(y)) if folds[i] == r]
        m = LogisticRegression(C=1.0, max_iter=2000, fit_intercept=False).fit([X[i] for i in tr], [y[i] for i in tr])
        models[r] = m
        for i, p_ in zip(te, m.predict_proba([X[i] for i in te])[:, 1], strict=True):
            oof[i] = float(p_)
    out = {}
    for r, m in models.items():
        others = [i for i in range(len(y)) if folds[i] != r]
        sel = choose_threshold_per_fold([oof[i] for i in others], [y[i] for i in others], [folds[i] for i in others])
        out[r] = {**stored, "coef": [float(c) for c in m.coef_[0]], "threshold": sel["threshold"],
                  "note": f"out-of-fold: weights and threshold chosen without {r}"}
    return out


def compare(deals: list[str] | None = None) -> dict[str, Any]:
    """Logistic regression vs LightGBM (CPU), same features, same leave-one-deal-out protocol: out-of-fold scores
    for every candidate, then the share auto-accepted at >= 99% precision and the ROC AUC. Writes eval/ranker_compare.json."""
    import lightgbm as lgb
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import roc_auc_score
    deals = deals or list(splits.dev())
    X, y, grp = dataset(deals)
    makers = {"logistic": lambda: LogisticRegression(C=1.0, max_iter=2000, fit_intercept=False),
              "lightgbm": lambda: lgb.LGBMClassifier(n_estimators=200, learning_rate=0.05, num_leaves=8,
                                                     min_child_samples=10, device_type="cpu", verbose=-1)}
    out: dict[str, Any] = {"n_candidates": len(y), "n_wrong": len(y) - sum(y), "deals": sorted(set(grp)),
                           "protocol": "leave-one-deal-out on DEV; threshold = lowest score with pooled OOF precision >= 99%"}
    for name, mk in makers.items():
        oof = [0.0] * len(y)
        for d in sorted(set(grp)):
            tr = [i for i in range(len(y)) if grp[i] != d]
            te = [i for i in range(len(y)) if grp[i] == d]
            m = mk().fit([X[i] for i in tr], [y[i] for i in tr])
            for i, pr in zip(te, m.predict_proba([X[i] for i in te])[:, 1], strict=True):
                oof[i] = float(pr)
        t, prec, share = choose_threshold(oof, y)
        out[name] = {"auc": round(float(roc_auc_score(y, oof)), 4), "precision_at_threshold": round(prec, 4),
                     "share_auto_accepted": round(share, 4), "threshold": t}
    out["kept"] = "lightgbm" if out["lightgbm"]["share_auto_accepted"] > out["logistic"]["share_auto_accepted"] + 0.05 \
        else "logistic"
    out["rule"] = "LightGBM replaces logistic only if it auto-accepts >5 points more at the same 99% precision"
    (ROOT / "eval" / "ranker_compare.json").write_text(json.dumps(out, indent=1))
    return out


def apply_ranker(run: dict, model: dict | None = None) -> dict[str, int]:
    """Set each shown value's status from the ranker: auto-accept (verified) or needs_review. Values unchanged."""
    model = model or json.loads(MODEL.read_text())
    c = {"auto": 0, "review": 0}
    for fid, f in run.get("facts", {}).items():
        if f.get("value") is None or f.get("validation_status") in BAD:
            continue
        f.setdefault("engine_status", f.get("validation_status"))  # the engine's own verdict, kept for audit
        x = features(run, fid, f)
        p = predict(model, x)
        f["rank_p"] = round(p, 4)
        # the ranker can only keep or withdraw the engine's VERIFIED, never grant it: a value the engine sent to
        # review (every model-extracted value, any conflict or failed check) stays with the reviewer
        ok = (f["engine_status"] == "verified" and p >= model["threshold"] and x[FEATURES.index("citation_ok")]
              and not x[FEATURES.index("cons_fail")] and not x[FEATURES.index("unit_fail")])
        if ok:
            f["validation_status"] = "verified"
            c["auto"] += 1
        else:
            if f.get("validation_status") == "verified":
                f["note"] = (f.get("note", "") + f" | ranker score {p:.2f} below auto-accept {model['threshold']:.2f}: "
                             "reviewer to confirm").strip(" |")
            f["validation_status"] = "needs_review"
            c["review"] += 1
    return c


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["train"]:
        m = train()
        print(json.dumps({k: v for k, v in m.items() if k != "coef"}, indent=1))
        print(dict(zip(m["features"], [round(c, 2) for c in m["coef"]], strict=True)))
    elif sys.argv[1:] == ["compare"]:
        print(json.dumps(compare(), indent=1))
