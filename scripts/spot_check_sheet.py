# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Spot-check sheet: a random 10% (at least 3) of the labelled values of every gold file, for a person to check by
hand against the RHP page. Fixed seed, so the sample is reproducible and cannot be picked after the fact.

    python scripts/spot_check_sheet.py            # writes data/gold_review/spot_check.csv
Fill the 'checked_by', 'ok (y/n)' and 'note' columns; a 'n' is fixed in data/gold_review/<deal>.yaml and the gold
re-promoted (scripts/gold_promote.py), and the spot_check line of that gold file is updated.
"""
from __future__ import annotations

import csv
import json
import math
import pathlib
import random

ROOT = pathlib.Path(__file__).resolve().parents[1]
SEED = 20261212


def main() -> None:
    splits = json.loads((ROOT / "data" / "splits.json").read_text())
    deals = [d for d in splits["dev"] + splits["heldout"] if not d.endswith("_scan")]
    rows = []
    for deal in sorted(deals):
        p = ROOT / "eval/gold/tonbo.json" if deal == "tonbo" else ROOT / "deals" / deal / "gold.json"
        if not p.exists():
            continue
        gold = json.loads(p.read_text())
        labelled = [f for f in gold["fields"] if f["type"] != "absent"]
        k = max(3, math.ceil(0.10 * len(labelled)))
        rng = random.Random(f"{SEED}:{deal}")
        for f in sorted(rng.sample(labelled, min(k, len(labelled))), key=lambda f: (int(str(f.get("page") or 0).split("-")[0]), f["field_id"])):
            rows.append({"deal": deal, "split": "heldout" if deal in splits["heldout"] else "dev",
                         "rhp": f.get("doc") or gold.get("case", "").split(" ")[0], "page": f.get("page"),
                         "field_id": f["field_id"],
                         "gold_value": f.get("expected") or "; ".join(f.get("expected_contains") or []),
                         "as_printed": f.get("printed", ""), "quote_on_page": (f.get("quote") or "")[:200],
                         "checked_by": "", "ok (y/n)": "", "note": ""})
    out = ROOT / "data" / "gold_review" / "spot_check.csv"
    with out.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    print(out, len(rows), "values from", len({r["deal"] for r in rows}), "RHPs")


if __name__ == "__main__":
    main()
