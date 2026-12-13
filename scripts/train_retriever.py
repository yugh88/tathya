# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Fine-tune the page retriever on DEV gold and measure it honestly: 3-fold cross-validation BY RHP (a model is never
scored on an RHP it was trained on). Runs on Apple MPS (or CPU); training only, the deployed server stays CPU-only.

Compared, all through the retriever's own section tiers (same fill order as tathya.locate.retrieve.Retriever):
  bm25                  the deployed retriever
  bm25+bge (base)       BM25 + BAAI/bge-small-en-v1.5, reciprocal-rank fusion
  bm25+bge (tuned)      the same with bge-small fine-tuned on the training folds (MultipleNegativesRankingLoss with
                        BM25 hard negatives)
  bm25>ce (base)        BM25 top-10 of each tier re-ranked by cross-encoder/ms-marco-MiniLM-L-6-v2 (RRF with BM25)
  bm25>ce (tuned)       the same cross-encoder fine-tuned on the training folds (binary cross-entropy)

Input: var/train/retrieval_dev.json (python -m tathya.eval.retrieval_export). Output: eval/retrieval_finetune.json;
with --export, the winning tuned model trained on ALL dev folds is saved to models/<name> (ONNX) and only if it beat
BM25 on recall@3 in cross-validation.

    python3 -m venv trainenv && trainenv/bin/pip install torch sentence-transformers "datasets<4" accelerate \
        "huggingface-hub<1.0" onnx onnxruntime "optimum[onnxruntime]"   # (versions used: eval/retrieval_finetune.json)
    trainenv/bin/python scripts/train_retriever.py [--epochs 2] [--export]
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import pathlib
import random
import time

import torch
from sentence_transformers import (
    CrossEncoder,
    InputExample,
    SentenceTransformer,
    losses,
)
from torch.utils.data import DataLoader

ROOT = pathlib.Path(__file__).resolve().parents[1]
BGE, CE = "BAAI/bge-small-en-v1.5", "cross-encoder/ms-marco-MiniLM-L-6-v2"
QPFX = "Represent this sentence for searching relevant passages: "
DEV = "mps" if torch.backends.mps.is_available() else "cpu"
SEED = 20261212
MAXLEN, BATCH = 384, 8  # fits MPS on an 18 GB laptop beside OCR; page text is capped at 2,000 characters (~500 tokens) anyway


def fill(tier_rankings: list[list[int]], k: int = 5) -> list[int]:
    out: list[int] = []
    for ranked in tier_rankings:
        for p in ranked:
            if p not in out:
                out.append(p)
            if len(out) >= k:
                return out
    return out


def rrf(*lists: list[int]) -> list[int]:
    s: collections.Counter = collections.Counter()
    for lst in lists:
        for r, p in enumerate(lst):
            s[p] += 1 / (60 + r)
    return [p for p, _ in sorted(s.items(), key=lambda x: -x[1])]


def bm25_order(tier: list[list]) -> list[int]:
    """BM25 ranking as the retriever applies it: zero-score pages only fill an empty list."""
    return [p for p, _ in tier]


def recall(fields: list[dict], ranker) -> dict:
    hits = collections.Counter()
    for f in fields:
        top = ranker(f)
        lo, hi = f["gold"]
        for k in (1, 3, 5):
            hits[k] += any(lo <= p <= hi for p in top[:k])
    n = len(fields)
    return {"n": n, **{f"recall@{k}": round(hits[k] / n, 3) for k in (1, 3, 5)}}


class EmbRanker:
    def __init__(self, model: SentenceTransformer, pages: dict):
        self.m, self.pages, self.cache = model, pages, {}

    def vec(self, deal: str, p: int):
        key = (deal, p)
        if key not in self.cache:
            self.cache[key] = None
        return key

    def prepare(self, fields: list[dict]) -> None:
        todo = sorted({(f["deal"], p) for f in fields for t in f["tiers"] for p, _ in t} - set(self.cache))
        if todo:
            vecs = self.m.encode([self.pages[d][str(p)] for d, p in todo], batch_size=32, normalize_embeddings=True,
                                 convert_to_tensor=True, show_progress_bar=False)
            self.cache.update({k: v for k, v in zip(todo, vecs, strict=True)})

    def __call__(self, f: dict) -> list[int]:
        q = self.m.encode([QPFX + f["query"]], normalize_embeddings=True, convert_to_tensor=True)[0]
        ranks = []
        for t in f["tiers"]:
            bm = bm25_order(t)
            if len(bm) > 1:
                sims = sorted(((float(q @ self.cache[(f["deal"], p)]), p) for p in bm), reverse=True)
                ranks.append(rrf(bm, [p for _, p in sims]))
            else:
                ranks.append(bm)
        return fill(ranks)


class CERanker:
    def __init__(self, model: CrossEncoder, pages: dict, top: int = 10):
        self.m, self.pages, self.top = model, pages, top

    def __call__(self, f: dict) -> list[int]:
        ranks = []
        for t in f["tiers"]:
            bm = bm25_order(t)
            head = bm[: self.top]
            if len(head) > 1:
                sc = self.m.predict([(f["query"], self.pages[f["deal"]][str(p)]) for p in head], show_progress_bar=False)
                ce = [p for _, p in sorted(zip(sc, head, strict=True), key=lambda x: -x[0])]
                ranks.append(rrf(head, ce) + bm[self.top:])
            else:
                ranks.append(bm)
        return fill(ranks)


def triplets(fields: list[dict], pages: dict, rng: random.Random, negs: int = 3) -> list[tuple[str, str, str]]:
    out = []
    for f in fields:
        lo, hi = f["gold"]
        allp = [p for t in f["tiers"] for p, _ in t]
        pos = [p for p in allp if lo <= p <= hi]
        if not pos:
            continue
        hard = [p for p in allp if not lo <= p <= hi][:8]
        for n in rng.sample(hard, min(negs, len(hard))):
            out.append((f["query"], pages[f["deal"]][str(pos[0])], pages[f["deal"]][str(n)]))
    return out


def tune_bge(train: list[dict], pages: dict, epochs: int, rng: random.Random) -> SentenceTransformer:
    m = SentenceTransformer(BGE, device=DEV)
    m.max_seq_length = MAXLEN
    ex = [InputExample(texts=[QPFX + q, p, n]) for q, p, n in triplets(train, pages, rng)]
    dl = DataLoader(ex, shuffle=True, batch_size=BATCH)
    m.fit(train_objectives=[(dl, losses.MultipleNegativesRankingLoss(m))], epochs=epochs, warmup_steps=10,
          show_progress_bar=False)
    return m


def tune_ce(train: list[dict], pages: dict, epochs: int, rng: random.Random) -> CrossEncoder:
    m = CrossEncoder(CE, num_labels=1, device=DEV, max_length=MAXLEN)
    ex = []
    for q, p, n in triplets(train, pages, rng):
        ex += [InputExample(texts=[q, p], label=1.0), InputExample(texts=[q, n], label=0.0)]
    m.fit(train_dataloader=DataLoader(ex, shuffle=True, batch_size=BATCH * 2), epochs=epochs, warmup_steps=10,
          show_progress_bar=False)
    return m


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--export", action="store_true")
    ap.add_argument("--export-only", action="store_true",
                    help="skip cross-validation: train the kept model on all dev RHPs (needs eval/retrieval_finetune.json)")
    a = ap.parse_args()
    data = json.loads((ROOT / "var/train/retrieval_dev.json").read_text())
    fields, pages = data["fields"], data["pages"]
    deals = sorted({f["deal"] for f in fields})
    rng = random.Random(SEED)
    order = deals[:]
    rng.shuffle(order)
    folds = [order[i::3] for i in range(3)]
    torch.manual_seed(SEED)
    if a.export_only:
        res = json.loads((ROOT / "eval" / "retrieval_finetune.json").read_text())
        if not res.get("kept"):
            raise SystemExit("cross-validation did not keep a tuned model; nothing to export")
        export(res["best"], fields, pages, a.epochs, random.Random(SEED + 1))
        return
    t0 = time.time()
    preds: dict[str, list] = collections.defaultdict(list)  # condition -> fields scored (pooled over folds)
    base_m = SentenceTransformer(BGE, device=DEV)
    base_m.max_seq_length = MAXLEN  # same truncation as the tuned model: a like-for-like comparison
    base_bge = EmbRanker(base_m, pages)
    base_ce = CERanker(CrossEncoder(CE, num_labels=1, device=DEV, max_length=MAXLEN), pages)
    base_bge.prepare(fields)
    per_fold = []
    for i, test_deals in enumerate(folds):
        test = [f for f in fields if f["deal"] in test_deals]
        train = [f for f in fields if f["deal"] not in test_deals]
        tb = EmbRanker(tune_bge(train, pages, a.epochs, rng), pages)
        tb.prepare(test)
        if DEV == "mps":
            torch.mps.empty_cache()
        tc = CERanker(tune_ce(train, pages, a.epochs, rng), pages)
        fold = {"test_deals": test_deals, "n_train_fields": len(train)}
        for name, rk in (("bm25", lambda f: fill([bm25_order(t) for t in f["tiers"]])), ("bm25+bge (base)", base_bge),
                         ("bm25+bge (tuned)", tb), ("bm25>ce (base)", base_ce), ("bm25>ce (tuned)", tc)):
            for f in test:
                preds[name].append((f, rk(f)))
            fold[name] = recall(test, rk)["recall@3"]
        per_fold.append(fold)
        print("fold", i, fold, f"{time.time() - t0:.0f}s", flush=True)
    res = {"date": dt.date.today().isoformat(), "device": DEV, "epochs": a.epochs, "max_len": MAXLEN, "batch": BATCH, "cv": "3-fold by RHP on dev",
           "folds": per_fold, "conditions": {}}
    for name, rows in preds.items():
        tops = {id(f): top for f, top in rows}
        res["conditions"][name] = recall([f for f, _ in rows], lambda f, tops=tops: tops[id(f)])
    res["seconds"] = round(time.time() - t0)
    best = max(res["conditions"], key=lambda k: res["conditions"][k]["recall@3"])
    res["best"] = best
    res["kept"] = best != "bm25" and res["conditions"][best]["recall@3"] > res["conditions"]["bm25"]["recall@3"]
    (ROOT / "eval" / "retrieval_finetune.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res["conditions"], indent=1), "best:", best, "kept:", res["kept"])
    if a.export and res["kept"]:
        export(best, fields, pages, a.epochs, random.Random(SEED + 1))


def export(best: str, fields: list[dict], pages: dict, epochs: int, rng: random.Random) -> None:
    """Train the kept model on ALL dev RHPs and save it (sentence-transformers format) to var/train/<name>;
    scripts/export_onnx.py turns it into the int8 ONNX file the CPU server loads."""
    name = "bge-small-tathya" if "bge" in best else "minilm-ce-tathya"
    m = tune_bge(fields, pages, epochs, rng) if "bge" in best else tune_ce(fields, pages, epochs, rng)
    dest = ROOT / "var" / "train" / name
    m.save(str(dest))
    print("saved", dest)


if __name__ == "__main__":
    main()
