# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Versioned store for the internal data workbook (var/internal/).

Each accepted upload is kept read-only as <sha256>.xlsx with an index entry (data version, as-of date,
confidentiality, who uploaded it and when, the validation warnings). The newest accepted version is current;
older ones stay for audit and can be made current again. Which file a run used is resolved in this order:

  1. the current version in var/internal/index.json (uploaded in the app)
  2. a workbook in inputs/internal/ that passes validation (dropped in by hand)
  3. the SYNTHETIC sample named in config/tathya.yaml (labelled SYNTHETIC everywhere)
"""
from __future__ import annotations

import datetime as dt
import json
import os
import pathlib
import shutil
import stat
from typing import Any

from tathya.internal.workbook import InternalData, InternalDataError, validate

ROOT = pathlib.Path(__file__).resolve().parents[3]


def store_dir() -> pathlib.Path:
    if os.environ.get("TATHYA_INTERNAL_STORE"):
        return pathlib.Path(os.environ["TATHYA_INTERNAL_STORE"])
    return pathlib.Path(os.environ.get("TATHYA_VAR", ROOT / "var")) / "internal"


def _index_path() -> pathlib.Path:
    return store_dir() / "index.json"


def versions() -> list[dict[str, Any]]:
    p = _index_path()
    return json.loads(p.read_text()) if p.exists() else []


def _save(idx: list[dict[str, Any]]) -> None:
    _index_path().parent.mkdir(parents=True, exist_ok=True)
    _index_path().write_text(json.dumps(idx, indent=1, ensure_ascii=False))


def add_version(src: pathlib.Path, user: str, role: str) -> dict[str, Any]:
    """Validate and store an upload. Raises InternalDataError (with every error) if it does not validate."""
    rep, data = validate(src)
    if data is None:
        raise InternalDataError("; ".join(rep.errors))
    d = store_dir()
    d.mkdir(parents=True, exist_ok=True)
    dest = d / f"{data.sha256}.xlsx"
    if not dest.exists():
        shutil.copy2(src, dest)
        os.chmod(dest, stat.S_IRUSR | stat.S_IRGRP)
    idx = versions()
    for e in idx:
        e["current"] = False
    entry = {"sha256": data.sha256, "file": dest.name, "data_version": data.version,
             "as_of_date": data.meta.get("as_of_date"), "confidentiality": data.confidentiality,
             "synthetic": data.synthetic, "approved_by": data.meta.get("approved_by") or None,
             "uploaded_by": user, "role": role,
             "uploaded_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
             "warnings": rep.warnings, "summary": rep.summary, "current": True}
    idx = [e for e in idx if e["sha256"] != data.sha256] + [entry]
    _save(idx)
    return entry


def make_current(sha: str) -> dict[str, Any]:
    idx = versions()
    if not any(e["sha256"] == sha for e in idx):
        raise KeyError(sha)
    for e in idx:
        e["current"] = e["sha256"] == sha
    _save(idx)
    return next(e for e in idx if e["current"])


def resolve(cfg: dict[str, Any], inputs: pathlib.Path | None = None) -> tuple[InternalData | None, dict[str, Any]]:
    """The internal data a run uses, and where it came from (for the run record and the audit trail)."""
    cur = next((e for e in versions() if e.get("current")), None)
    if cur:
        p = store_dir() / cur["file"]
        rep, data = validate(p)
        if data is not None:
            return data, {"origin": "uploaded", "version": data.version, "sha256": data.sha256,
                          "synthetic": data.synthetic, "warnings": rep.warnings}
    for base in [x for x in (inputs, ROOT / "inputs") if x is not None]:
        for p in sorted((base / "internal").glob("*.xlsx")) if (base / "internal").exists() else []:
            rep, data = validate(p)
            if data is not None:
                return data, {"origin": "inputs/internal", "version": data.version, "sha256": data.sha256,
                              "synthetic": data.synthetic, "warnings": rep.warnings}
    syn = (cfg.get("internal") or {}).get("synthetic_file") or "inputs/synthetic/internal_data_SYNTHETIC.xlsx"
    p = ROOT / syn
    if p.exists():
        rep, data = validate(p)
        if data is not None:
            return data, {"origin": "synthetic sample", "version": data.version, "sha256": data.sha256,
                          "synthetic": True, "warnings": rep.warnings}
        return None, {"origin": "synthetic sample", "errors": rep.errors}
    return None, {"origin": "none", "errors": ["no internal data workbook found"]}
