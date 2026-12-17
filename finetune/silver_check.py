# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Hand-check of the silver tier (brief 1.2c: 10% hand-checked). A seeded 10% sample of the silver extraction examples
is printed as review cards: each target value with its quote and, for statement rows, the column the value sits in
and the period the page's own header gives that column. The reviewer's verdict per target is recorded in
finetune/silver_handcheck.json (in git) with the sample's hash, so the check can be audited and repeated.

    backend/.venv/bin/python finetune/silver_check.py cards   # write the cards to finetune/data/silver_cards.txt
    backend/.venv/bin/python finetune/silver_check.py summary # totals from finetune/silver_handcheck.json
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import random
import re
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = ROOT / "finetune" / "data"
SEED = 20261217


def sample() -> list[tuple[dict, dict]]:
    rows = [json.loads(x) for x in (DATA / "train.jsonl").read_text().splitlines()]
    metas = [json.loads(x) for x in (DATA / "train.meta.jsonl").read_text().splitlines()]
    silver = [(r, m) for r, m in zip(rows, metas, strict=True) if m["task"] == "extract" and m["tier"] == "silver"]
    silver.sort(key=lambda x: (x[1]["deal"], x[1]["locator"]))
    k = max(1, round(len(silver) / 10))
    return random.Random(SEED).sample(silver, k)


def cards() -> None:
    sys.path.insert(0, str(ROOT / "backend"))
    from tathya.extract.common import statement_periods
    out, n_targets = [], 0
    smp = sample()
    for r, m in smp:
        user, ans = r["messages"][1]["content"], json.loads(r["messages"][2]["content"])
        pages = dict(re.findall(r'<document_page number="(\d+)">\n(.*?)\n</document_page>', user, re.DOTALL))
        out.append(f"=== {m['deal']} / {m['locator']}")
        for key, v in ans.items():
            if key == "_unit":
                out.append(f"  _unit: {v}")
                continue
            for e in v if isinstance(v, list) else [v]:
                n_targets += 1
                if isinstance(v, list):
                    t = pages.get(str(e["page"]), "")
                    pers = statement_periods(t)
                    nums = re.findall(r"\(?\d[\d,]*\.\d+\)?|\b-\b", e["quote"])
                    col = next((i for i, x in enumerate(nums) if x.strip("()") == e["value"].strip("()")), None)
                    out.append(f"  {key} {e['period']} = {e['value']} | col {col} of {len(nums)}; header periods "
                               f"{pers} | quote: {e['quote'][:150]}")
                else:
                    out.append(f"  {key} = {e['value'][:120]} | p{e['page']} | quote: {e['quote'][:200]}")
    h = hashlib.sha256(json.dumps([m for _, m in smp], sort_keys=True).encode()).hexdigest()[:16]
    (DATA / "silver_cards.txt").write_text(f"sample {len(smp)} examples, {n_targets} targets, hash {h}\n"
                                           + "\n".join(out) + "\n")
    print(f"{len(smp)} examples, {n_targets} targets, sample hash {h}")


def summary() -> None:
    d = json.loads((ROOT / "finetune" / "silver_handcheck.json").read_text())
    v = [t["verdict"] for ex in d["examples"] for t in ex["targets"]]
    print({x: v.count(x) for x in sorted(set(v))}, "of", len(v))


if __name__ == "__main__":
    {"cards": cards, "summary": summary}[sys.argv[1] if len(sys.argv) > 1 else "cards"]()
