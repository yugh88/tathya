# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Page-retrieval recall on DEV gold: for each labelled field, is the gold page among the top-k pages retrieved?

Writes eval/retrieval.json. Held-out deals are refused (tathya.eval.splits.assert_dev): retrieval is tuned here.
    python -m tathya.eval.retrieval_eval                # BM25 only
    python -m tathya.eval.retrieval_eval --embedder BAAI/bge-small-en-v1.5   # hybrid (RRF)
    python -m tathya.eval.retrieval_eval --embedder ../models/bge-small-tathya   # the fine-tuned int8 ONNX export
    (that model was trained on these same dev RHPs: its recall here is IN-SAMPLE; the honest figure is the 3-fold
    cross-validation in eval/retrieval_finetune.json)
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import hashlib
import json
import pathlib
import time
from typing import Any

from tathya.eval import splits
from tathya.ingest.parse import parse_pdf
from tathya.locate.retrieve import Retriever, family
from tathya.locate.sections import build_index

ROOT = pathlib.Path(__file__).resolve().parents[3]


def gold_file(deal: str) -> pathlib.Path:
    return ROOT / "eval/gold/tonbo.json" if deal == "tonbo" else ROOT / "deals" / deal / "gold.json"


def rhp_file(deal: str, name: str) -> pathlib.Path:
    return (ROOT / "inputs/public" if deal == "tonbo" else ROOT / "deals" / deal / "inputs/public") / name


def page_range(p: Any) -> tuple[int, int]:
    s = str(p).split("-")
    return int(s[0]), int(s[-1])


def evaluate(deals: list[str], embedder: Any | None = None, ks: tuple[int, ...] = (1, 3, 5)) -> dict[str, Any]:
    splits.assert_dev_all(deals, "retrieval tuning")
    hits = dict.fromkeys(ks, 0)
    n = 0
    misses: collections.Counter = collections.Counter()
    per_deal = {}
    t0 = time.process_time()
    for deal in deals:
        g = json.loads(gold_file(deal).read_text())
        rhp_fields = [f for f in g["fields"] if f.get("type") != "absent" and f.get("page") and "RHP" in str(f.get("doc", ""))]
        if not rhp_fields:
            continue
        path = rhp_file(deal, rhp_fields[0]["doc"])
        pages = parse_pdf(path, ROOT / "var/cache", hashlib.sha256(path.read_bytes()).hexdigest(), ocr=False)
        r = Retriever(pages, build_index(pages), embedder)
        dh, dn = 0, 0
        for f in rhp_fields:
            lo, hi = page_range(f["page"])
            top = [p for p, _ in r.top_pages(f["field_id"], k=max(ks))]
            n += 1
            dn += 1
            for k in ks:
                if any(lo <= p <= hi for p in top[:k]):
                    hits[k] += 1
            if any(lo <= p <= hi for p in top[:3]):
                dh += 1
            else:
                misses[family(f["field_id"])] += 1
        per_deal[deal] = {"n": dn, "recall@3": round(dh / dn, 3)}
    return {"n": n, **{f"recall@{k}": round(hits[k] / n, 3) for k in ks}, "per_deal": per_deal,
            "top_misses@3": misses.most_common(10), "cpu_seconds": round(time.process_time() - t0, 1)}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--embedder", default=None)
    ap.add_argument("--deals", nargs="*", default=None)
    a = ap.parse_args()
    deals = a.deals or [d for d in splits.dev() if gold_file(d).exists() and not d.endswith("_scan")]  # text layer
    emb = None
    if a.embedder and (pathlib.Path(a.embedder) / "card.json").exists():  # our int8 ONNX export (CPU, no torch)
        from tathya.locate.embed import OnnxEmbedder
        emb = OnnxEmbedder(a.embedder)
    elif a.embedder:
        from fastembed import TextEmbedding
        emb = TextEmbedding(a.embedder) if not pathlib.Path(a.embedder).exists() else TextEmbedding(
            model_name=a.embedder, specific_model_path=a.embedder)
    res = {"date": dt.date.today().isoformat(), "retriever": "bm25" + (f"+{a.embedder} (RRF)" if a.embedder else ""),
           "deals": deals, **evaluate(deals, emb)}
    out = ROOT / "eval" / "retrieval.json"
    hist = json.loads(out.read_text()) if out.exists() else []
    hist = [h for h in hist if h["retriever"] != res["retriever"]] + [res]
    out.write_text(json.dumps(hist, indent=1))
    print(json.dumps({k: v for k, v in res.items() if k != "per_deal"}, indent=1))


if __name__ == "__main__":
    main()
