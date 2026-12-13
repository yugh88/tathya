# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Tamper-evident, append-only audit log (SHA-256 hash chain).

hash_n = SHA256(prev_hash || canonical_json(event_n without hash))
Any edit, deletion or reordering of an earlier event breaks verification from that point on.
Storage-agnostic: works on a list (tests), JSONL file (local) or DB rows (API).
"""
from __future__ import annotations

import fcntl
import hashlib
import json
import pathlib
import threading
from collections.abc import Iterable
from decimal import Decimal
from typing import Any

from tathya.models import AuditEvent

GENESIS = "0" * 64
_APPEND = threading.Lock()  # one writer at a time in this process; flock below covers other processes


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


def _last_event(f) -> AuditEvent | None:
    """Last event in an open JSONL file (reads backwards from the end, not the whole file)."""
    f.seek(0, 2)
    end = f.tell()
    if end == 0:
        return None
    step, pos = 4096, end
    while pos > 0:
        pos = max(0, pos - step)
        f.seek(pos)
        lines = [ln for ln in f.read(end - pos).split(b"\n") if ln.strip()]  # bytes: a seek never splits a character
        if len(lines) >= 2 or pos == 0:
            return AuditEvent.model_validate_json(lines[-1].decode()) if lines else None
        step *= 2
    return None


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
        if not self.path:
            ev = AuditEvent(seq=len(self.events) + 1, prev_hash=self.head, **kw)
            ev.hash = compute_hash(ev)
            self.events.append(ev)
            return ev
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with _APPEND, self.path.open("a+b") as f:
            fcntl.flock(f, fcntl.LOCK_EX)  # the file, not this object's memory, is the chain: chain from its last event
            try:
                last = _last_event(f)
                ev = AuditEvent(seq=(last.seq if last else 0) + 1, prev_hash=last.hash if last else GENESIS, **kw)
                ev.hash = compute_hash(ev)
                f.seek(0, 2)
                f.write((ev.model_dump_json() + "\n").encode())
                f.flush()
            finally:
                fcntl.flock(f, fcntl.LOCK_UN)
        self.events.append(ev)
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
