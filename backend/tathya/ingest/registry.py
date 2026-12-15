# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Task 1: intake, classification, metadata and immutable storage.

Drop files anywhere under inputs/. `scan_inputs()`:
  * quarantine checks: magic bytes, size cap, page cap, no embedded JavaScript/launch actions
  * sha256 + metadata record (doc id, file name, type, version/date, owner, confidentiality, ingestion ts)
  * copy of the original into the WORM store (var/store/originals/<sha256>.<ext>, read-only)
  * classification by content, so the organiser's real files replace stand-ins with no code change
Public snapshots keep the retrieval timestamp from inputs/public/manifest.json.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import pathlib
import re
import shutil
import stat

import pymupdf

from tathya.models import Confidentiality, DocumentRecord

MAX_BYTES = 64 * 1024 * 1024
MAX_PAGES = 1500
ALLOWED = {".pdf": b"%PDF", ".xlsx": b"PK\x03\x04", ".docx": b"PK\x03\x04", ".html": None, ".htm": None,
           ".json": None, ".yaml": None, ".yml": None, ".png": b"\x89PNG", ".jpg": b"\xff\xd8", ".jpeg": b"\xff\xd8"}

# Source hierarchy: config/source_hierarchy.yaml (SEBI/exchanges first, RHP for its own content, aggregators last).
# The rank stored on a document is its tier's base rank; reconcile() refines it per field (market vs RHP content).
def _hierarchy() -> dict[str, int]:
    from tathya.validate.hierarchy import load
    return {k: int(t["rank"]) for t in load()["tiers"] for k in t.get("kinds", [])}


HIERARCHY = {**_hierarchy(), "readme": 9, "data_document": 9, "problem_statement": 9, "other": 9,
             "sample_ipo_working": 6, "sample_ic_note": 6}

INTERNAL_KINDS = {"investment_policy", "cme_summary", "internal_data", "sample_ipo_working", "sample_ic_note"}
RESTRICTED_KINDS = {"investment_policy", "cme_summary", "internal_data"}  # the bank's policy and exposures: Restricted roles only


class QuarantineError(Exception):
    pass


def sha256_file(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def quarantine_check(p: pathlib.Path) -> None:
    import hashlib

    from tathya.eval.splits import assert_unlocked
    assert_unlocked(p, "ingestion", hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else None)
    ext = p.suffix.lower()
    if ext not in ALLOWED:
        raise QuarantineError(f"extension not allowed: {ext}")
    size = p.stat().st_size
    if size > MAX_BYTES:
        raise QuarantineError(f"file too large: {size}")
    magic = ALLOWED[ext]
    if magic and not p.read_bytes()[: len(magic)] == magic:
        raise QuarantineError("magic bytes do not match extension")
    if ext == ".pdf":
        raw = p.read_bytes()
        if re.search(rb"/JavaScript|/JS\s|/Launch|/EmbeddedFile", raw):
            raise QuarantineError("PDF contains active content (JavaScript/Launch/EmbeddedFile)")
        with pymupdf.open(p) as d:
            if d.page_count > MAX_PAGES:
                raise QuarantineError(f"too many pages: {d.page_count}")
            if d.is_encrypted:
                raise QuarantineError("encrypted PDF")


AGGREGATOR_NAMES = ("chittorgarh", "investorgain", "ipoplatform", "ipocentral", "moneycontrol", "ipowatch")


def classify(p: pathlib.Path, first_text: str, pages: int | None = None) -> str:
    """Document kind from the file name and the text of its first pages. Short exchange documents are tested before
    the RHP, because an anchor letter or issue notice also names the red herring prospectus on its first page."""
    n, t = p.name.lower(), first_text.lower()
    if p.suffix.lower() == ".xlsx":
        if "internal_data" in n or "internal data" in n:
            return "internal_data"
        if "cme" in n or "exposure" in n:
            return "cme_summary"
        if "working" in n:
            return "sample_ipo_working"
        return "other"
    if p.suffix.lower() == ".docx":
        return "sample_ic_note" if ("ic" in n or "note" in n) else "other"
    if any(a in n for a in AGGREGATOR_NAMES):
        return "aggregator_snapshot"
    if "tasks to implement" in t or n.startswith(("uc2", "uc1", "uc3", "uc4")) or "problem statement" in n:
        return "problem_statement"
    long_doc = pages is None or pages >= 80
    if long_doc and t.lstrip().startswith("(please scan this qr code to view this prospectus)"):
        return "prospectus"
    if long_doc and "red herring prospectus" in t[:3000]:
        return "rhp"
    if not long_doc and ("abridged prospectus" in t[:1500] or "abridged" in n):
        return "abridged_prospectus"
    if "basis of allotment" in t:
        return "basis_of_allotment_ad"
    if "regulation 30" in t or "reg 30" in t:
        return "post_listing_disclosure"
    if "anchor investor" in t and ("allocation" in t or "allocated" in t):
        return "anchor_filing"
    if "bidding centre" in t or "bidding center" in t or "bidding_centre" in n or "bidding_center" in n:
        return "bidding_centres"
    if "security parameters" in t or "security_parameters" in n or "pre-open" in t and "ipo" in t:
        return "security_parameters"
    if "application form" in t[:1500] or "application_form" in n:
        return "sample_application_form"
    if "issue information" in t or "issue_information" in n or ("issue period" in t and "price range" in t):
        return "issue_information"
    if "price band" in t and ("advertisement" in t or "_ad" in n or n.startswith("ad")):
        return "price_band_ad"
    if t.lstrip().startswith("(please scan this qr code to view this prospectus)") or "\nprospectus\n" in t[:400]:
        return "prospectus"
    if "notice no" in t or "notice" in n and ("bse" in n or "nse" in n):
        return "exchange_notice"
    if "red herring prospectus" in t[:3000]:
        return "rhp"
    if "investment policy" in t or "policy" in n:
        return "investment_policy"
    if "rating rationale" in t or "rating" in n:
        return "rating_rationale"
    if "problem statement" in t or n.startswith("uc2"):
        return "problem_statement"
    return "other"


def _make_readonly(p: pathlib.Path) -> None:
    os.chmod(p, stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)


def scan_inputs(inputs: pathlib.Path, store: pathlib.Path) -> tuple[list[DocumentRecord], list[dict]]:
    manifest = {}
    mpath = inputs / "public" / "manifest.json"
    if mpath.exists():
        manifest = {e["file"]: e for e in json.loads(mpath.read_text())}
    docs: list[DocumentRecord] = []
    rejected: list[dict] = []
    seen: dict[str, str] = {}
    originals = store / "originals"
    originals.mkdir(parents=True, exist_ok=True)
    for p in sorted(inputs.rglob("*")):
        if not p.is_file() or p.name in {"README.md", "manifest.json"} or p.name.startswith(".") \
                or p.name.endswith(".meta.json"):
            continue
        # HTML snapshots are rendered to PDF alongside; ingest the PDF render only
        if p.suffix.lower() in {".html", ".htm"} and p.with_suffix(".pdf").exists():
            continue
        try:
            quarantine_check(p)
        except QuarantineError as e:
            rejected.append({"file": str(p.relative_to(inputs)), "reason": str(e)})
            continue
        digest = sha256_file(p)
        first = ""
        pages = None
        if p.suffix.lower() == ".pdf":
            with pymupdf.open(p) as d:
                pages = d.page_count
                first = "\n".join(d[i].get_text() for i in range(min(2, d.page_count)))
        m = manifest.get(p.name, {})
        side = p.with_name(p.name + ".meta.json")  # metadata captured at upload (owner, confidentiality, version date)
        if side.exists():
            sm = json.loads(side.read_text())
            m = {**m, "source_owner": sm.get("source_owner"), "doc_date": sm.get("version_date"),
                 "kind": sm.get("doc_type") or m.get("kind"), "declared_confidentiality": sm.get("confidentiality")}
        kind = m.get("kind") or classify(p, first, pages)
        rel = p.relative_to(inputs)
        synthetic = "SYNTHETIC" in p.name.upper()
        if rel.parts[0] == "public" and kind not in INTERNAL_KINDS:  # bank data is never Public, whatever folder
            conf = Confidentiality.PUBLIC
        elif kind in INTERNAL_KINDS or synthetic:
            conf = Confidentiality.RESTRICTED if kind in RESTRICTED_KINDS else Confidentiality.INTERNAL
        elif kind in {"problem_statement", "readme", "data_document"}:
            conf = Confidentiality.INTERNAL
        else:
            conf = Confidentiality.CONFIDENTIAL  # safe default for unknown organiser files
        declared = m.get("declared_confidentiality")
        if declared:
            conf = Confidentiality(declared)
            if kind in INTERNAL_KINDS and conf == Confidentiality.PUBLIC:
                conf = Confidentiality.RESTRICTED if kind in RESTRICTED_KINDS else Confidentiality.CONFIDENTIAL  # never Public
        dest = originals / f"{digest}{p.suffix.lower()}"
        if not dest.exists():
            shutil.copy2(p, dest)
            _make_readonly(dest)
        ver = m.get("doc_date")
        doc = DocumentRecord(
            doc_id=f"DOC-{digest[:10]}",
            filename=p.name,
            doc_type=kind,
            version_date=dt.date.fromisoformat(ver) if ver else None,
            source_owner=m.get("source_owner", "organiser package" if rel.parts[0] != "public" else "public"),
            confidentiality=conf,
            sha256=digest,
            retrieved_at=dt.datetime.fromisoformat(m["retrieved_at"]) if m.get("retrieved_at") else None,
            url=m.get("url"),
            pages=pages,
            hierarchy_rank=m.get("hierarchy_rank", HIERARCHY.get(kind, 9)),
            synthetic=synthetic,
            use=m.get("use", "primary"),
            note=(m.get("note", "") + (f" Duplicate bytes of {seen[digest]}." if digest in seen else "")).strip(),
        )
        seen.setdefault(digest, p.name)
        docs.append(doc)
    return docs, rejected
