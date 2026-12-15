# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Anchor quality (AU session: "who are the anchors … quality of the anchor book", lock-in overhang).

- category mix (MF / insurer / pension / FPI-other) from the anchor allocation table;
- participation of the top-15 domestic AMCs by average AUM (AMFI, config/reference/amc_aaum_*.yaml);
- participation of large global allocators (largest asset managers and sovereign wealth funds,
  config/reference/global_allocators_*.yaml) by brand match, which the reviewer confirms;
- lock-in expiry: the RHP's lock-in tranches (e.g. 50% at 30 days, 50% at 90 days from allotment) applied to the
  allotment date (the actual one when a post-issue document gives it, else the RHP's indicative timetable), with
  the shares released as a % of post-issue shares;
- two or three summary lines, each carrying the fact ids, pages and reference lists it rests on."""
from __future__ import annotations

import datetime as dt
import pathlib
import re
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import yaml

from tathya.calc.metrics import anchor_category
from tathya.numbers import fmt_indian

REF = pathlib.Path(__file__).resolve().parents[3] / "config" / "reference"
CAT_LABEL = {"mutual_fund": "Domestic mutual funds", "insurer": "Insurers", "pension": "Pension funds",
             "fpi_other": "FPIs / others"}


def _ref(prefix: str) -> dict[str, Any]:
    files = sorted(REF.glob(f"{prefix}*.yaml"))
    return yaml.safe_load(files[-1].read_text()) if files else {}


def _date(v: Any) -> dt.date | None:
    if not v:
        return None
    s = re.sub(r"^\w+day,?\s*", "", str(v).strip())
    for f in ("%B %d, %Y", "%B %d %Y", "%d %B %Y", "%Y-%m-%d"):
        try:
            return dt.datetime.strptime(s, f).date()
        except ValueError:
            pass
    return None


def _cite(f: dict[str, Any]) -> dict[str, Any]:
    s = f.get("source") or {}
    return {"fact": f["field_id"], "file": s.get("file"), "page": s.get("page"), "quote": (s.get("snippet") or "")[:240]}


def _pct(a: Decimal, b: Decimal) -> Decimal:
    return (a / b * 100).quantize(Decimal("0.01")) if b else Decimal(0)


def anchor_quality(run: dict[str, Any]) -> dict[str, Any] | None:
    facts = run.get("facts") or {}
    rows = [(k, f) for k, f in sorted(facts.items()) if k.startswith("anchor_row_") and f.get("value") is not None]
    if not rows:
        return None
    mf_names = {f["field_name"].split(": ", 1)[-1] for k, f in facts.items() if k.startswith("anchor_mf_row_")}
    total_f = facts.get("anchor_shares")
    total = Decimal(str(total_f["value"])) if total_f and total_f.get("value") is not None else \
        sum(Decimal(str(f["value"])) for _, f in rows)
    amc_ref, glob_ref = _ref("amc_aaum_"), _ref("global_allocators_")
    investors, cats, amcs, glob = [], {}, {}, {}
    for k, f in rows:
        name = f["field_name"].split(": ", 1)[-1]
        sh = Decimal(str(f["value"]))
        cat = anchor_category(name, mf_names)
        n = name.upper()
        amc = next((a for a in amc_ref.get("amcs", []) if cat == "mutual_fund"
                    and any(re.search(x, n) for x in a["aliases"])), None)
        g = None
        for lst_id, lst in (glob_ref.get("lists") or {}).items():
            g = next(({"list": lst_id, **e} for e in lst["entries"] if any(re.search(x, n) for x in e["aliases"])), None)
            if g:
                break
        investors.append({"fact": k, "name": name, "shares": str(sh), "pct": str(_pct(sh, total)), "category": cat,
                          "top_amc": amc and {"name": amc["name"], "rank": amc["rank"]},
                          "global_allocator": g and {"name": g["name"], "rank": g["rank"], "list": g["list"]},
                          "page": (f.get("source") or {}).get("page")})
        c = cats.setdefault(cat, {"category": cat, "label": CAT_LABEL.get(cat, cat), "shares": Decimal(0), "rows": 0})
        c["shares"] += sh
        c["rows"] += 1
        if amc:
            a = amcs.setdefault(amc["name"], {"name": amc["name"], "rank": amc["rank"], "shares": Decimal(0), "schemes": 0})
            a["shares"] += sh
            a["schemes"] += 1
        if g:
            x = glob.setdefault(g["name"], {"name": g["name"], "rank": g["rank"], "list": g["list"], "shares": Decimal(0),
                                            "accounts": 0})
            x["shares"] += sh
            x["accounts"] += 1
    for c in cats.values():
        c["pct"] = str(_pct(c["shares"], total))
        c["shares"] = str(c["shares"])
    amc_sh = sum((a["shares"] for a in amcs.values()), Decimal(0))
    glob_sh = sum((x["shares"] for x in glob.values()), Decimal(0))
    for d in (*amcs.values(), *glob.values()):
        d["pct"] = str(_pct(d["shares"], total))
        d["shares"] = str(d["shares"])
    lockin = _lockin(facts, total)
    rows_cite = [_cite(f) for _, f in rows[:1]] + ([_cite(total_f)] if total_f else [])
    lines = []
    if amcs:
        top = sorted(amcs.values(), key=lambda a: a["rank"])
        lines.append({"text": f"{len(amcs)} of the top-15 domestic AMCs by average AUM ({amc_ref.get('period')}) anchored "
                              f"the issue through {sum(a['schemes'] for a in amcs.values())} schemes: "
                              f"{_pct(amc_sh, total)}% of the anchor book ({', '.join(a['name'] for a in top[:5])}"
                              f"{' and others' if len(top) > 5 else ''}).",
                      "citations": rows_cite, "reference": [s["url"] for s in amc_ref.get("sources", [])]})
    if glob:
        lines.append({"text": f"Large global allocators by brand match: {', '.join(sorted(glob))}, "
                              f"{_pct(glob_sh, total)}% of the anchor book (reviewer confirms each entity).",
                      "citations": rows_cite,
                      "reference": [lst["url"] for lst in (glob_ref.get("lists") or {}).values()]})
    if lockin and lockin.get("tranches"):
        t = lockin["tranches"]
        parts = [f"{x['pct_of_anchor']}% (≈{fmt_indian(Decimal(x['shares']), 0)} shares, {x['pct_post_issue']}% of post-issue "
                 f"shares) free from {x['release_date'] or 'n/a'}" for x in t]
        lines.append({"text": "Anchor lock-in expiry: " + "; ".join(parts) +
                              f" (allotment {lockin['allotment_date'] or 'date not found'}, {lockin['allotment_basis']}).",
                      "citations": lockin["citations"], "reference": []})
    return {"total_anchor_shares": str(total), "investors": investors,
            "categories": sorted(cats.values(), key=lambda c: -Decimal(c["shares"])),
            "top_amc": {"shares": str(amc_sh), "pct": str(_pct(amc_sh, total)),
                        "amcs": sorted(amcs.values(), key=lambda a: a["rank"]),
                        "reference": {"id": amc_ref.get("id"), "period": amc_ref.get("period"),
                                      "sources": amc_ref.get("sources", [])}},
            "global_allocators": {"shares": str(glob_sh), "pct": str(_pct(glob_sh, total)),
                                  "matches": sorted(glob.values(), key=lambda x: x["rank"]),
                                  "reference": {k: {"title": v["title"], "url": v["url"], "publisher": v["publisher"]}
                                                for k, v in (glob_ref.get("lists") or {}).items()},
                                  "note": "brand match on the allottee name; the reviewer confirms the entity"},
            "lockin": lockin, "lines": lines[:3]}


def _lockin(facts: dict[str, Any], total: Decimal) -> dict[str, Any] | None:
    tr = [(facts.get(f"anchor_lockin_{x}_pct"), facts.get(f"anchor_lockin_{x}_days")) for x in ("a", "b")]
    tr = [(p, d) for p, d in tr if p and d and p.get("value") is not None and d.get("value") is not None]
    if not tr:
        return None
    act, ind = facts.get("allotment_date"), facts.get("allotment_date_indicative")
    af = act if act and _date(act.get("value")) else ind if ind and _date(ind.get("value")) else None
    allot = _date(af["value"]) if af else None
    basis = ("actual allotment date" if af is act else "indicative date from the RHP timetable: replace with the actual "
             "allotment date from the Basis of Allotment advertisement") if af else "allotment date not found"
    post = facts.get("post_offer_shares")
    post_sh = Decimal(str(post["value"])) if post and post.get("value") is not None else None
    out = []
    for p, d in sorted(tr, key=lambda x: Decimal(str(x[1]["value"]))):
        pct, days = Decimal(str(p["value"])), int(Decimal(str(d["value"])))
        sh = total * pct / 100
        out.append({"pct_of_anchor": str(pct), "days": days, "shares": str(sh.quantize(Decimal(1), rounding=ROUND_HALF_UP)),
                    "pct_post_issue": str(_pct(sh, post_sh)) if post_sh else None,
                    "release_date": (allot + dt.timedelta(days=days)).isoformat() if allot else None})
    cites = [_cite(tr[0][0])] + ([_cite(af)] if af else []) + ([_cite(post)] if post else [])
    return {"allotment_date": allot.isoformat() if allot else None, "allotment_basis": basis, "tranches": out,
            "citations": cites,
            "convention": "release date = allotment date + N calendar days (RHP: 'N days from the date of Allotment'); "
                          "shares = tranche % × anchor shares, rounded (per-allottee rounding not disclosed)"}
