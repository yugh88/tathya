# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Export the dev retrieval task for model training (scripts/train_retriever.py): for every labelled field of every
DEV RHP, the query the retriever builds, its section tiers with their BM25 ranking, the gold page(s), and the text
of every candidate page (first 2,000 characters, as the embedder sees it). Held-out deals are refused.

    python -m tathya.eval.retrieval_export          # writes var/train/retrieval_dev.json (gitignored)
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys

from tathya.eval import splits
from tathya.eval.retrieval_eval import gold_file, page_range, rhp_file
from tathya.ingest.parse import parse_pdf
from tathya.locate.retrieve import COVER, Retriever, family, period_terms, spec_for
from tathya.locate.sections import build_index

ROOT = pathlib.Path(__file__).resolve().parents[3]


def export(deals: list[str]) -> dict:
    splits.assert_dev_all(deals, "retrieval training data")
    out: dict = {"deals": deals, "fields": [], "pages": {}}
    for deal in deals:
        g = json.loads(gold_file(deal).read_text())
        fields = [f for f in g["fields"] if f.get("type") != "absent" and f.get("page") and "RHP" in str(f.get("doc", ""))]
        if not fields:
            continue
        path = rhp_file(deal, fields[0]["doc"])
        pages = parse_pdf(path, ROOT / "var/cache", hashlib.sha256(path.read_bytes()).hexdigest(), ocr=False)
        idx = build_index(pages)
        r = Retriever(pages, idx)
        used: set[int] = set()
        for f in fields:
            spec = spec_for(f["field_id"])
            query = f"{spec.get('query', '')} {spec.get('desc', '')} {period_terms(f['field_id'])}"
            tiers = []
            for sec in spec.get("sections", []):
                ps = list(range(COVER[0], min(COVER[1], len(pages)) + 1)) if sec == "cover" else idx.pages(sec)
                if family(f["field_id"]).startswith("risk_") and ps:
                    ps = ps[:8]
                if ps:
                    tiers.append(ps)
            if not tiers:
                tiers = [[p.number for p in pages]]
            ranked = []
            seen: set[int] = set()
            for ps in tiers:
                cand = [p for p in ps if p not in seen]
                ranked.append([[p, s] for p, s in r.bm.bm25(query, cand)])
                seen.update(cand)
                used.update(cand)
            lo, hi = page_range(f["page"])
            out["fields"].append({"deal": deal, "field_id": f["field_id"], "family": family(f["field_id"]),
                                  "query": query, "tiers": ranked, "gold": [lo, hi]})
        out["pages"][deal] = {str(p): pages[p - 1].text[:2000] for p in sorted(used)}
        print(deal, len(fields), "fields", len(used), "candidate pages", flush=True)
    return out


if __name__ == "__main__":
    ds = sys.argv[1:] or [d for d in splits.dev() if gold_file(d).exists() and not d.endswith("_scan")]
    res = export(ds)
    dest = ROOT / "var" / "train" / "retrieval_dev.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(res))
    print(dest, len(res["fields"]), "fields")
