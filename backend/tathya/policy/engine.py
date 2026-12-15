# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Clause-referenced, configurable policy engine. Pure Python, no LLM.

Statuses per rule: PASS / FAIL / CONDITIONAL / MANUAL_REVIEW.
Overall conclusion: BLOCKED whenever the policy version is not approved, a clause's OCR confidence
is below threshold, or any critical input is uncertain. Recommendation remains human-only.
"""
from __future__ import annotations

import pathlib
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

import yaml

from tathya.models import ComplianceStatus, ComplianceTestRecord
from tathya.numbers import fmt_crore

RATING_SCALE = ["AAA", "AA+", "AA", "AA-", "A+", "A", "A-", "BBB+", "BBB", "BBB-",
                "BB+", "BB", "BB-", "B+", "B", "B-", "C", "D"]


def _norm_rating(r: str) -> str | None:
    """'CRISIL BBB−/Stable' -> 'BBB-'. Returns None if unrecognised."""
    s = r.upper().replace("−", "-").replace("–", "-")
    for agency in ("CRISIL", "ICRA", "CARE", "IND", "BWR", "ACUITE", "INFOMERICS", "[", "]", "(", ")"):
        s = s.replace(agency, " ")
    tokens = s.replace("/", " ").split()
    for t in tokens:
        if t in RATING_SCALE:
            return t
    return None


@dataclass
class PolicyInput:
    value: Any
    display: str | None = None
    uncertain: bool = False  # e.g. low-confidence extraction or unresolved conflict
    synthetic: bool = False
    source: str | None = None


@dataclass
class PolicyResult:
    policy_version: str
    policy_status: str
    tests: list[ComplianceTestRecord]
    blocked: bool
    block_reasons: list[str] = field(default_factory=list)

    @property
    def conclusion(self) -> str:
        if self.blocked:
            return "BLOCKED"
        statuses = {t.status for t in self.tests}
        if ComplianceStatus.FAIL in statuses:
            return "BREACH_FLAGGED"
        if statuses & {ComplianceStatus.MANUAL_REVIEW, ComplianceStatus.CONDITIONAL}:
            return "REVIEW_REQUIRED"
        return "ALL_CHECKS_PASSED"  # still an input for the IC, never a recommendation


class PolicyEngine:
    def __init__(self, path: str | pathlib.Path, clause_confidence: dict[str, float] | None = None,
                 limits: dict[str, dict[str, Any]] | None = None):
        """`limits`: rule_id → {threshold, clause_ref, source} from the internal data workbook. A limit given there
        replaces the YAML threshold, and the clause reference names the workbook version it came from."""
        self.path = pathlib.Path(path)
        doc = yaml.safe_load(self.path.read_text())
        self.meta: dict[str, Any] = doc["meta"]
        self.rules: list[dict[str, Any]] = doc["rules"]
        self.limits = limits or {}
        for r in self.rules:
            o = self.limits.get(r["id"])
            if o is None or r["operator"] in ("within_limit", "all_positive"):
                continue
            r["threshold_yaml"] = r.get("threshold")
            r["threshold"] = o["threshold"] if r["operator"] == "rating_at_least" else Decimal(str(o["threshold"]))
            r["clause_ref"] = f"{o.get('clause_ref') or 'clause not given'} [{o.get('source', 'internal data')}]"
        self.clause_confidence = clause_confidence or {}
        ids = [r["id"] for r in self.rules]
        if len(ids) != len(set(ids)):
            raise ValueError("duplicate rule ids in policy")

    @property
    def version(self) -> str:
        return str(self.meta["version"])

    def evaluate(self, inputs: dict[str, PolicyInput], board: str = "mainboard", category: str | None = None,
                 as_of: str | None = None) -> PolicyResult:
        """`category` (sfb | commercial) selects RBI rules by `applies_to_category`; `as_of` (YYYY-MM-DD) is checked
        against a rule's `effective_from`. A rule whose text is not fully verified can never PASS."""
        def applies(r: dict[str, Any]) -> bool:
            cats = r.get("applies_to_category")
            if cats is not None and category is not None and category not in ([cats] if isinstance(cats, str) else cats):
                return False
            return board in r.get("applies_to", [board])
        tests = [self._gate(r, self._eval_rule(r, inputs), as_of) for r in self.rules if applies(r)]
        reasons: list[str] = []
        if self.meta.get("status") != "approved":
            reasons.append(
                f"Policy version '{self.version}' is {self.meta.get('status')} "
                f"(source: {self.meta.get('source_document')}). Automated conclusion blocked."
            )
        thr = float(self.meta.get("min_clause_ocr_confidence", 0.9))
        for r in self.rules:
            c = self.clause_confidence.get(r["id"])
            if c is not None and c < thr:
                reasons.append(f"Clause for {r['id']} OCR confidence {c:.2f} < {thr:.2f}")
        for t in tests:
            if t.inputs.get("_uncertain") and self._rule(t.rule_id).get("severity") == "critical":
                reasons.append(f"Critical input for {t.rule_id} is uncertain")
            elif t.regime == "rbi" and t.status in (ComplianceStatus.MANUAL_REVIEW, ComplianceStatus.CONDITIONAL):
                reasons.append(f"RBI check {t.rule_id} is {t.status.value}: {t.reason}")
        return PolicyResult(self.version, str(self.meta.get("status")), tests, bool(reasons), reasons)

    def _gate(self, r: dict[str, Any], t: ComplianceTestRecord, as_of: str | None) -> ComplianceTestRecord:
        regime = self.meta.get("regime") or ("rbi" if str(self.meta.get("policy_id", "")).startswith("rbi") else
                                             "board_policy")
        upd: dict[str, Any] = {"regime": regime, "source_url": r.get("source_url"), "verification": r.get("verification")}
        ver = r.get("verification")
        if ver in ("discrepancy", "unverified") and t.status == ComplianceStatus.PASS:
            note = r.get("discrepancy_note") or "rule text not read in a final RBI direction"
            upd.update(status=ComplianceStatus.MANUAL_REVIEW,
                       reason=f"{t.reason} | rule {ver.upper()}: {note} → manual review, never PASS")
        eff = r.get("effective_from")
        if eff and as_of and str(as_of) < str(eff):
            upd.update(status=ComplianceStatus.MANUAL_REVIEW,
                       reason=f"{upd.get('reason', t.reason)} | appraisal date {as_of} is before this rule's effective "
                              f"date {eff}: the rule then in force must be confirmed")
        if r.get("note"):
            upd["reviewer_note"] = r["note"]
        return t.model_copy(update=upd)

    def _rule(self, rid: str) -> dict[str, Any]:
        return next(r for r in self.rules if r["id"] == rid)

    # ------------------------------------------------------------------ rules
    def _eval_rule(self, r: dict[str, Any], inputs: dict[str, PolicyInput]) -> ComplianceTestRecord:
        names: list[str] = r.get("inputs", [])
        got = {n: inputs.get(n) for n in names}
        synthetic = any(v is not None and v.synthetic for v in got.values())
        uncertain = any(v is not None and v.uncertain for v in got.values())
        rec_inputs: dict[str, Any] = {n: (None if v is None else (v.display or str(v.value))) for n, v in got.items()}
        rec_inputs["_uncertain"] = uncertain

        def out(status: ComplianceStatus, actual: str, reason: str, threshold: str | None = None,
                utilisation: Decimal | None = None, headroom: Decimal | None = None) -> ComplianceTestRecord:
            if uncertain and status == ComplianceStatus.PASS:
                status, reason = ComplianceStatus.MANUAL_REVIEW, reason + " | input uncertain → manual review"
            return ComplianceTestRecord(
                rule_id=r["id"], rule=r["title"], policy_clause=r["clause_ref"], policy_version=self.version,
                threshold=threshold if threshold is not None else self._thr_text(r), actual=actual,
                status=status, reason=reason, inputs=rec_inputs, utilisation=utilisation, headroom=headroom,
                synthetic_inputs=synthetic,
            )

        op = r["operator"]
        required = names if op not in ("all_positive",) else names
        missing = [n for n in required if got.get(n) is None or got[n].value is None]
        if op == "rating_at_least" and got.get("issuer_rating") is None:
            return out(ComplianceStatus(r.get("on_missing", "MANUAL_REVIEW")), "not available",
                       r.get("missing_note", "rating not available"))
        if missing and op != "rating_at_least":
            return out(ComplianceStatus(r.get("on_missing", "MANUAL_REVIEW")), "not available",
                       "missing input(s): " + ", ".join(missing))

        if op in ("gte", "gt", "lte", "lt"):
            v = Decimal(str(got[names[0]].value))
            t = Decimal(str(r["threshold"]))
            test = lambda x: {"gte": x >= t, "gt": x > t, "lte": x <= t, "lt": x < t}[op]  # noqa: E731
            ok = test(v)
            actual = got[names[0]].display or self._fmt(v, r.get("unit"))
            util = head = None
            if op in ("lte", "lt") and t != 0:
                util, head = v / t, t - v
            status = ComplianceStatus.PASS if ok else ComplianceStatus.FAIL
            reason = f"{actual} {'meets' if ok else 'does not meet'} {self._thr_text(r)}"
            lb = inputs.get(r.get("lower_band_input") or "")
            if r.get("lower_band_input"):  # evaluated at the upper band; the lower band is shown alongside
                actual += " @ upper band"
                if lb is not None and lb.value is not None:
                    lv = Decimal(str(lb.value))
                    actual += f" ({lb.display or self._fmt(lv, r.get('unit'))} @ lower band)"
                    rec_inputs[r["lower_band_input"]] = lb.display or str(lv)
                    if test(lv) != ok:
                        status = ComplianceStatus.CONDITIONAL
                        reason += (f" at the upper band, but {'not ' if ok else ''}at the lower band: band-sensitive, "
                                   "the reviewer confirms at the final price")
            return out(status, actual, reason, utilisation=util, headroom=head)

        if op == "all_positive":
            vals = [(n, Decimal(str(got[n].value))) for n in names]
            bad = [n for n, v in vals if v <= 0]
            actual = ", ".join(got[n].display or str(v) for n, v in vals)
            if bad:
                return out(ComplianceStatus.FAIL, actual, "loss/zero profit in: " + ", ".join(bad))
            stub_name = r.get("conditional_if_stub_loss")
            stub = inputs.get(stub_name) if stub_name else None
            if stub is not None and stub.value is not None and Decimal(str(stub.value)) < 0:
                return out(ComplianceStatus.CONDITIONAL, actual + f"; latest stub: {stub.display or stub.value}",
                           "Profitable in each of the 3 preceding FYs, but the latest stub period shows a loss "
                           "(not annualised). Reviewer to assess seasonality.")
            return out(ComplianceStatus.PASS, actual, "profit in each of the preceding three financial years")

        if op == "rating_at_least":
            raw = str(got["issuer_rating"].value)
            norm = _norm_rating(raw)
            outlook = got.get("issuer_rating_outlook")
            if norm is None:
                return out(ComplianceStatus.MANUAL_REVIEW, raw, "rating string not recognised")
            ok = RATING_SCALE.index(norm) <= RATING_SCALE.index(r["threshold"])
            if not ok:
                return out(ComplianceStatus.FAIL, raw, f"{norm} below {r['threshold']}")
            ol = str(outlook.value) if outlook else None
            if not ol:
                return out(ComplianceStatus.MANUAL_REVIEW, raw, "outlook not available")
            if ol.capitalize() not in r.get("require_outlook", ["Stable"]):
                return out(ComplianceStatus.CONDITIONAL, f"{raw} / {ol}", f"rating meets grade but outlook is {ol}")
            return out(ComplianceStatus.PASS, f"{raw} / {ol}", f"{norm}/{ol} meets {r['threshold']} Stable")

        if op == "ratio_lte":  # value as a % of a base (e.g. CME / Tier 1 capital) at most the threshold %
            v, base = Decimal(str(got[names[0]].value)), Decimal(str(got[names[1]].value))
            t = Decimal(str(r["threshold"]))
            if base <= 0:
                return out(ComplianceStatus.MANUAL_REVIEW, fmt_crore(v), "base is zero or negative; check bank capital data")
            pct = v / base * 100
            cap = base * t / 100
            st = ComplianceStatus.PASS if pct <= t else ComplianceStatus.FAIL
            if st == ComplianceStatus.PASS and pct > t * Decimal("0.9"):
                st = ComplianceStatus.CONDITIONAL
            return out(st, f"{fmt_crore(v)} = {pct:.2f}% of {fmt_crore(base)}",
                       f"ceiling {t}% = {fmt_crore(cap)}; headroom {fmt_crore(cap - v)}"
                       + (" (>90% of the ceiling used)" if pct > t * Decimal("0.9") else ""),
                       threshold=f"≤ {t}% of {names[1].replace('_', ' ')}", utilisation=pct / t, headroom=cap - v)

        if op == "lesser_of_pct_lte":  # BR Act s.19(2): at most threshold% of the lesser of two bases
            v = Decimal(str(got[names[0]].value))
            a, b = Decimal(str(got[names[1]].value)), Decimal(str(got[names[2]].value))
            t = Decimal(str(r["threshold"]))
            cap = min(a, b) * t / 100
            which = names[1] if a <= b else names[2]
            st = ComplianceStatus.PASS if v <= cap else ComplianceStatus.FAIL
            return out(st, f"{fmt_crore(v)} held (face value)",
                       f"cap {t}% of {which.replace('_', ' ')} = {fmt_crore(cap)} (the lesser); headroom {fmt_crore(cap - v)}",
                       threshold=f"≤ {t}% of the lesser of {names[1].replace('_', ' ')} and {names[2].replace('_', ' ')}",
                       utilisation=v / cap if cap else None, headroom=cap - v)

        if op == "stop_loss_trigger":
            px = Decimal(str(got[names[0]].value))
            pct = Decimal(str(r["threshold"]))
            trigger = px * (1 - pct / 100)
            return out(ComplianceStatus.CONDITIONAL, f"acquisition ₹{px:.2f}",
                       f"Monitoring trigger configured: review/exit consideration if price ≤ ₹{trigger:.2f} "
                       f"({pct}% below acquisition). Trigger only, not a decision.",
                       threshold=f"{pct}% below acquisition price")

        if op == "within_limit":
            used = Decimal(str(got[names[0]].value))
            lim = Decimal(str(got[names[1]].value))
            if lim <= 0:
                return out(ComplianceStatus.MANUAL_REVIEW, fmt_crore(used), "limit is zero/negative; check CME data")
            util, head = used / lim, lim - used
            st = ComplianceStatus.PASS if used <= lim else ComplianceStatus.FAIL
            if st == ComplianceStatus.PASS and util > Decimal("0.9"):
                st = ComplianceStatus.CONDITIONAL
            return out(st, f"{fmt_crore(used)} of {fmt_crore(lim)} ({util * 100:.1f}% used)",
                       f"headroom {fmt_crore(head)}" + (" (>90% utilised)" if util > Decimal("0.9") else ""),
                       threshold=f"≤ {fmt_crore(lim)}", utilisation=util, headroom=head)

        raise ValueError(f"unknown operator {op}")

    @staticmethod
    def _fmt(v: Decimal, unit: str | None) -> str:
        if unit == "INR":
            return fmt_crore(v)
        if unit == "%":
            return f"{v:.2f}%"
        return str(v)

    def _thr_text(self, r: dict[str, Any]) -> str:
        op, t, u = r["operator"], r.get("threshold"), r.get("unit")
        sym = {"gte": "≥", "gt": ">", "lte": "≤", "lt": "<"}.get(op)
        if sym and t is not None:
            return f"{sym} {self._fmt(Decimal(str(t)), u)}"
        if op == "rating_at_least":
            return f"≥ {t} with {'/'.join(r.get('require_outlook', ['Stable']))} outlook"
        if op == "all_positive":
            return "PAT > 0 in each of 3 preceding FYs"
        return str(t)
