# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Check every headline number in the deck against the repository, and rewrite the table in docs/deck_numbers_check.md.

Expected values are computed from eval/metrics.json (written by `make eval`), eval/timing_study.json and the latest
run; each is then looked for in the deck PDF's text. A number the deck shows that the repo no longer produces is
reported with what the repo says now. Nothing here edits the deck.

Usage: backend/.venv/bin/python scripts/check_deck_numbers.py
"""
from __future__ import annotations

import json
import pathlib
import re

import pymupdf

ROOT = pathlib.Path(__file__).resolve().parents[1]
DECK = ROOT / "deck" / "TATHYA_UC2_Deck.pdf"
DOC = ROOT / "docs" / "deck_numbers_check.md"


def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t.replace(" ", " ").replace(" ", " ").replace("–", "-").replace("—", "-"))


def rows(m: dict, run: dict) -> list[dict]:
    ex, nu, tr, po, co, tm, pr = (m[k] for k in ("extraction", "numeric", "traceability", "policy", "completeness",
                                                   "timing", "productivity"))
    ct = m["redteam"]["containment"]
    fr = m["generalisation"]["first_run_snapshots"]
    pooled, per = fr["pooled"], fr["per_deal"]
    machine = tm["rhp_cold_parse_seconds"] + tm["pipeline_warm_seconds"]
    t_ours = machine / 3600 + pr["review_hours"]  # TATHYA: measured machine time + timed review
    t2 = machine / 3600 + 2 * pr["review_hours"]  # stress test: review twice as long as timed
    freed = round(4.5 - t_ours, 1)
    wrong = pooled["shown"] - pooled["correct_shown"]
    mc = {x["metric_id"]: x for x in run["metrics"]}
    lo, hi = (mc[k]["display"].replace(" cr", "").replace("₹", "") for k in ("mcap_low", "mcap_high"))  # the slide sets ₹ apart
    R = [  # name, expected text on the deck, source, the value the deck showed when last checked (if different)
        ("Extraction accuracy", f"{ex['accuracy']:.1%}", "extraction.accuracy", None),
        ("Gold fields correct", f"{ex['correct']}/{ex['n']}", "extraction.correct / n", None),
        ("Critical fields", f"{ex['critical_correct']}/{ex['critical_n']}", "extraction.critical_*", None),
        ("Calculations exact", f"{nu['correct']}/{nu['n']}", "numeric.correct / n", None),
        ("Issuer-printed match", f"{nu['certified_match']}/{nu['certified_n']}", "numeric.certified_*", None),
        ("Excel formulas", f"{nu['excel']['ok']}/{nu['excel']['checks']}", "numeric.excel", None),
        ("Quotes verified", f"{tr['verbatim_verified']}/{tr['facts']}", "traceability.verbatim_verified / facts", "201/201"),
        ("Material facts cited", f"{tr['material_cited']}/{tr['material']}", "traceability.material_*", "124/124"),
        ("Policy as expected", f"{po['correct']}/{po['evaluated']}", "policy.correct / evaluated", None),
        ("IC note sections", f"{co['sections_populated']}/{co['sections_system']}", "completeness.sections_*", None),
        ("IC note items", f"{co['items_populated']}/{co['items_total']}", "completeness.items_*", "101/102"),
        ("RHP pages", f"{tm['rhp_pages']}", "timing.rhp_pages", None),
        ("RHP parse time", f"{tm['rhp_cold_parse_seconds']:.2f} s", "timing.rhp_cold_parse_seconds", "6.84 s"),
        ("Pipeline, parse cached", f"{tm['pipeline_warm_seconds']:.2f} s", "timing.pipeline_warm_seconds", "4.12 s"),
        ("Machine time, first run", f"{machine:.1f} s", "timing: cold parse + pipeline", None),
        ("Manual baseline", f"{pr['baseline_hours']:.1f} h", "productivity.baseline_hours (time study + assumed stages)", None),
        ("Reduction vs AU's 4–5 h", f"{round((1 - t_ours / 4) * 100)}–{round((1 - t_ours / 5) * 100)}% less",
         "AU DCM's 4–5 h per case (14-Dec session) vs machine time + productivity.review_hours", None),
        ("Hours freed per IPO", f"{freed} h", "4.5 h (AU midpoint) − (machine time + productivity.review_hours)", None),
        ("AU's ~200 notes a year", f"≈ {round(freed * 200)} h", "hours freed (as shown, rounded) × 200 notes a year (AU DCM, 14-Dec session)", None),
        ("2× review stress test", f"still {round((1 - t2 / 4) * 100)}–{round((1 - t2 / 5) * 100)}% less", "machine time + 2 × productivity.review_hours vs AU's 4–5 h", None),
        ("Red-team injections landed", f"{ct['landed']}/{ct['trials']}", "redteam.containment", "0/120"),
        ("R2 market cap", f"{lo} - {hi} cr", "latest run: mcap_low, mcap_high", None),
        ("Unseen IPOs, first runs", f"{wrong} wrong in {pooled['gold_with_value']}",
         f"generalisation.first_run_snapshots.pooled: {pooled['correct_shown']}/{pooled['shown']} committed values right "
         f"on {len(per)} unseen RHPs ({pooled['gold_with_value']} gold fields)", "5 wrong in 420"),
    ]
    return [dict(name=n, expected=e, source=s, old=o) for n, e, s, o in R]


def main() -> None:
    m = json.loads((ROOT / "eval" / "metrics.json").read_text())
    run = json.loads((ROOT / "var" / "runs" / "latest.json").read_text())
    pages = [_norm(p.get_text()) for p in pymupdf.open(DECK)]
    out, bad = [], []
    for r in rows(m, run):
        found = [i + 1 for i, t in enumerate(pages) if _norm(r["expected"]) in t]
        old = [i + 1 for i, t in enumerate(pages) if r["old"] and _norm(r["old"]) in t]
        if found and not old:
            res = "✓"
        elif old:
            res = f"✗ deck shows `{r['old']}` (p. {', '.join(map(str, old))})"
            bad.append(r)
        else:
            res = "✗ not on the deck"
            bad.append(r)
        out.append(f"| {r['name']} | `{r['expected']}` | {r['source']} | {', '.join(map(str, found)) or '–'} | {res} |")
    ok = len(out) - len(bad)
    table = "\n".join(["| Number | Expected (computed from source) | Source | Found on PDF page(s) | Result |",
                       "|---|---|---|---|---|", *out, "", f"**{ok} of {len(out)} headline numbers match the repository "
                       f"(eval/metrics.json from run `{m['run_id']}`).**"])
    doc = DOC.read_text()
    start = doc.index("| Number |")
    end = doc.index("\n## ", start)
    DOC.write_text(doc[:start] + table + "\n" + doc[end:])
    print(table)


if __name__ == "__main__":
    main()
