"""Tamper-evident, append-only audit log (SHA-256 hash chain).

hash_n = SHA256(prev_hash || canonical_json(event_n without hash))
Any edit, deletion or reordering of an earlier event breaks verification from that point on.
Storage-agnostic: works on a list (tests), JSONL file (local) or DB rows (API).
"""
from __future__ import annotations

import hashlib
import json
import pathlib
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from tathya.models import AuditEvent

GENESIS = "0" * 64


def _default(o: Any) -> Any:
    if isinstance(o, Decimal):
        return str(o)
    if hasattr(o, "isoformat"):
        return o.isoformat()
    if hasattr(o, "model_dump"):
        return o.model_dump(mode="json")
    raise TypeError(type(o))


def canonical(ev: AuditEvent) -> bytes:
    d = ev.model_dump(mode="json", exclude={"hash"})
    return json.dumps(d, sort_keys=True, separators=(",", ":"), default=_default, ensure_ascii=False).encode()


def compute_hash(ev: AuditEvent) -> str:
    return hashlib.sha256(ev.prev_hash.encode() + canonical(ev)).hexdigest()


class AuditChain:
    def __init__(self, path: str | pathlib.Path | None = None):
        self.path = pathlib.Path(path) if path else None
        self.events: list[AuditEvent] = []
        if self.path and self.path.exists():
            for line in self.path.read_text().splitlines():
                if line.strip():
                    self.events.append(AuditEvent.model_validate_json(line))

    @property
    def head(self) -> str:
        return self.events[-1].hash if self.events else GENESIS

    def append(self, **kw: Any) -> AuditEvent:
        ev = AuditEvent(seq=len(self.events) + 1, prev_hash=self.head, **kw)
        ev.hash = compute_hash(ev)
        self.events.append(ev)
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a") as f:
                f.write(ev.model_dump_json() + "\n")
        return ev

    @staticmethod
    def verify(events: Iterable[AuditEvent]) -> tuple[bool, int | None, str]:
        prev = GENESIS
        for i, ev in enumerate(events, start=1):
            if ev.seq != i:
                return False, i, f"sequence gap at {i} (found {ev.seq})"
            if ev.prev_hash != prev:
                return False, i, f"prev_hash mismatch at seq {i}"
            if compute_hash(ev) != ev.hash:
                return False, i, f"content hash mismatch at seq {i} (event altered)"
            prev = ev.hash
        return True, None, "chain intact"
