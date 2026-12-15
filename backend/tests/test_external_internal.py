# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Workstream 3: external + internal data, married (AU Treasury session 14-Dec-2026, 13:11, 19:10–19:51, 22:55).

Deal-pack import (zip safety, classification, checksums, URL and retrieval time), the exchange fetcher (off by default,
robots.txt obeyed), the internal data workbook (validator, versioned store, policy thresholds from the workbook, role
gating) and the source hierarchy (exchange/SEBI first, RHP for its own content, aggregators last; conflicts shown)."""
from __future__ import annotations

import io
import json
import pathlib
import urllib.robotparser
import zipfile
from decimal import Decimal

import pymupdf
import pytest
from openpyxl import load_workbook

from tathya.ingest import dealpack
from tathya.ingest.fetch import ExchangeFetcher, FetchDisabled, FetchRefused
from tathya.internal import store as istore
from tathya.internal.workbook import build, validate
from tathya.policy.engine import PolicyEngine, PolicyInput
from tathya.validate.hierarchy import effective_rank, is_market_field, tier_of

ROOT = pathlib.Path(__file__).resolve().parents[2]


def _pdf(text: str, pages: int = 1) -> bytes:
    d = pymupdf.open()
    for i in range(pages):
        d.new_page().insert_text((72, 72), text if i == 0 else f"page {i + 1}")
    out = d.tobytes()
    d.close()
    return out


# ---------------------------------------------------------------- deal-pack import
def test_pack_from_folder_classifies_checksums_and_records_source(tmp_path):
    src = tmp_path / "pack"
    src.mkdir()
    (src / "RHP.pdf").write_bytes(_pdf("RED HERRING PROSPECTUS\nThe Equity Shares are proposed to be listed on the "
                                       "SME Platform of NSE (NSE EMERGE)", pages=90))
    (src / "anchor.pdf").write_bytes(_pdf("Allocation to Anchor Investors: the anchor investor allocation is as under"))
    (src / "issue_information.pdf").write_bytes(_pdf("Issue Information\nIssue Period 1-Jul to 3-Jul\nPrice Range 90-95"))
    (src / "centres.pdf").write_bytes(_pdf("List of Bidding Centres for the issue"))
    (src / "notes.txt").write_text("not a filing")
    url = "https://www.nseindia.com/api/corporates-ipo?x"
    rep = dealpack.import_pack(src, "demo_sme", urls={"RHP.pdf": url}, as_of="2026-07-01", root=tmp_path / "deals")
    kinds = {x["original_name"]: x["kind"] for x in rep.imported}
    assert kinds == {"RHP.pdf": "rhp", "anchor.pdf": "anchor_filing", "issue_information.pdf": "issue_information",
                     "centres.pdf": "bidding_centres"}
    assert [r["file"] for r in rep.rejected] == ["notes.txt"]
    assert rep.board == "sme" and "EMERGE" in rep.board_evidence.upper()
    man = json.loads((tmp_path / "deals" / "demo_sme" / "inputs" / "public" / "manifest.json").read_text())
    rhp = next(e for e in man if e["original_name"] == "RHP.pdf")
    assert rhp["url"] == url and rhp["source_owner"] == "NSE" and len(rhp["sha256"]) == 64 and rhp["retrieved_at"]
    assert rhp["hierarchy_rank"] == 1
    assert next(e for e in man if e["kind"] == "anchor_filing")["source_owner"].startswith("manual download")
    cfg = (tmp_path / "deals" / "demo_sme" / "deal.yaml").read_text()
    assert "board: sme" in cfg and "as_of: '2026-07-01'" in cfg
    again = dealpack.import_pack(src, "demo_sme", root=tmp_path / "deals")  # same bytes: recorded as duplicates
    assert not again.imported and len(again.duplicates) == 4


def test_pack_refuses_internal_bank_data_and_unsafe_zips(tmp_path):
    src = tmp_path / "p"
    src.mkdir()
    build(src / "internal_data_AU.xlsx", synthetic=True)
    rep = dealpack.import_pack(src, "x_deal", root=tmp_path / "deals")
    assert not rep.imported and "Internal data" in rep.rejected[0]["reason"]
    for name, payload in (("../../evil.pdf", b"%PDF-1.4"), ("/abs.pdf", b"%PDF-1.4")):
        z = tmp_path / "bad.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr(name, payload)
        with pytest.raises(dealpack.PackError, match="unsafe path"):
            dealpack.import_pack(z, "x_deal", root=tmp_path / "deals")
    z = tmp_path / "bomb.zip"
    with zipfile.ZipFile(z, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("big.pdf", b"%PDF-" + b"0" * 5_000_000)
    with pytest.raises(dealpack.PackError, match="compression ratio"):
        dealpack.import_pack(z, "x_deal", root=tmp_path / "deals")
    with pytest.raises(dealpack.PackError, match="deal name"):
        dealpack.import_pack(src, "../etc", root=tmp_path / "deals")


def test_pack_from_zip_flattens_and_skips_mac_metadata(tmp_path):
    z = tmp_path / "pack.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("Tonbo/RHP.pdf", _pdf("RED HERRING PROSPECTUS", pages=85))
        zf.writestr("__MACOSX/Tonbo/._RHP.pdf", b"junk")
        zf.writestr("Tonbo/price_band_ad.pdf", _pdf("Price band advertisement: price band of 665 to 700"))
    rep = dealpack.import_pack(z, "zip_deal", root=tmp_path / "deals")
    assert sorted(x["kind"] for x in rep.imported) == ["price_band_ad", "rhp"] and rep.board == "mainboard"


# ---------------------------------------------------------------- exchange fetcher: off by default
def _robots(lines: str):
    rp = urllib.robotparser.RobotFileParser()
    rp.parse(lines.splitlines())
    return rp


def test_fetcher_is_off_unless_config_and_env_both_enable_it(monkeypatch, tmp_path):
    monkeypatch.delenv("TATHYA_EXCHANGE_FETCH", raising=False)
    f = ExchangeFetcher({"exchange_auto": True})
    with pytest.raises(FetchDisabled):
        f.check("https://www.bseindia.com/x.pdf")
    monkeypatch.setenv("TATHYA_EXCHANGE_FETCH", "on")
    with pytest.raises(FetchDisabled):
        ExchangeFetcher({"exchange_auto": False}).check("https://www.bseindia.com/x.pdf")
    import yaml
    assert yaml.safe_load((ROOT / "config" / "tathya.yaml").read_text())["fetch"]["exchange_auto"] is False


def test_fetcher_obeys_robots_hosts_and_https(monkeypatch, tmp_path):
    monkeypatch.setenv("TATHYA_EXCHANGE_FETCH", "on")
    got = []
    f = ExchangeFetcher({"exchange_auto": True, "min_interval_s": 0},
                        robots_loader=lambda h: _robots("User-agent: *\nDisallow: /private/\n"),
                        opener=lambda u: got.append(u) or b"%PDF-1.4 ok")
    with pytest.raises(FetchRefused, match="robots"):
        f.check("https://www.bseindia.com/private/a.pdf")
    with pytest.raises(FetchRefused, match="allow_hosts"):
        f.check("https://www.nseindia.com/a.pdf")  # NSE terms prohibit automated access: not allowed by default
    with pytest.raises(FetchRefused, match="HTTPS"):
        f.check("http://www.bseindia.com/a.pdf")
    out = f.fetch("https://www.bseindia.com/public/a.pdf", tmp_path / "a.pdf")
    assert out.read_bytes().startswith(b"%PDF") and got == ["https://www.bseindia.com/public/a.pdf"]

    def broken(host):
        raise OSError("unreachable")
    with pytest.raises(FetchRefused, match="robots.txt"):
        ExchangeFetcher({"exchange_auto": True}, robots_loader=broken).check("https://www.bseindia.com/a.pdf")


# ---------------------------------------------------------------- internal data workbook
def test_validator_catches_structure_type_and_sense_errors(tmp_path):
    p = build(tmp_path / "ok.xlsx", synthetic=True)
    rep, data = validate(p)
    assert rep.ok and data.synthetic and data.version.startswith("SYNTHETIC")
    assert data.limits["min_mcap_inr"].threshold == Decimal("20000000000")
    wb = load_workbook(p)
    wb["Meta"]["B6"] = "Public"                    # confidentiality
    wb["Policy_Limits"]["C3"] = "two thousand"     # threshold not a number
    wb["Exposures"]["D2"] = -5                     # negative exposure
    wb["Exposures"].merge_cells("E5:F5")           # merged cells
    bad = tmp_path / "bad.xlsx"
    wb.save(bad)
    rep, data = validate(bad)
    text = " | ".join(rep.errors)
    assert data is None
    for frag in ("never Public", "not a number", "negative", "merged cells"):
        assert frag in text, frag
    del wb["CME_Position"]
    wb.save(bad)
    assert any("CME_Position" in e for e in validate(bad)[0].errors)


def test_store_versions_and_resolution_order(tmp_path, monkeypatch):
    monkeypatch.setenv("TATHYA_INTERNAL_STORE", str(tmp_path / "store"))
    data, origin = istore.resolve({})
    assert origin["origin"] == "synthetic sample" and data.synthetic
    p = build(tmp_path / "au.xlsx", synthetic=False)
    rep, _ = validate(p)
    assert not rep.ok  # the blank template must be filled before it is accepted
    wb = load_workbook(p)
    wb["Meta"]["B4"], wb["Meta"]["B5"], wb["Meta"]["B8"] = "AU-2026-12-v1", "2026-12-01", "AU board policy extract"
    wb["CME_Position"]["C2"], wb["CME_Position"]["D2"] = 16_000_000_000, 9_000_000_000
    wb["CME_Position"]["C3"], wb["CME_Position"]["D3"] = 3_000_000_000, 1_000_000_000
    wb.save(p)
    e = istore.add_version(p, "ravi", "reviewer")
    assert e["current"] and e["data_version"] == "AU-2026-12-v1" and not e["synthetic"]
    data, origin = istore.resolve({})
    assert origin["origin"] == "uploaded" and data.cme["cme_aggregate"][0] == Decimal("16000000000")
    stored = tmp_path / "store" / e["file"]
    assert not (stored.stat().st_mode & 0o222)  # read-only copy


def test_workbook_limits_replace_policy_thresholds_with_their_clause():
    yaml_path = ROOT / "policies" / "ipo_equity_v0_placeholder.yaml"
    eng = PolicyEngine(yaml_path, limits={"R2_MCAP": {"threshold": "25000000000", "clause_ref": "Policy §4.2(a)",
                                                       "source": "internal data AU-v1"}})
    res = eng.evaluate({"mcap_post_issue_lower": PolicyInput(Decimal("24000000000"))})
    t = next(x for x in res.tests if x.rule_id == "R2_MCAP")
    assert t.status.value == "FAIL" and "2,500.00" in t.threshold and t.policy_clause == "Policy §4.2(a) [internal data AU-v1]"
    assert res.blocked  # the placeholder policy version still blocks any automated conclusion


def test_internal_data_endpoints_are_role_gated_and_audited(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from tathya.api import app as A
    monkeypatch.setattr(A, "VAR", tmp_path)
    monkeypatch.setenv("TATHYA_INTERNAL_STORE", str(tmp_path / "internal"))
    A.LIMITER.reset()
    c = TestClient(A.app)

    def tok(u):
        return {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": u, "password": "tathya-demo"}
                                                    ).json()["token"]}
    asha, ravi, audit = tok("asha"), tok("ravi"), tok("audit")
    assert c.get("/api/internal", headers=asha).status_code == 403            # analyst: not Restricted
    r = c.get("/api/internal", headers=audit)
    assert r.status_code == 200 and r.json()["current"]["synthetic"] and r.json()["never_sent_to_models"]
    buf = io.BytesIO()
    build(tmp_path / "s.xlsx", synthetic=True)
    files = {"file": ("internal.xlsx", (tmp_path / "s.xlsx").read_bytes())}
    assert c.post("/api/internal", files=files, headers=audit).status_code == 403  # auditor reads only
    r = c.post("/api/internal", files=files, headers=ravi)
    assert r.status_code == 200 and r.json()["current"], r.text
    bad = {"file": ("internal.xlsx", (ROOT / "templates" / "internal_data_template.xlsx").read_bytes())}
    r = c.post("/api/internal", files=bad, headers=ravi)
    assert r.status_code == 422 and "data_version" in r.json()["detail"]
    assert c.get("/api/internal/template", headers=asha).status_code == 200
    acts = [json.loads(x)["action"] for x in (tmp_path / "audit" / "audit.jsonl").read_text().splitlines()]
    assert {"internal_data_viewed", "internal_data_upload"} <= set(acts)
    del buf


def test_dealpack_endpoint_imports_and_lists(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from tathya.api import app as A
    monkeypatch.setattr(A, "VAR", tmp_path)
    A.LIMITER.reset()
    c = TestClient(A.app)
    h = {"Authorization": "Bearer " + c.post("/api/auth/login", json={"username": "asha", "password": "tathya-demo"}
                                             ).json()["token"]}
    files = [("files", ("RHP.pdf", _pdf("RED HERRING PROSPECTUS", pages=82))),
             ("files", ("anchor.pdf", _pdf("Anchor investor allocation")))]
    r = c.post("/api/dealpacks", files=files, data={"deal": "api_deal", "urls": json.dumps(
        {"RHP.pdf": "https://www.sebi.gov.in/x.pdf"})}, headers=h)
    assert r.status_code == 200, r.text
    assert {x["kind"] for x in r.json()["imported"]} == {"rhp", "anchor_filing"}
    lst = c.get("/api/dealpacks", headers=h).json()
    assert lst[0]["deal"] == "api_deal" and len(lst[0]["documents"]) == 2
    assert c.post("/api/dealpacks", files=files, data={"deal": "Bad Name"}, headers=h).status_code == 422


# ---------------------------------------------------------------- source hierarchy
def test_hierarchy_tiers_follow_the_meeting():
    assert is_market_field("price_band_high") and is_market_field("anchor_row_03") and not is_market_field("pat@FY2026")
    assert effective_rank("exchange_notice", None, "price_band_high").rank == 1
    assert effective_rank("rhp", None, "price_band_high").rank == 2          # behind the exchange for issue fields
    assert effective_rank("rhp", None, "revenue_ops@FY2026").rank == 1       # authoritative for its own content
    assert effective_rank("rhp", "https://www.chittorgarh.com/x.pdf", "pat@FY2026").rank == 8  # aggregator copy
    assert tier_of("public_snapshot")["id"] == "aggregator"


def test_synthetic_edge_cases_including_hierarchy_all_pass():
    from tathya.eval.synthetic import main
    out = main()
    assert out["passed"] == out["n"], [r for r in out["rows"] if not r["ok"]]
