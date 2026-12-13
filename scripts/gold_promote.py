# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Promote a reviewed draft (deals/<id>/gold_draft.json) to gold (deals/<id>/gold.json).

The review decisions live in data/gold_review/<id>.yaml, so every label has a trail:
    reviewed_by: ...           reviewed_on: YYYY-MM-DD
    accept_located: true       # every value located verbatim on its page was read against that quote and accepted
    overrides:                 # anything else, decided against the page text
      fresh_issue_shares: {absent: "stated only as an amount; share count [●]"}
      revenue_ops@FY2026: {expected: "18442110000", page: 78, printed: "18,442.11", why: "Total revenue row"}
      promoters: {expected_contains: ["PROFESSIONALLY MANAGED"], page: 1}
      risk_03: {drop: "no third risk heading on the pages shown; not labelled"}
A field that is neither located nor overridden stops the promotion: nothing becomes gold by default.
Usage: python scripts/gold_promote.py veritas [more...]
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import re
import sys
from decimal import Decimal

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from tathya.ingest.parse import normalise, parse_pdf
from tathya.locate.retrieve import spec_for

UNITS = {"face_value": "INR/share", "eps_basic": "INR/share", "eps_diluted": "INR/share", "qib_portion_pct": "%",
         "peer_pe_avg": "x"}
TEXT_SPLIT = {"promoters", "brlms"}


def unit_of(fid: str) -> str | None:
    fam = fid.split("@")[0]
    if fam in UNITS:
        return UNITS[fam]
    if "@" in fid:
        return "INR"
    return "shares" if fam.endswith("shares") or fam.startswith("promoter_ofs_row") else None


def contains_from(fid: str, printed: str) -> list[str]:
    fam = fid.split("@")[0]
    p = re.sub(r"\s+", " ", printed).strip()
    if fam in TEXT_SPLIT:
        return [x.strip(" .") for x in re.split(r";|,(?![^()]*\))|\band\b", p) if len(x.strip()) > 3]
    if fam.startswith("risk_") or fam == "objects_of_offer":
        return [" ".join(p.split()[:6])]
    return [p]


def number_from(v: dict) -> str | None:
    if v.get("expected") is not None:
        return str(Decimal(str(v["expected"])).normalize()) if "E" not in str(Decimal(str(v["expected"])).normalize()) \
            else format(Decimal(str(v["expected"])), "f")
    d = re.sub(r"[^\d.\-]", "", str(v.get("printed") or ""))
    neg = str(v.get("printed", "")).strip().startswith("(")
    try:
        n = Decimal(d)
    except Exception:  # noqa: BLE001
        return None
    return format(-n if neg else n, "f")


def verify_quote(pages, page: int, quote: str) -> bool:
    n = lambda s: re.sub(r"\s+", " ", normalise(s)).strip().lower()
    return bool(quote) and 1 <= page <= len(pages) and n(quote) in n(pages[page - 1].text)


def promote(deal: str) -> None:
    draft = json.loads((ROOT / "deals" / deal / "gold_draft.json").read_text())
    rv = yaml.safe_load((ROOT / "data" / "gold_review" / f"{deal}.yaml").read_text())
    ov = rv.get("overrides") or {}
    rhp = ROOT / "deals" / deal / "inputs" / "public" / draft["rhp"]
    pages = parse_pdf(rhp, ROOT / "var" / "cache", hashlib.sha256(rhp.read_bytes()).hexdigest(), ocr=True)
    fields, undecided, bad_quotes = [], [], []
    for fid in list(draft["fields"]) + [k for k in ov if k not in draft["fields"]]:
        v = draft["fields"].get(fid, {})
        o = ov.get(fid)
        typ = spec_for(fid).get("type", "text")
        typ = "number" if typ == "number" else "text"
        if o and "drop" in o:
            continue
        if o and "absent" in o:
            fields.append({"field_id": fid, "type": "absent", "note": o["absent"]})
            continue
        if v.get("status") == "absent_expected" and not o:
            fields.append({"field_id": fid, "type": "absent", "note": v.get("note", "not in an RHP")})
            continue
        located = str(v.get("status", "")).startswith(("located_on_page", "derived_from_cover")) and v.get("quote") \
            and "REVIEW" not in str(v.get("status"))
        if not o and not (located and rv.get("accept_located")):
            undecided.append(f"{fid} [{v.get('status')}] {str(v.get('printed'))[:40]}")
            continue
        page = int((o or {}).get("page") or v.get("page"))
        quote = (o or {}).get("quote") or v.get("quote")
        if (o or {}).get("quote_find"):  # reviewer gave a phrase: take the page's own line containing it
            want = normalise(o["quote_find"]).lower()
            quote = next((re.sub(r"\s+", " ", ln).strip() for ln in pages[page - 1].text.splitlines()
                          if want in normalise(ln).lower()), None)
        if not quote or not verify_quote(pages, page, quote):
            bad_quotes.append(f"{fid} p{page}: {str(quote)[:60]}")
            continue
        row = {"field_id": fid, "type": typ, "doc": draft["rhp"], "page": page, "quote": quote}
        if typ == "number":
            row["expected"] = str((o or {}).get("expected") or number_from(v))
            row["unit"] = unit_of(fid)
            if (o or {}).get("printed") or v.get("printed"):
                row["printed"] = str((o or {}).get("printed") or v.get("printed"))
        else:
            row["expected_contains"] = (o or {}).get("expected_contains") or contains_from(fid, str(v.get("printed")))
        if "@" in fid:
            row["period"] = fid.split("@")[1]
        if (o or {}).get("why"):
            row["note"] = o["why"]
        fields.append(row)
    if undecided or bad_quotes:
        print(f"{deal}: NOT promoted. Undecided: {undecided}  Quote not on page: {bad_quotes}")
        return
    gold = {"case": f"{draft['rhp']} ({rv.get('board', 'mainboard')})",
            "labelled_by": rv["labelled_by"], "reviewed_by": rv["reviewed_by"], "labelled_on": rv["reviewed_on"],
            "status": "corpus gold: critical mandatory fields; team-reviewed, not an organiser answer key",
            "split": rv.get("split"), "rhp_sha256": draft["rhp_sha256"],
            "numeric_rule": "exact match after unit/scale normalisation (tolerance 0)",
            "text_rule": "all expected_contains phrases present (case-insensitive)",
            "spot_check": rv.get("spot_check", "pending: random 10% hand check by the team"),
            "fields": fields}
    (ROOT / "deals" / deal / "gold.json").write_text(json.dumps(gold, indent=1, ensure_ascii=False))
    print(f"{deal}: gold.json written, {len(fields)} fields "
          f"({sum(f['type'] == 'absent' for f in fields)} absent), {len(ov)} reviewer overrides")


if __name__ == "__main__":
    for d in sys.argv[1:]:
        promote(d)
