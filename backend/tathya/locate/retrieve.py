# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Per-field page retrieval: search only the sections a field usually lives in, rank pages, log the top k.

Scoring is hybrid: BM25 over page text, optionally fused (reciprocal rank fusion) with a small CPU embedding model.
The embedding model is optional and loaded lazily; without it retrieval is BM25-only, which is the CPU-cheap path
the deployed server uses unless the embedder measurably helps (see eval/report.md, retrieval section).
"""
from __future__ import annotations

import math
import pathlib
import re
from collections import Counter
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

import yaml

from tathya.ingest.parse import Page
from tathya.locate.sections import SectionIndex

ROOT = pathlib.Path(__file__).resolve().parents[3]
COVER = (1, 3)
_TOKEN = re.compile(r"[a-z0-9₹%]+")
STOP = {
    "the", "of", "and", "to", "in", "a", "for", "on", "by", "is", "be", "our", "we", "as", "at", "or", "with", "from",
    "this", "that", "are", "any", "its", "which", "an",
}


@lru_cache(maxsize=1)
def field_spec() -> dict[str, dict[str, Any]]:
    return yaml.safe_load((ROOT / "config" / "fields.yaml").read_text())["fields"]


def family(field_id: str) -> str:
    return field_id.split("@")[0]


def spec_for(field_id: str) -> dict[str, Any]:
    fam = family(field_id)
    spec = field_spec()
    if fam in spec:
        return spec[fam]
    base = re.sub(r"_\d\d$", "_01", fam)  # promoter_ofs_row_02 -> promoter_ofs_row_01 spec
    return spec.get(base, {"sections": [], "query": fam.replace("_", " "), "type": "text"})


def tokens(text: str) -> list[str]:
    return [t for t in _TOKEN.findall(text.lower()) if t not in STOP and len(t) > 1]


@dataclass
class PageIndex:
    """BM25 statistics over one document's pages."""
    pages: list[Page]
    tf: list[Counter] = field(default_factory=list)
    df: Counter = field(default_factory=Counter)
    avgdl: float = 1.0

    def __post_init__(self) -> None:
        self.tf = [Counter(tokens(p.text)) for p in self.pages]
        for c in self.tf:
            self.df.update(c.keys())
        self.avgdl = sum(sum(c.values()) for c in self.tf) / max(1, len(self.tf))

    def bm25(self, query: str, page_nos: list[int], k1: float = 1.4, b: float = 0.75) -> list[tuple[int, float]]:
        q = tokens(query)
        n = len(self.pages)
        out = []
        for pn in page_nos:
            c = self.tf[pn - 1]
            dl = sum(c.values()) or 1
            s = 0.0
            for t in q:
                if t not in c:
                    continue
                idf = math.log(1 + (n - self.df[t] + 0.5) / (self.df[t] + 0.5))
                s += idf * c[t] * (k1 + 1) / (c[t] + k1 * (1 - b + b * dl / self.avgdl))
            out.append((pn, s))
        return sorted(out, key=lambda x: -x[1])


def scope(idx: SectionIndex, field_id: str, n_pages: int) -> list[int]:
    pages: list[int] = []
    for sec in spec_for(field_id).get("sections", []):
        if sec == "cover":
            pages += list(range(COVER[0], min(COVER[1], n_pages) + 1))
        else:
            pages += idx.pages(sec)
    return sorted(set(pages))


def period_terms(field_id: str) -> str:
    """'revenue_ops@FY2026' -> 'fiscal 2026 march 31 2026' so the period column is found on the page."""
    if "@" not in field_id:
        return ""
    p = field_id.split("@")[1]
    m = re.search(r"(\d{4})", p)
    return f"fiscal {m.group(1)} march 31 {m.group(1)}" if m else ""


class Retriever:
    def __init__(self, pages: list[Page], idx: SectionIndex, embedder: Any | None = None) -> None:
        self.pages, self.idx, self.bm = pages, idx, PageIndex(pages)
        self.embedder = embedder
        self._emb_cache: dict[int, Any] = {}

    def _embed_rank(self, query: str, page_nos: list[int]) -> list[tuple[int, float]]:
        import numpy as np
        todo = [p for p in page_nos if p not in self._emb_cache]
        if todo:
            vecs = list(self.embedder.embed([self.pages[p - 1].text[:2000] for p in todo]))
            self._emb_cache.update(dict(zip(todo, vecs, strict=True)))
        q = np.array(next(iter(self.embedder.query_embed([query]))))
        sims = [(p, float(np.dot(q, self._emb_cache[p]))) for p in page_nos]
        return sorted(sims, key=lambda x: -x[1])

    def _rank(self, query: str, cand: list[int]) -> list[tuple[int, float]]:
        ranked = self.bm.bm25(query, cand)
        if self.embedder is not None and len(cand) > 1:
            emb = self._embed_rank(query, cand)
            rrf: Counter = Counter()
            for lst in (ranked, emb):
                for r, (p, _) in enumerate(lst):
                    rrf[p] += 1 / (60 + r)
            ranked = sorted(rrf.items(), key=lambda x: -x[1])
        return ranked

    def top_pages(self, field_id: str, k: int = 4, widen: bool = True) -> list[tuple[int, float]]:
        """Sections are searched in preference order (tiers): the summary financial pages before the 100-page
        restated statements whose notes repeat every line item; a later tier only fills the remaining slots."""
        spec = spec_for(field_id)
        query = f"{spec.get('query', '')} {spec.get('desc', '')} {period_terms(field_id)}"
        tiers: list[list[int]] = []
        for sec in spec.get("sections", []):
            ps = list(range(COVER[0], min(COVER[1], len(self.pages)) + 1)) if sec == "cover" else self.idx.pages(sec)
            if family(field_id).startswith("risk_") and ps:
                ps = ps[:8]  # the first risk factors sit on the opening pages of the section
            if ps:
                tiers.append(ps)
        if not tiers and widen:
            tiers = [[p.number for p in self.pages]]
        out: list[tuple[int, float]] = []
        seen: set[int] = set()
        for ps in tiers:
            for p, s in self._rank(query, [p for p in ps if p not in seen]):
                if s <= 0 and out:
                    continue
                out.append((p, s))
                seen.add(p)
                if len(out) >= k:
                    return out
        return out[:k]
