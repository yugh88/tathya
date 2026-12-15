# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Deal-pack import: the documents an analyst downloads by hand from the NSE/BSE IPO page (AU Treasury session,
14-Dec-2026, 22:55 "we can download it manually", 24:26 the issue page's documents).

A folder or a .zip of RHP, issue information, price-band ad, anchor allocation report, bidding centres, security
parameters (any subset) becomes deals/<deal>/inputs/public/ with one manifest entry per file: kind (auto-classified,
overridable), sha256, optional source URL, retrieval timestamp, source owner and the hierarchy rank. Every file passes
the same quarantine as any other input. Internal bank data (policy, CME) is refused here: it goes through the
role-gated Internal data module, never into a public deal pack.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import re
import shutil
import tempfile
import zipfile
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlparse

import pymupdf
import yaml

from tathya.ingest.registry import (
    ALLOWED,
    HIERARCHY,
    INTERNAL_KINDS,
    QuarantineError,
    classify,
    quarantine_check,
    sha256_file,
)

ROOT = pathlib.Path(__file__).resolve().parents[3]
DEALS = ROOT / "deals"
SLUG = re.compile(r"^[a-z0-9][a-z0-9_]{1,47}$")
MAX_FILES = 200
MAX_TOTAL = 512 * 1024 * 1024  # uncompressed bytes in one pack
MAX_RATIO = 200                 # compressed → uncompressed expansion per member (zip-bomb guard)
OWNERS = {"sebi.gov.in": "SEBI", "nseindia.com": "NSE", "bseindia.com": "BSE"}
SME_MARKERS = ("sme platform", "emerge platform", "nse emerge", "bse sme", "sme exchange", "sme ipo")


class PackError(ValueError):
    pass


@dataclass
class PackReport:
    deal: str
    imported: list[dict[str, Any]] = field(default_factory=list)
    duplicates: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[dict[str, Any]] = field(default_factory=list)
    board: str | None = None
    board_evidence: str = ""
    deal_yaml_created: bool = False

    def as_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def owner_of(url: str | None) -> str:
    host = (urlparse(url or "").hostname or "").lower().removeprefix("www.")
    for h, name in OWNERS.items():
        if host == h or host.endswith("." + h):
            return name
    return host or "manual download"


def safe_extract(zpath: pathlib.Path, dest: pathlib.Path) -> list[pathlib.Path]:
    """Extract a zip with path-traversal, symlink, count, size and expansion-ratio checks. Nested zips are skipped."""
    out: list[pathlib.Path] = []
    total = 0
    with zipfile.ZipFile(zpath) as z:
        members = [m for m in z.infolist() if not m.is_dir()]
        if len(members) > MAX_FILES:
            raise PackError(f"too many files in pack: {len(members)} > {MAX_FILES}")
        for m in members:
            name = m.filename.replace("\\", "/")
            parts = pathlib.PurePosixPath(name).parts
            if name.startswith("/") or ".." in parts or re.match(r"^[A-Za-z]:", name):
                raise PackError(f"unsafe path in zip: {m.filename}")
            if (m.external_attr >> 16) & 0o170000 == 0o120000:
                raise PackError(f"symlink in zip: {m.filename}")
            if parts and (parts[0] == "__MACOSX" or parts[-1].startswith(".")):
                continue
            total += m.file_size
            if total > MAX_TOTAL:
                raise PackError("pack too large when uncompressed")
            if m.compress_size and m.file_size / m.compress_size > MAX_RATIO:
                raise PackError(f"suspicious compression ratio: {m.filename}")
            if name.lower().endswith(".zip"):
                continue
            target = dest / pathlib.PurePosixPath(name).name  # flatten: folders inside the pack carry no meaning
            i = 1
            while target.exists():
                target = dest / f"{target.stem}_{i}{target.suffix}"
                i += 1
            with z.open(m) as src, target.open("wb") as fh:
                shutil.copyfileobj(src, fh)
            out.append(target)
    return out


def _first_text(p: pathlib.Path, n: int = 3) -> tuple[str, int | None]:
    if p.suffix.lower() != ".pdf":
        return "", None
    with pymupdf.open(p) as d:
        return "\n".join(d[i].get_text() for i in range(min(n, d.page_count))), d.page_count


def detect_board(rhp: pathlib.Path) -> tuple[str, str]:
    """Mainboard or SME from the RHP's cover pages (the exchange platform named there). Evidence string included."""
    text, _ = _first_text(rhp, 4)
    low = text.lower()
    for mark in SME_MARKERS:
        i = low.find(mark)
        if i >= 0:
            return "sme", f"'{text[max(0, i - 40):i + len(mark) + 40].strip()}' on the RHP cover pages"
    return "mainboard", "no SME platform named on the RHP cover pages"


def _safe_name(name: str) -> str:
    stem, suf = pathlib.Path(name).stem, pathlib.Path(name).suffix.lower()
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("._") or "file"
    return f"{stem[:100]}{suf}"


def import_pack(src: str | pathlib.Path, deal: str, *, urls: dict[str, str] | None = None,
                kinds: dict[str, str] | None = None, retrieved_at: dt.datetime | None = None,
                as_of: str | None = None, issuer: str | None = None, imported_by: str = "system",
                root: pathlib.Path = DEALS) -> PackReport:
    """Import a folder or .zip into deals/<deal>/. `urls` and `kinds` are keyed by the file's original name."""
    if not SLUG.match(deal):
        raise PackError("deal name: lowercase letters, digits and underscores, 2–48 characters")
    src = pathlib.Path(src)
    urls, kinds = urls or {}, kinds or {}
    when = (retrieved_at or dt.datetime.now(dt.UTC)).isoformat(timespec="seconds")
    rep = PackReport(deal=deal)
    base = root / deal
    public = base / "inputs" / "public"
    public.mkdir(parents=True, exist_ok=True)
    mpath = public / "manifest.json"
    manifest: list[dict[str, Any]] = json.loads(mpath.read_text()) if mpath.exists() else []
    have = {e.get("sha256"): e["file"] for e in manifest}
    with tempfile.TemporaryDirectory(prefix="tathya_pack_") as tmp:
        tmpd = pathlib.Path(tmp)
        if src.is_file() and src.suffix.lower() == ".zip":
            files = safe_extract(src, tmpd)
        elif src.is_dir():
            files = sorted(p for p in src.rglob("*") if p.is_file() and not p.name.startswith("."))
            if len(files) > MAX_FILES:
                raise PackError(f"too many files in folder: {len(files)} > {MAX_FILES}")
        elif src.is_file():
            files = [src]
        else:
            raise PackError(f"not found: {src}")
        for f in files:
            orig = f.name
            if f.suffix.lower() not in ALLOWED or f.name in ("manifest.json",) or f.name.endswith(".meta.json"):
                rep.rejected.append({"file": orig, "reason": f"not a supported document type ({f.suffix or 'none'})"})
                continue
            try:
                quarantine_check(f)
            except QuarantineError as e:
                rep.rejected.append({"file": orig, "reason": str(e)})
                continue
            text, pages = _first_text(f)
            kind = kinds.get(orig) or classify(f, text, pages)
            if kind in INTERNAL_KINDS:
                rep.rejected.append({"file": orig, "reason": "internal bank data (policy / CME / exposures) is not "
                                     "part of a public deal pack: upload it under Internal data (role-gated)"})
                continue
            digest = sha256_file(f)
            if digest in have:
                rep.duplicates.append({"file": orig, "same_as": have[digest], "sha256": digest})
                continue
            name = _safe_name(orig)
            i = 1
            while (public / name).exists():
                name = _safe_name(f"{pathlib.Path(orig).stem}_{i}{f.suffix}")
                i += 1
            shutil.copy2(f, public / name)
            url = urls.get(orig)
            entry = {"file": name, "original_name": orig, "kind": kind, "url": url, "sha256": digest,
                     "bytes": f.stat().st_size, "pages": pages, "retrieved_at": when,
                     "source_owner": owner_of(url) if url else "manual download (exchange IPO page)",
                     "hierarchy_rank": HIERARCHY.get(kind, 9), "use": "primary", "imported_by": imported_by,
                     "imported_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "note": ""}
            manifest.append(entry)
            have[digest] = name
            rep.imported.append({k: entry[k] for k in ("file", "original_name", "kind", "sha256", "pages", "url",
                                                       "source_owner", "hierarchy_rank")})
    mpath.write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    rhps = [public / e["file"] for e in manifest if e["kind"] in ("rhp", "rhp_copy")]
    if rhps:
        rep.board, rep.board_evidence = detect_board(rhps[0])
    dy = base / "deal.yaml"
    if not dy.exists():
        cfg = {"deal": {"id": deal.upper().replace("_", "-"), "issuer": issuer or "TO CONFIRM (reviewer)",
                        "board": rep.board or "mainboard", "board_evidence": rep.board_evidence or "no RHP in pack",
                        "as_of": as_of or dt.date.today().isoformat()}}
        dy.write_text("# Created by deal-pack import. as_of is the appraisal date: evidence dated later is excluded.\n"
                      + ("# as_of defaulted to the import date: reviewer to confirm.\n" if not as_of else "")
                      + yaml.safe_dump(cfg, sort_keys=False, allow_unicode=True))
        rep.deal_yaml_created = True
    return rep


def list_packs(root: pathlib.Path = DEALS) -> list[dict[str, Any]]:
    """Every deal folder with its manifest summary (feeds the deal pipeline view)."""
    out = []
    for dy in sorted(root.glob("*/deal.yaml")):
        cfg = (yaml.safe_load(dy.read_text()) or {}).get("deal", {})
        m = dy.parent / "inputs" / "public" / "manifest.json"
        entries = json.loads(m.read_text()) if m.exists() else []
        out.append({"deal": dy.parent.name, "id": cfg.get("id"), "issuer": cfg.get("issuer"),
                    "board": cfg.get("board"), "as_of": str(cfg.get("as_of") or ""),
                    "documents": [{"file": e["file"], "kind": e.get("kind"), "retrieved_at": e.get("retrieved_at"),
                                   "sha256": e.get("sha256")} for e in entries]})
    return out
