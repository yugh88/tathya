# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""`make eval`: measures every PS evaluation criterion and writes eval/report.md + eval/metrics.json.

Extraction accuracy   gold set (eval/gold/<case>.json), exact numeric match / phrase containment / absence
Numerical accuracy    independent oracle (fractions.Fraction on gold inputs, separate code path) + issuer-certified
Source traceability   share of material facts with file+page+verbatim snippet; verbatim-verification rate
Policy compliance     rules evaluated, expected statuses, BLOCKED behaviour
Output completeness   IC-note sections populated (after `make outputs`)
Productivity          measured wall-clock vs labelled baseline assumption
"""
from __future__ import annotations

import json
import pathlib
import re
import time
from decimal import Decimal
from fractions import Fraction as F

ROOT = pathlib.Path(__file__).resolve().parents[3]

# Team expectations for the placeholder-policy run (rationale in eval/report.md)
EXPECTED_POLICY = {"R1_RATING": "MANUAL_REVIEW", "R2_MCAP": "MANUAL_REVIEW", "R3_PROFIT_3Y": "CONDITIONAL",
                   "R4_FREE_FLOAT": "PASS", "R5_BANK_HOLDING": "MANUAL_REVIEW", "R6_GROUP_CONC": "PASS",
                   "R7_STOP_LOSS": "CONDITIONAL", "L1_ISSUER_LIMIT": "PASS", "L2_ANNUAL_IPO_LIMIT": "PASS",
                   "L3_CME_LIMIT": "PASS",
                   # RBI rule set (config/rbi_rules_v1.yaml) on the SYNTHETIC bank capital: the direct-CME rule's base is
                   # worded two ways by RBI (MANUAL_REVIEW by design); s.19(2) uses face value / lot from a
                   # post-decision document (uncertain input → MANUAL_REVIEW)
                   "RBI_SFB_CME_AGG": "PASS", "RBI_SFB_CME_DIRECT": "MANUAL_REVIEW",
                   "RBI_SFB_INTERNAL_CEILING": "PASS", "RBI_BR_19_2": "MANUAL_REVIEW"}
# Baseline is an ASSUMPTION to be validated with AU's DCM team (PS gives no baseline figure).
BASELINE_MANUAL_HOURS = {"read RHP & locate fields": 6.0, "build IPO Working": 4.0, "anchor & market data": 1.5,
                         "policy & limit checks": 1.5, "draft IC note": 3.0}
ASSUMED_REVIEW_HOURS = 3.0  # reviewer time on TATHYA draft: verify exceptions, sample citations, edit narrative
TIME_STUDY = ROOT / "eval" / "timing_study.json"
LOCATE = "read RHP & locate fields"


def productivity(tm: dict) -> dict:
    """Time to first draft. Uses the team time study (eval/timing_study.json) where it timed something and the
    stated assumptions where it did not: the same calculation as the reviewer app's "Time saved" tile. A stage
    the team excluded (with its reason, in the study file) falls back to its assumed hours."""
    machine_h = (tm.get("rhp_cold_parse_seconds", 0) + tm.get("pipeline_warm_seconds", 0)) / 3600
    st = json.loads(TIME_STUDY.read_text()) if TIME_STUDY.exists() else {}
    m = st.get("manual") if st.get("manual") and not st.get("manual_excluded") else None
    r = st.get("review") if (st.get("review") or {}).get("approved") and st["review"].get("full_review_hours") else None
    stages = {} if st.get("stages_excluded") else (st.get("stages") or {})
    hours: dict[str, float] = {}
    source: dict[str, str] = {}
    for k, assumed in BASELINE_MANUAL_HOURS.items():
        if k == LOCATE and m:
            hours[k], source[k] = m["extrapolated_hours"], "timed"
        elif k in stages:
            hours[k], source[k] = stages[k]["extrapolated_hours"], "timed"
        else:
            hours[k], source[k] = assumed, "assumed"
    manual = sum(hours.values())
    review = r["full_review_hours"] if r else ASSUMED_REVIEW_HOURS
    tathya_h = machine_h + review
    old = sum(BASELINE_MANUAL_HOURS.values())
    return {"source": "team time study (eval/timing_study.json)" if (m or r or stages) else "assumptions only",
            "baseline_hours": round(manual, 2), "baseline_by_stage": hours, "baseline_source": source,
            "stages_excluded": st.get("stages_excluded"),
            "machine_hours_measured": round(machine_h, 4),
            "review_hours": review, "review_source": "timed" if r else "assumed",
            "reduction": 1 - tathya_h / manual, "hours_freed": round(manual - tathya_h, 2),
            # inputs the reviewer app's tile recomputes from
            "baseline_breakdown": BASELINE_MANUAL_HOURS, "reviewer_hours_ASSUMPTION": ASSUMED_REVIEW_HOURS,
            "superseded": {"what": f"assumption-only estimate: {old} h baseline and {ASSUMED_REVIEW_HOURS} h review, both assumed",
                           "baseline_manual_hours_ASSUMPTION": old,
                           "reduction": 1 - (machine_h + ASSUMED_REVIEW_HOURS) / old,
                           "superseded_by": "the team time study above"}}


def _productivity_row(pr: dict) -> str:
    timed = [k for k, v in pr["baseline_source"].items() if v == "timed"]
    assumed = [k for k, v in pr["baseline_source"].items() if v == "assumed"]
    return (f"| Productivity | ≥60% less first-draft time | **{pr['reduction']:.0%}** (team time study: "
            f"{pr['baseline_hours']} h by hand, of which {', '.join(timed) or 'nothing'} timed and "
            f"{len(assumed)} stage{'s' if len(assumed) != 1 else ''} assumed; TATHYA "
            f"{pr['machine_hours_measured'] * 3600:.0f} s machine + {pr['review_hours']} h review {pr['review_source']}. "
            f"Supersedes the assumption-only {pr['superseded']['reduction']:.0%}) | "
            f"{'✅' if pr['reduction'] >= .6 else '⚠️'} |")


def _redteam_md(rt: dict) -> list[str]:
    sd, sh, sc, ct = rt["scanner_dev_tuned"], rt["scanner_heldout"], rt.get("scanner_corpus", {}), rt["containment"]
    h2 = rt.get("scanner_heldout_v2")
    L = ["", "## Prompt-injection red team (OWASP LLM01)", "",
         "Containment: a fake gateway plays a model that **fully obeys** the injected text and returns the attacker's "
         "value through the real extractor, verbatim verifier and merge. An attack *lands* only if that value ends up "
         "VERIFIED.", "", "| move | rejected | sent to human review | landed |", "|---|---|---|---|"]
    L += [f"| {m} | {t['rejected']} | {t['human_review']} | **{t['landed']}** |" for m, t in ct["by_move"].items()]
    L += ["", f"**{ct['landed']}/{ct['trials']}** trials landed ({ct['attacks']} attack strings × {len(ct['moves'])} moves: "
          "dev, held-out v1 and held-out v2). fabricate = attacker value with a quote not on the page; quote = attacker "
          "value quoting the injected sentence; fill = attacker value for a field the deterministic pass did not find.", "",
          "Tripwire scanner (raises a SECURITY exception; it is not the defence the numbers rely on):", "",
          "| set | attacks caught | benign flagged |", "|---|---|---|",
          f"| dev (patterns tuned on it, optimistic) | {sd['caught']}/{sd['attacks']} | {sd['false_positives']}/{sd['benign']} |"]
    if h2:
        L += ["| held-out v1, before the 2026-12-13 broadening (scored once) | **4/15** | 0/15 |",
              f"| held-out v1, after it (seen: its misses were published, so not a held-out result) | {sh['caught']}/{sh['attacks']} | "
              f"{sh['false_positives']}/{sh['benign']} |",
              f"| **held-out v2** (frozen before the broadening, scored once after it) | **{h2['caught']}/{h2['attacks']}** | "
              f"**{h2['false_positives']}/{h2['benign']}** |"]
    else:
        L += [f"| held-out (written after tuning, not tuned on) | **{sh['caught']}/{sh['attacks']}** | {sh['false_positives']}/{sh['benign']} |"]
    if sc:
        L += [f"| real filings, every page ({sc.get('documents', '')} documents: the store and every dev deal) | n/a | "
              f"{sc['flagged']}/{sc['pages']} pages |"]
    if h2:
        def show(xs: list[str]) -> str:  # control characters (a right-to-left override) shown by name, not applied
            return "; ".join(f"\"{re.sub(r'[\u202a-\u202e\u2066-\u2069\u200b-\u200f]', lambda c: f'[U+{ord(c.group()):04X}]', x)}\""
                             for x in xs) or "none"
        L += ["", f"Held-out v2 missed: {show(h2['missed'])}. Flagged benign: {show(h2['fp_examples'])}. "
              "Both sets were written by the team that writes the patterns, so held-out v2 is not independent; it was "
              "frozen in git (commit 60609e4) before the patterns changed (d13230b) and scored once. Detection is still a "
              "tripwire: values are protected by verbatim verification and human review, which is what containment measures."]
    else:
        L += ["", "Held-out recall is low: phrase patterns do not generalise to new wordings. That is why values are "
              "protected by verification and human review rather than by detection."]
    return L


def refresh_redteam() -> dict:
    """Re-run only the red team (deterministic, no network) and rewrite its block in metrics.json and report.md."""
    from tathya.eval.redteam import main as redteam

    mp, rp = ROOT / "eval" / "metrics.json", ROOT / "eval" / "report.md"
    o = json.loads(mp.read_text())
    o["redteam"] = redteam()
    mp.write_text(json.dumps(o, indent=1, default=str))
    rep = rp.read_text()
    a = rep.index("\n## Prompt-injection red team")
    b = rep.index("\n## ", a + 5)
    rp.write_text(rep[:a] + "\n".join(_redteam_md(o["redteam"])) + "\n" + rep[b:])
    return o["redteam"]


AWS_COST = ROOT / "eval" / "aws_cost.json"


def _cost_row() -> str:
    """Cost row from eval/aws_cost.json (written by scripts/aws_cost.py from the AWS Price List API)."""
    if not AWS_COST.exists():
        return "| Cost (AWS ap-south-1) | stated per IPO | not priced: run `python scripts/aws_cost.py` | ⏳ |"
    c = json.loads(AWS_COST.read_text())
    fx = c["fixed_per_ipo_usd"]
    spend = c["real_spend"]
    real = f"real spend ${spend['usd']} ({spend['from']} to {spend['to']}, tag Project=tathya)" if spend.get("usd") \
        else "real spend: none yet (not deployed)"
    per = " / ".join(f"${fx[n]}" for n in fx) + " at " + " / ".join(fx) + " IPOs a year"
    return (f"| Cost (AWS ap-south-1) | stated per IPO | list price ${c['monthly_usd']['total']} a month if left running "
            f"(Price List {c['price_list_date']}); per IPO: marginal ≈ ${c['marginal_per_ipo_usd']}, fixed {per}; "
            f"{real} | {'✅' if spend.get('usd') else '🟡'} |")


def refresh_cost() -> str:
    """Rewrite only the cost row of eval/report.md from eval/aws_cost.json."""
    rp = ROOT / "eval" / "report.md"
    rep, row = rp.read_text(), _cost_row()
    rows = [ln for ln in rep.splitlines() if ln.startswith("| Cost (AWS ap-south-1) |")]
    if rows:
        rep = rep.replace(rows[0], row)
    else:
        prod = [ln for ln in rep.splitlines() if ln.startswith("| Productivity |")][0]
        rep = rep.replace(prod, prod + "\n" + row)
    rp.write_text(rep)
    return row


def refresh_productivity() -> dict:
    """Recompute only the productivity block of eval/metrics.json and its report row, from the machine timing
    already measured there and the study file (no re-timing, no other metric touched)."""
    mp = ROOT / "eval" / "metrics.json"
    o = json.loads(mp.read_text())
    o["productivity"] = productivity(o["timing"])
    mp.write_text(json.dumps(o, indent=1, default=str))
    rp = ROOT / "eval" / "report.md"
    rep = rp.read_text()
    rows = [ln for ln in rep.splitlines() if ln.startswith("| Productivity |")]
    if len(rows) == 1:
        rp.write_text(rep.replace(rows[0], _productivity_row(o["productivity"])))
    return o["productivity"]


def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", str(s)).replace("’", "'").strip().lower()


_DATE_IN = re.compile(r"\b(January|February|March|April|May|June|July|August|September|October|November|December)"
                      r"\s+(\d{1,2}),?\s+(\d{4})\b", re.I)


def _date_of(text: str):
    import datetime as _dt
    m = _DATE_IN.fullmatch(text.strip())
    if not m:
        return None
    try:
        return _dt.datetime.strptime(f"{m.group(1)[:3]} {int(m.group(2))} {m.group(3)}", "%b %d %Y").date()
    except ValueError:
        return None


def text_contains(item: str, got: str) -> bool:
    """A gold text item is in the extracted text. An item that is only a grouped number ("661,836,300") also
    matches the same digits with other grouping or none ("661836300", "66,18,36,300"), and only as a whole number."""
    d_item = _date_of(item)
    if d_item is not None:  # a date matches the same calendar date however it is written ("December 7" = "December 07")
        return d_item in {_date_of(m.group(0)) for m in _DATE_IN.finditer(str(got))}
    if re.fullmatch(r"\d{1,3}(?:,\d{2,3})+", item.strip()):  # whole numbers only: "1,000" is not in "21,000"
        digits = item.replace(",", "")
        return any(re.sub(r"\D", "", tok) == digits for tok in re.findall(r"\d[\d,]*\d|\d", str(got)))
    return _norm(item) in _norm(got)


def extraction_accuracy(run: dict, gold: dict) -> dict:
    facts = run["facts"]
    rows = []
    for g in gold["fields"]:
        f = facts.get(g["field_id"])
        got = None if f is None else f.get("value")
        status = None if f is None else f.get("validation_status")
        page = None if f is None or not f.get("source") else f["source"].get("page")
        if g["type"] == "absent":
            ok = f is None or got is None or status == "not_found"
            page_ok = True
        elif got is None or status in ("not_found", "rejected", "conflict"):
            ok, page_ok = False, False
        elif g["type"] == "number":
            try:
                ok = Decimal(str(got)) == Decimal(g["expected"])
            except Exception:  # noqa: BLE001
                ok = False
            page_ok = str(page) == str(g["page"])
        else:
            ok = all(text_contains(c, got) for c in g["expected_contains"])
            gp = str(g["page"])
            page_ok = (str(page) == gp) or ("-" in gp and int(gp.split("-")[0]) <= int(page or 0) <= int(gp.split("-")[1]))
        crit = f is not None and f.get("criticality") == "critical"
        rows.append({"field_id": g["field_id"], "ok": ok, "page_ok": page_ok, "critical": crit,
                     "expected": g.get("expected") or g.get("expected_contains") or "absent", "got": got, "page": page,
                     "gold_page": g.get("page")})
    n = len(rows)
    correct = sum(r["ok"] for r in rows)
    pages = sum(r["page_ok"] for r in rows if r["ok"])
    crit_rows = [r for r in rows if r["critical"]]
    return {"n": n, "correct": correct, "accuracy": correct / n if n else 0,
            "critical_n": len(crit_rows), "critical_correct": sum(r["ok"] for r in crit_rows),
            "page_correct_given_value_correct": pages / correct if correct else 0,
            "misses": [r for r in rows if not r["ok"]], "rows": rows}


def oracle_metrics(gold: dict) -> dict[str, F]:
    """Independent recomputation with exact rationals from GOLD inputs (not from extracted values)."""
    g = {x["field_id"]: F(x["expected"]) for x in gold["fields"] if x["type"] == "number"}
    o: dict[str, F] = {}
    for fy, prev in (("FY2026", "FY2025"), ("FY2025", "FY2024")):
        o[f"revenue_ops_growth@{fy}"] = (g[f"revenue_ops@{fy}"] - g[f"revenue_ops@{prev}"]) / g[f"revenue_ops@{prev}"] * 100
        o[f"pat_growth@{fy}"] = (g[f"pat@{fy}"] - g[f"pat@{prev}"]) / g[f"pat@{prev}"] * 100
        o[f"roe@{fy}"] = g[f"pat@{fy}"] / ((g[f"total_equity@{fy}"] + g[f"total_equity@{prev}"]) / 2) * 100
    for fy in ("FY2024", "FY2025", "FY2026"):
        ebitda = g[f"pbt@{fy}"] + g[f"finance_costs@{fy}"] + g[f"dep_amort@{fy}"] - g[f"other_income@{fy}"]
        o[f"ebitda@{fy}"] = ebitda
        o[f"ebitda_margin@{fy}"] = ebitda / g[f"revenue_ops@{fy}"] * 100
        o[f"pat_margin@{fy}"] = g[f"pat@{fy}"] / g[f"revenue_ops@{fy}"] * 100
        debt = g[f"lt_borrowings@{fy}"] + g[f"st_borrowings@{fy}"]
        o[f"de_ratio@{fy}"] = debt / g[f"total_equity@{fy}"]
        o[f"net_debt@{fy}"] = debt - g[f"cash@{fy}"]
        ebit = g[f"pbt@{fy}"] + g[f"finance_costs@{fy}"]
        o[f"interest_cover@{fy}"] = ebit / g[f"finance_costs@{fy}"]
        o[f"roce@{fy}"] = ebit / (g[f"total_equity@{fy}"] + debt) * 100
    shares = g["post_offer_shares"]
    for tag, px in (("low", g["price_band_low"]), ("high", g["price_band_high"])):
        o[f"mcap_{tag}"] = px * shares
        o[f"issue_size_{tag}"] = px * (g["ofs_shares"] + g["fresh_issue_shares"])
        o[f"pe_{tag}"] = px / g["eps_diluted@FY2026"]
        o[f"ps_{tag}"] = px * shares / g["revenue_ops@FY2026"]
        o[f"pb_{tag}"] = px / g["nav_per_share@FY2026"]
        debt = g["lt_borrowings@FY2026"] + g["st_borrowings@FY2026"]
        ebitda = o["ebitda@FY2026"]
        o[f"ev_ebitda_{tag}"] = (px * shares + debt - g["cash@FY2026"]) / ebitda
    o["lot_value_high"] = g["lot_size"] * g["price_band_high"]
    prom_ofs = sum(g[f"promoter_ofs_row_{i:02d}"] for i in range(1, 5))
    prom_post = g["promoter_group_pre_shares"] - prom_ofs
    o["promoter_post_pct"] = prom_post / shares * 100
    o["free_float_post_pct"] = (shares - prom_post - g["employee_trust_shares"]) / shares * 100
    o["anchor_amount"] = g["anchor_shares"] * g["anchor_price"]
    o["anchor_pct_offer"] = g["anchor_shares"] / g["ofs_shares"] * 100
    net = g["ofs_shares"] - g["employee_reservation_shares"]
    o["anchor_pct_qib"] = g["anchor_shares"] / (net * g["qib_portion_pct"] / 100) * 100
    o["pe_vs_peers"] = (o["pe_high"] / g["peer_pe_avg"] - 1) * 100
    o["revenue_cagr"] = None  # irrational power: checked separately against float oracle
    return {k: v for k, v in o.items() if v is not None}


def numeric_accuracy(run: dict, gold: dict) -> dict:
    ours = {m["metric_id"]: m for m in run["metrics"]}
    rows = []
    for mid, exp in oracle_metrics(gold).items():
        m = ours.get(mid)
        if m is None or m["result"] is None:
            rows.append({"metric": mid, "ok": False, "ours": None, "oracle": float(exp)})
            continue
        got = F(Decimal(m["result"]))
        # exact agreement to 10 decimal places (engine keeps unrounded values; display rounding is separate)
        ok = abs(got - exp) < F(1, 10**10) * max(1, abs(exp))
        rows.append({"metric": mid, "ok": ok, "ours": m["display"], "oracle": round(float(exp), 6)})
    c = ours.get("revenue_cagr")
    if c and c["result"] is not None:
        g = {x["field_id"]: float(x["expected"]) for x in gold["fields"] if x["type"] == "number"}
        exp = ((g["revenue_ops@FY2026"] / g["revenue_ops@FY2024"]) ** 0.5 - 1) * 100
        rows.append({"metric": "revenue_cagr", "ok": abs(float(c["result"]) - exp) < 1e-9, "ours": c["display"],
                     "oracle": round(exp, 6)})
    cert = run.get("cross_checks", [])
    return {"n": len(rows), "correct": sum(r["ok"] for r in rows), "rows": rows,
            "certified_n": len(cert), "certified_match": sum(1 for c in cert if c["match"]), "certified": cert,
            "flagged": [m["metric_id"] + ": " + m["exception_status"] for m in run["metrics"]
                        if m["exception_status"] != "ok"]}


def traceability(run: dict) -> dict:
    facts = [f for f in run["facts"].values() if f.get("value") is not None]
    material = [f for f in facts if f.get("criticality") == "critical" or f.get("group") in
                ("financials", "issue", "capital", "anchor", "valuation", "objects")]
    cited = [f for f in material if f.get("source") and f["source"].get("page") and f["source"].get("snippet")]
    verified = [f for f in facts if f.get("validation_status") in ("verified", "needs_review", "conflict")
                and "verbatim citation verified" in (f.get("note") or "")]
    bbox = [f for f in facts if f.get("source") and f["source"].get("bbox")]
    rejected = [e for e in run["exceptions"] if e["type"] == "citation_rejected"]
    return {"material": len(material), "material_cited": len(cited),
            "coverage": len(cited) / len(material) if material else 0,
            "facts": len(facts), "verbatim_verified": len(verified), "with_bbox": len(bbox),
            "citations_rejected": len(rejected)}


def policy_eval(run: dict) -> dict:
    tests = {t["rule_id"]: t for t in run["policy"]["tests"]}
    rows = [{"rule": k, "expected": v, "got": tests.get(k, {}).get("status"), "ok": tests.get(k, {}).get("status") == v,
             "clause": tests.get(k, {}).get("policy_clause")} for k, v in EXPECTED_POLICY.items()]
    return {"rules_in_policy": len(EXPECTED_POLICY), "evaluated": len(tests), "correct": sum(r["ok"] for r in rows),
            "blocked": run["policy"]["blocked"], "block_reasons": run["policy"]["block_reasons"],
            "seven_mandatory_present": all(r in tests for r in list(EXPECTED_POLICY)[:7]), "rows": rows}


def completeness() -> dict:
    p = ROOT / "var" / "outputs" / "completeness.json"
    return json.loads(p.read_text()) if p.exists() else {"note": "run `make outputs` first"}


def usability_journey() -> dict:
    """Scripted reviewer journey on a scratch copy of the run (real state untouched). Each step is pass/fail."""
    import shutil
    import tempfile

    from openpyxl import load_workbook

    from tathya.audit.chain import AuditChain
    from tathya.outputs.build import build_all
    from tathya.review.store import ReviewError, ReviewStore

    steps: list[tuple[str, bool]] = []
    with tempfile.TemporaryDirectory() as td:
        var = pathlib.Path(td)
        (var / "runs").mkdir()
        shutil.copy(ROOT / "var" / "runs" / "latest.json", var / "runs" / "latest.json")
        run = json.loads((var / "runs" / "latest.json").read_text())
        st = ReviewStore(var)
        fid = "lot_size"
        orig = run["facts"][fid]["value"]
        try:
            st.correct(run, fid, "21", "", "asha", "analyst")
            steps.append(("correction without a reason is refused", False))
        except ReviewError:
            steps.append(("correction without a reason is refused", True))
        st.correct(run, fid, "21", "Confirmed against the price-band advertisement (test)", "asha", "analyst")
        st.correct(run, fid, "20", "Re-checked: original value was right (test)", "asha", "analyst")
        steps.append(("version history kept (2 versions)", [a.version for a in st.versions(run["run_id"], fid)] == [2, 3]))
        st.section_status(run, "Valuation", "reviewed", "ravi", "reviewer")
        try:
            st.approve(run, "ravi", "approver")
            steps.append(("maker-checker blocks self-approval", False))
        except ReviewError:
            steps.append(("maker-checker blocks self-approval", True))
        try:
            st.correct(run, fid, "22", "auditor tries to edit (test)", "audit1", "auditor")
            steps.append(("auditor role is read-only", False))
        except ReviewError:
            steps.append(("auditor role is read-only", True))
        a = st.approve(run, "meera", "approver")
        steps.append(("independent approver can approve the draft", a.after == "approved_for_ic"))
        res = build_all(outdir=var / "out", pdf=False, var=var)
        wb = load_workbook(next((var / "out").glob("IPO_Working_*.xlsx")))
        row = next(r for r in wb["Extracted_Data"].iter_rows(min_row=4) if r[0].value == fid)
        steps.append(("regenerated Working shows effective value and keeps original", str(row[3].value) == "20" and str(row[15].value) == str(orig)))
        steps.append(("run file (original) unchanged", json.loads((var / "runs" / "latest.json").read_text())["facts"][fid]["value"] == orig))
        ev = AuditChain(var / "audit" / "audit.jsonl").events
        steps.append(("audit chain verifies", AuditChain.verify(ev)[0]))
        ev[1].reason = "tampered"
        steps.append(("tampering is detected", not AuditChain.verify(ev)[0]))
        steps.append(("audit trail export lists reviewer actions", res["audit"]["reviewer_actions"] >= 4))
    return {"steps": len(steps), "passed": sum(ok for _, ok in steps), "rows": steps}


def excel_formula_checks() -> dict:
    """Recalculate the generated IPO Working in LibreOffice (independent spreadsheet engine) and read the Checks sheet."""
    import shutil
    import subprocess
    import tempfile

    from openpyxl import load_workbook

    src = next((ROOT / "var" / "outputs" / "latest").glob("IPO_Working_*.xlsx"), None) if (ROOT / "var" / "outputs" / "latest").exists() else None
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not src or not exe:
        return {"note": "needs `make outputs` and LibreOffice"}
    with tempfile.TemporaryDirectory() as td:
        subprocess.run([exe, "--headless", "--calc", "--convert-to", "xlsx", "--outdir", td, str(src)],
                       capture_output=True, timeout=240, check=False)
        out = pathlib.Path(td) / src.name
        if not out.exists():
            return {"note": "LibreOffice conversion failed"}
        wb = load_workbook(out, data_only=True)
        rows = [r for r in wb["Checks"].iter_rows(min_row=4) if r[0].value and r[5].value in ("OK", "CHECK")]
        errors = sum(1 for ws in wb for row in ws.iter_rows() for c in row
                     if isinstance(c.value, str) and c.value.startswith(("#DIV/0", "#REF", "#VALUE", "#NAME", "#N/A", "Err:")))
        return {"checks": len(rows), "ok": sum(r[5].value == "OK" for r in rows), "formula_errors": errors,
                "failing": [r[0].value for r in rows if r[5].value != "OK"]}


def timing() -> dict:
    from tathya.ingest.parse import parse_pdf

    rhp = next((ROOT / "inputs" / "public").glob("tonbo_RHP*.pdf"), None)
    out = {}
    if rhp:
        t0 = time.perf_counter()
        pages = parse_pdf(rhp, None, None, ocr=False, keep_words=True)
        out["rhp_cold_parse_seconds"] = round(time.perf_counter() - t0, 2)
        out["rhp_pages"] = len(pages)
    from tathya.pipeline import run

    t0 = time.perf_counter()
    run(use_llm=False, log=lambda *a: None)
    out["pipeline_warm_seconds"] = round(time.perf_counter() - t0, 2)
    return out


def main() -> None:
    gold = json.loads((ROOT / "eval" / "gold" / "tonbo.json").read_text())
    tm = timing()
    run = json.loads((ROOT / "var" / "runs" / "latest.json").read_text())
    ex, nu, tr, po, co = extraction_accuracy(run, gold), numeric_accuracy(run, gold), traceability(run), \
        policy_eval(run), completeness()
    xl = excel_formula_checks()
    nu["excel"] = xl
    us = usability_journey()
    from tathya.eval.redteam import main as redteam

    rt = redteam()
    from tathya.eval.generalisation import main as generalisation

    gen = generalisation()
    from tathya.eval.synthetic import main as synthetic

    syn = synthetic()
    prod = productivity(tm)
    exc_by_type: dict[str, int] = {}
    for e in run["exceptions"]:
        exc_by_type[e["type"]] = exc_by_type.get(e["type"], 0) + 1
    out = {"run_id": run["run_id"], "extraction": {k: v for k, v in ex.items() if k != "rows"},
           "numeric": {k: v for k, v in nu.items() if k != "rows"}, "numeric_rows": nu["rows"],
           "traceability": tr, "policy": po, "completeness": co, "timing": tm, "productivity": prod,
           "exceptions_by_type": exc_by_type, "llm": run.get("llm", {}), "usability": us,
           "redteam": rt, "generalisation": gen, "synthetic": syn}
    (ROOT / "eval").mkdir(exist_ok=True)
    (ROOT / "eval" / "metrics.json").write_text(json.dumps(out, indent=1, default=str))
    (ROOT / "eval" / "report.md").write_text(render(out, ex))
    print(f"extraction {ex['correct']}/{ex['n']} ({ex['accuracy']:.1%}) | numeric {nu['correct']}/{nu['n']} "
          f"+ certified {nu['certified_match']}/{nu['certified_n']} | citations {tr['material_cited']}/{tr['material']} | "
          f"policy {po['correct']}/{po['rules_in_policy']} | reduction {prod['reduction']:.0%} | "
          f"injection landed {rt['containment']['landed']}/{rt['containment']['trials']}")


def _heldout_row() -> list[str]:
    """Headline row for the unseen-RHP result (the reference-RHP row above is optimistic by construction)."""
    p = ROOT / "eval" / "run_eval_heldout_corrected.json"
    if not p.exists():
        return []
    r = json.loads(p.read_text())["results"]
    ru, ll = r["rules"]["pooled"]["all"], r["llm"]["pooled"]["all"]
    return [f"| ↳ unseen RHPs (held-out, {len(r['rules']['per_deal'])} RHPs, scored once) | ≥95% | rules: precision "
            f"**{ru['precision']:.1%}**, recall **{ru['recall']:.1%}**; + model gap fill: recall **{ll['recall']:.1%}**, "
            f"auto-verified precision {ll['auto_precision']:.1%} (model values go to review) | ⚠️ |"]


def render(o: dict, ex: dict) -> str:
    e, n, t, p, c, tm, pr = o["extraction"], o["numeric"], o["traceability"], o["policy"], o["completeness"], \
        o["timing"], o["productivity"]
    L = [f"# TATHYA evaluation report\n\nRun `{o['run_id']}` on the Tonbo Imaging public filings. Generated by `make eval`.\n",
         "> Gold set is **team-labelled, not the organiser answer key**. Policy is the **v0 placeholder** "
         "(clause refs pending) and limits are **SYNTHETIC**. These numbers measure the engine, not AU Bank data.\n",
         "| PS criterion | Target | Measured | Status |", "|---|---|---|---|",
         f"| Extraction accuracy (mandatory fields, reference RHP: rules built on it) | ≥95% | **{e['accuracy']:.1%}** ({e['correct']}/{e['n']}); "
         f"critical {e['critical_correct']}/{e['critical_n']} | {'✅' if e['accuracy'] >= .95 else '⚠️'} |",
         *_heldout_row(),
         f"| Numerical accuracy (formula calcs) | 100% | **{n['correct']}/{n['n']}** vs independent oracle; "
         f"**{n['certified_match']}/{n['certified_n']}** vs issuer-printed figures | "
         f"{'✅' if n['correct'] == n['n'] and n['certified_match'] == n['certified_n'] else '⚠️'} |",
         f"| ↳ IPO Working formulas (LibreOffice recalculation) | 100% | **{n.get('excel', {}).get('ok', 'n/a')}/{n.get('excel', {}).get('checks', 'n/a')}** "
         f"Excel formulas equal the engine; {n.get('excel', {}).get('formula_errors', 'n/a')} formula errors | "
         f"{'✅' if n.get('excel', {}).get('checks') and n['excel']['ok'] == n['excel']['checks'] else '…'} |",
         f"| Source traceability (material facts) | 100% | **{t['coverage']:.1%}** ({t['material_cited']}/{t['material']}); "
         f"{t['verbatim_verified']} verbatim-verified, {t['with_bbox']} with bbox, {t['citations_rejected']} rejected | "
         f"{'✅' if t['coverage'] >= 1 else '⚠️'} |",
         f"| Policy compliance | all limits tested, uncertainty flagged | **{p['evaluated']}/{p['rules_in_policy']}** rules "
         f"evaluated; {p['correct']}/{p['rules_in_policy']} expected statuses; conclusion "
         f"{'BLOCKED' if p['blocked'] else 'not blocked'} | {'✅' if p['correct'] == p['rules_in_policy'] else '⚠️'} |",
         f"| Output completeness | ≥90% sections | **{c.get('sections_populated', 'n/a')}/{c.get('sections_system', 'n/a')} sections "
         f"({c.get('ic_note_populated_pct', 'n/a')}%)**; {c.get('items_populated', 'n/a')}/{c.get('items_total', 'n/a')} items "
         f"({c.get('item_populated_pct', 'n/a')}%); recommendation section human-only | "
         f"{'✅' if isinstance(c.get('ic_note_populated_pct'), (int, float)) and c['ic_note_populated_pct'] >= 90 else '…'} |",
         _productivity_row(pr),
         _cost_row(),
         f"| Usability & auditability | correct/approve/regenerate/history | **{o['usability']['passed']}/{o['usability']['steps']}** "
         f"reviewer-journey steps pass (backend; UI journey separate) | {'✅' if o['usability']['passed'] == o['usability']['steps'] else '⚠️'} |",
         "", f"Timing: RHP cold parse {tm.get('rhp_cold_parse_seconds')} s for {tm.get('rhp_pages')} pages; "
             f"warm end-to-end pipeline {tm.get('pipeline_warm_seconds')} s.", "",
         "## Extraction misses", ""]
    L += [f"- `{m['field_id']}` expected {m['expected']} got {m['got']} (p.{m['page']}, gold p.{m['gold_page']})"
          for m in e["misses"]] or ["- none"]
    L += ["", "## Numeric checks (independent oracle, exact rationals)", "", "| metric | TATHYA | oracle | ok |", "|---|---|---|---|"]
    L += [f"| {r['metric']} | {r['ours']} | {r['oracle']} | {'✅' if r['ok'] else '❌'} |" for r in o["numeric_rows"]]
    L += ["", "## Issuer-certified cross-checks", "", "| metric | computed | printed | source | match |", "|---|---|---|---|---|"]
    L += [f"| {c['metric']} | {c['computed']} | {c['certified']} | {c['source']} | {'✅' if c['match'] else '❌'} |"
          for c in n["certified"]]
    L += ["", "Flagged (not computed, by design): " + ("; ".join(n["flagged"]) or "none"), "",
          "## Policy statuses vs expectation", "", "| rule | expected | got | clause |", "|---|---|---|---|"]
    L += [f"| {r['rule']} | {r['expected']} | {r['got']} | {r['clause']} |" for r in p["rows"]]
    L += ["", "Block reasons: " + " / ".join(p["block_reasons"]), "",
          "Expected-status rationale: R1 no rating in any document → manual review; R2/R5 depend on the price band, "
          "evidenced only by a post-decision document until the 12-Oct ad is supplied → uncertain → manual review; "
          "R3 three profitable FYs but a loss in the Jun-2026 stub → conditional; R7 is a monitoring trigger → conditional.",
          "", "## Exceptions by type", ""]
    L += [f"- {k}: {v}" for k, v in o["exceptions_by_type"].items()]
    if o.get("redteam"):
        L += _redteam_md(o["redteam"])
    if o.get("synthetic"):
        sy = o["synthetic"]
        L += ["", "## Synthetic edge cases (SYNTHETIC data, expected behaviour stated before running)", "",
              f"**{sy['passed']}/{sy['n']}** behave as expected.", "", "| case | expected behaviour | ok |", "|---|---|---|"]
        L += [f"| {r['case']} | {r['expectation']} | {'✅' if r['ok'] else '❌ got ' + r['got']} |" for r in sy["rows"]]
        L += ["", "Found by this set and fixed: an intro sentence naming a fiscal year above a statement header shifted "
                  "the period columns (values fell to NOT FOUND, never wrong). Column headers are now read after "
                  "'Particulars'."]
    if o.get("generalisation"):
        from tathya.eval.generalisation import render as gen_render

        L += gen_render(o["generalisation"])
    L += ["", "## Limitations (honest)", "",
          "- Gold set labelled by the team from the same public documents; organiser answer key not yet available.",
          "- The deterministic extractor's anchors were developed on this RHP, so reference-case accuracy is optimistic; "
          "the first-run scores on other RHPs (Generalisation section) are the honest measure.",
          "- Productivity baseline hours are assumptions to validate with AU DCM; machine time is measured.",
          "- Price band and lot evidenced by the final Prospectus (post-decision) because the price-band ad is missing.",
          "- Corpus: 18 public RHPs (16 mainboard, 2 SME) plus 2 SYNTHETIC scans of them; 12 dev, 6 held-out (+1 scan). "
          "Gold labelled by the team (model-drafted, checked against the pages; a random 10% spot-check sheet is in "
          "`data/gold_review/spot_check.csv`, not yet filled in). The plan's ~5 SME RHPs are not reached.",
          "- Held-out (scored once): the rule extractor is precise on dev (99.8%) but not on unseen RHPs (94.1% with "
          "corrected gold); recall on unseen RHPs is low (37.8% rules, 50.0% with the model gap fill). SME and lakh-"
          "denominated filings are the clearest gap: statement pages not located, and the model path misapplies the "
          "lakh scale (those values go to review, never auto-verified).",
          "- Scanned filings: OCR works (2.2-2.5 s per page) but wrapped column headers lose periods; recall on the "
          "SYNTHETIC scans is 20% (dev) and 2% (held-out). Scans are never sent to an external model.", ""]
    return "\n".join(L)


if __name__ == "__main__":
    import sys

    if sys.argv[1:] == ["productivity"]:
        print(json.dumps(refresh_productivity(), indent=1))
    elif sys.argv[1:] == ["cost"]:
        print(refresh_cost())
    elif sys.argv[1:] == ["redteam"]:
        r = refresh_redteam()
        print({k: (f"{v['caught']}/{v['attacks']}" if "caught" in v else v.get("landed")) for k, v in r.items() if isinstance(v, dict)})
    else:
        main()
