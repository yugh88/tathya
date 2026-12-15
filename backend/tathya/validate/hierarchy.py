# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Source hierarchy (config/source_hierarchy.yaml): which document wins when two disagree, per field.

SEBI and exchange documents rank first; the RHP is authoritative for its own content and sits behind the exchanges
only for issue-process fields (price band, lot, dates, anchor allocation); aggregator sites rank last. A document's
tier comes from its kind; a URL on an aggregator host makes it an aggregator whatever it was classified as.
"""
from __future__ import annotations

import fnmatch
import pathlib
from dataclasses import dataclass
from functools import lru_cache
from typing import Any
from urllib.parse import urlparse

import yaml

ROOT = pathlib.Path(__file__).resolve().parents[3]
CONFIG = ROOT / "config" / "source_hierarchy.yaml"


@dataclass(frozen=True)
class Tier:
    id: str
    label: str
    rank: int


@lru_cache(maxsize=4)
def load(path: str | None = None) -> dict[str, Any]:
    return yaml.safe_load(pathlib.Path(path or CONFIG).read_text())


def is_market_field(field_id: str, cfg: dict[str, Any] | None = None) -> bool:
    cfg = cfg or load()
    base = field_id.split("@", 1)[0]
    return any(fnmatch.fnmatchcase(base, pat) for pat in cfg.get("market_fields", []))


def _host(url: str | None) -> str:
    try:
        h = (urlparse(url or "").hostname or "").lower()
    except ValueError:
        return ""
    return h[4:] if h.startswith("www.") else h


def tier_of(doc_type: str, url: str | None = None, cfg: dict[str, Any] | None = None) -> dict[str, Any]:
    cfg = cfg or load()
    tiers = cfg["tiers"]
    host = _host(url)
    for t in tiers:  # an aggregator URL wins over any kind label: its copy of a filing is still second-hand
        if host and any(host == h or host.endswith("." + h) for h in t.get("hosts", [])):
            return t
    for t in tiers:
        if doc_type in t.get("kinds", []):
            return t
    return next(t for t in tiers if t["id"] == "other")


def effective_rank(doc_type: str, url: str | None, field_id: str, cfg: dict[str, Any] | None = None) -> Tier:
    """Rank of a document for one field (lower is stronger)."""
    cfg = cfg or load()
    t = tier_of(doc_type, url, cfg)
    rank = t["rank"]
    if "rank_market_fields" in t and is_market_field(field_id, cfg):
        rank = t["rank_market_fields"]
    return Tier(t["id"], t["label"], int(rank))


def on_conflict(cfg: dict[str, Any] | None = None) -> str:
    v = (cfg or load()).get("on_conflict", "withhold")
    return v if v in ("rule_wins", "withhold") else "withhold"


def version(cfg: dict[str, Any] | None = None) -> str:
    return str((cfg or load()).get("version", "unversioned"))
