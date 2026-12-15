# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Reviewer actions as an append-only overlay on a run: originals are never modified.

Every action is written to var/review/actions.jsonl and mirrored into the hash-chained audit log.
Effective state = run output + latest action per subject. Approval enforces maker ≠ checker.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from typing import Any

from tathya.audit.chain import AuditChain

ROOT = pathlib.Path(__file__).resolve().parents[3]

ROLES = {"analyst", "reviewer", "approver", "auditor"}
VALUE_KINDS = ("correct", "mark_na", "resolve")  # actions that change a value: each creates a new run version
CAN = {
    "correct": {"analyst", "reviewer"},
    "mark_na": {"analyst", "reviewer"},
    "accept": {"analyst", "reviewer"},
    "resolve": {"reviewer", "approver"},
    "comment": {"analyst", "reviewer", "approver"},
    "section_status": {"reviewer"},
    "narrative": {"analyst", "reviewer"},  # replace a section's system narrative with person-written text (audited)
    "approve": {"approver"},
    "timing": {"analyst", "reviewer", "approver"},
    "suggest": {"analyst", "reviewer"},
    "final_size": {"reviewer", "approver"},  # the application size is entered by a person, never proposed by TATHYA  # ask the model for a NOT FOUND field: the answer is queued, never applied
}


class ReviewError(ValueError):
    pass


@dataclass
class Action:
    seq: int
    run_id: str
    kind: str
    subject: str
    user: str
    role: str
    timestamp: str
    before: Any = None
    after: Any = None
    reason: str = ""
    version: int = 1
    run_version: int | None = None  # the run version this action created (value changes) or acted on (the rest)


class ReviewStore:
    def __init__(self, var: pathlib.Path | None = None):
        self.var = var or ROOT / "var"
        self.path = self.var / "review" / "actions.jsonl"
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.audit = AuditChain(self.var / "audit" / "audit.jsonl")

    # ---------------------------------------------------------------- read
    def actions(self, run_id: str | None = None) -> list[Action]:
        if not self.path.exists():
            return []
        out = [Action(**json.loads(line)) for line in self.path.read_text().splitlines() if line.strip()]
        return [a for a in out if run_id is None or a.run_id == run_id]

    def overrides(self, run_id: str) -> dict[str, Action]:
        """Latest correction per field (a field can be corrected several times; versions increase)."""
        latest: dict[str, Action] = {}
        for a in self.actions(run_id):
            if a.kind in ("correct", "resolve", "mark_na"):
                latest[a.subject] = a
        return latest

    def versions(self, run_id: str, subject: str) -> list[Action]:
        return [a for a in self.actions(run_id) if a.subject == subject]

    # ---------------------------------------------------------------- write
    @staticmethod
    def _authorize(kind: str, role: str) -> None:
        if role not in ROLES:
            raise ReviewError(f"unknown role {role}")
        if role not in CAN.get(kind, set()):
            raise ReviewError(f"role '{role}' may not '{kind}'")

    def _append(self, run_id: str, kind: str, subject: str, user: str, role: str, before: Any, after: Any,
                reason: str) -> Action:
        if role not in ROLES:
            raise ReviewError(f"unknown role {role}")
        if role not in CAN.get(kind, set()):
            raise ReviewError(f"role '{role}' may not '{kind}'")
        prior = self.versions(run_id, subject)
        run_acts = self.actions(run_id)
        cur = 1 + sum(1 for p in run_acts if p.kind in VALUE_KINDS)
        a = Action(seq=len(self.actions()) + 1, run_id=run_id, kind=kind, subject=subject, user=user, role=role,
                   timestamp=dt.datetime.now(dt.UTC).isoformat().replace("+00:00", "Z"), before=before, after=after,
                   reason=reason, version=(max((p.version for p in prior), default=1) + 1) if kind != "comment" else 1,
                   run_version=cur + 1 if kind in VALUE_KINDS else cur)
        with self.path.open("a") as fh:
            fh.write(json.dumps(a.__dict__, default=str) + "\n")
        self.audit.append(actor=f"user:{user}", action=f"review:{kind}", subject=subject, before=before, after=after,
                          reason=reason, version=a.version, page_or_section=f"{run_id} v{a.run_version}")
        return a

    def correct(self, run: dict, field_id: str, new_value: str, reason: str, user: str, role: str) -> Action:
        self._authorize("correct", role)
        if not reason or len(reason.strip()) < 5:
            raise ReviewError("a correction needs a reason (≥5 characters)")
        f = run["facts"].get(field_id)
        if f is None:
            raise ReviewError(f"unknown field {field_id}")
        if f.get("unit") not in (None, "text"):
            try:
                Decimal(str(new_value).replace(",", ""))
            except InvalidOperation as e:
                raise ReviewError(f"{field_id} is numeric; '{new_value}' is not a number") from e
            new_value = str(Decimal(str(new_value).replace(",", "")))
        cur = self.overrides(run["run_id"]).get(field_id)
        before = cur.after if cur else f.get("value")
        return self._append(run["run_id"], "correct", field_id, user, role, before, new_value, reason.strip())

    def accept(self, run: dict, field_id: str, user: str, role: str) -> Action:
        self._authorize("accept", role)
        if field_id not in run["facts"]:
            raise ReviewError(f"unknown field {field_id}")
        cur = self.overrides(run["run_id"]).get(field_id)
        val = cur.after if cur else run["facts"][field_id].get("value")
        return self._append(run["run_id"], "accept", field_id, user, role, val, val, "accepted as cited")

    def mark_na(self, run: dict, field_id: str, reason: str, user: str, role: str) -> Action:
        self._authorize("mark_na", role)
        if not reason or len(reason.strip()) < 5:
            raise ReviewError("marking N.A. needs a reason (≥5 characters)")
        if field_id not in run["facts"]:
            raise ReviewError(f"unknown field {field_id}")
        return self._append(run["run_id"], "mark_na", field_id, user, role, run["facts"][field_id].get("value"), "N.A.",
                            reason.strip())

    def resolve_conflict(self, run: dict, exc_id: str, field_id: str, chosen_value: str, reason: str, user: str,
                         role: str) -> Action:
        self._authorize("resolve", role)
        exc = next((e for e in run["exceptions"] if e["exc_id"] == exc_id), None)
        if exc is None:
            raise ReviewError(f"unknown exception {exc_id}")
        if not reason:
            raise ReviewError("conflict resolution needs a rationale")
        return self._append(run["run_id"], "resolve", field_id, user, role, None, chosen_value, f"{exc_id}: {reason}")

    def comment(self, run: dict, subject: str, text: str, user: str, role: str) -> Action:
        return self._append(run["run_id"], "comment", subject, user, role, None, text, "")

    def suggest(self, run: dict, field_id: str, answer: dict, user: str, role: str) -> Action:
        """A model's answer for a NOT FOUND field, put in the review queue. It changes no value and creates no version:
        a person applies it with a correction (maker) that an approver then checks (checker)."""
        self._authorize("suggest", role)
        f = run["facts"].get(field_id)
        if f is None:
            raise ReviewError(f"unknown field {field_id}")
        if f.get("value") is not None:
            raise ReviewError(f"{field_id} already has a value; the model is asked only for NOT FOUND fields")
        return self._append(run["run_id"], "suggest", field_id, user, role, None, answer,
                            "model answer for a NOT FOUND field, queued for review")

    def section_status(self, run: dict, section: str, status: str, user: str, role: str, reason: str = "") -> Action:
        self._authorize("section_status", role)
        if status not in ("draft", "reviewed", "returned"):
            raise ReviewError("status must be draft / reviewed / returned")
        return self._append(run["run_id"], "section_status", section, user, role, None, status, reason)

    def narrative(self, run: dict, section: str, text: str, reason: str, user: str, role: str) -> Action:
        """Edit a section's narrative. The system text is kept in the record; numbers stay where the facts and
        calculations are, so a narrative edit changes no value and creates no version."""
        self._authorize("narrative", role)
        if not text.strip() or len(reason.strip()) < 5:
            raise ReviewError("a narrative edit needs text and a reason")
        return self._append(run["run_id"], "narrative", section, user, role, None, text.strip(), reason.strip())

    def timing(self, run: dict, subject: str, payload: dict, user: str, role: str) -> Action:
        """Team time study: 'review_start' opens a timed review (closed by the next approval); 'manual_test' stores a
        stopwatch run of finding fields in the RHP by hand. Recorded like any action, so it is audited."""
        self._authorize("timing", role)
        if subject not in ("review_start", "manual_test", "stage_sample"):
            raise ReviewError("timing subject must be review_start, manual_test or stage_sample")
        if subject == "manual_test":
            fields = payload.get("fields")
            if not isinstance(fields, list) or not 1 <= len(fields) <= 30:
                raise ReviewError("manual_test needs 1–30 timed fields")
            for f in fields:
                sec = f.get("seconds") if isinstance(f, dict) else None
                if not isinstance(sec, (int, float)) or not 0 < sec <= 7200:
                    raise ReviewError("each timed field needs seconds between 0 and 7200")
            payload = {"fields": [{"field_id": str(f.get("field_id", ""))[:80], "seconds": round(float(f["seconds"]), 1),
                                   "answer": str(f.get("answer", ""))[:200]} for f in fields]}
        elif subject == "stage_sample":
            from tathya.review.timing import STAGES

            stage, items, sec = payload.get("stage"), payload.get("items"), payload.get("seconds")
            if stage not in STAGES:
                raise ReviewError(f"stage must be one of {', '.join(STAGES)}")
            if not isinstance(items, int) or not 1 <= items <= 500:
                raise ReviewError("items done must be a whole number from 1 to 500")
            if not isinstance(sec, (int, float)) or not 1 <= sec <= 36000:
                raise ReviewError("seconds must be between 1 and 36000")
            payload = {"stage": stage, "items": items, "seconds": round(float(sec), 1)}
        else:
            payload = {}
        return self._append(run["run_id"], "timing", subject, user, role, None, payload, "team time study")

    def final_size(self, run: dict, payload: dict, reason: str, user: str, role: str) -> Action:
        """Record the application size a person decided (amount, whole lots at the upper band, the limits checked).
        Refused if it breaches a limit the calculator can check; changes no extracted value (no new run version)."""
        self._authorize("final_size", role)
        if len(reason.strip()) < 5:
            raise ReviewError("a final size needs a reason")
        if payload.get("breaches"):
            raise ReviewError("size breaches " + ", ".join(payload["breaches"]) + ": not recorded")
        return self._append(run["run_id"], "final_size", "application", user, role, None, payload, reason.strip())

    def approve(self, run: dict, user: str, role: str, reason: str = "", version: int | None = None) -> Action:
        """Approve the run at its current version. `version` is the version the approver was looking at: if the run
        has moved on since, the approval is refused (approve what you saw, never a later edit)."""
        self._authorize("approve", role)
        acts = self.actions(run["run_id"])
        makers = {a.user for a in acts if a.kind in ("correct", "resolve", "section_status", "mark_na", "accept")}
        if user in makers:
            raise ReviewError("maker-checker: the approver must not have edited or reviewed this run")
        cur = 1 + sum(1 for a in acts if a.kind in VALUE_KINDS)
        if version is not None and version != cur:
            raise ReviewError(f"stale: you are approving version {version} but the current version is {cur}")
        if run["policy"]["blocked"]:
            # approval of the *draft for IC circulation* is allowed; the investment conclusion stays human-only
            reason = (reason + " | ").lstrip(" |") + "policy conclusion BLOCKED: approved for IC circulation as draft only"
        return self._append(run["run_id"], "approve", "IC_NOTE", user, role, None, "approved_for_ic", reason)
