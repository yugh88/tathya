"""Reviewer API: auth, roles, maker-checker, page images, path traversal, upload quarantine."""
import pathlib
import shutil

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not (ROOT / "var" / "runs" / "latest.json").exists(), reason="needs a pipeline run")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from tathya.api import app as A

    (tmp_path / "runs").mkdir()
    shutil.copy(ROOT / "var" / "runs" / "latest.json", tmp_path / "runs" / "latest.json")
    (tmp_path / "store").mkdir()
    (tmp_path / "store" / "originals").symlink_to(ROOT / "var" / "store" / "originals")
    monkeypatch.setattr(A, "VAR", tmp_path)
    monkeypatch.setattr(A, "ROOT", tmp_path)  # uploads land in the scratch dir
    return TestClient(A.app)


def tok(c, u):
    r = c.post("/api/auth/login", json={"username": u, "password": "tathya-demo"})
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["token"]}


def test_auth_required_and_bad_password(client):
    assert client.get("/api/run").status_code == 401
    assert client.post("/api/auth/login", json={"username": "asha", "password": "wrong"}).status_code == 401
    assert client.get("/api/run", headers={"Authorization": "Bearer forged.token.here"}).status_code == 401


def test_review_flow_with_roles_and_maker_checker(client):
    a, r, m, au = (tok(client, u) for u in ("asha", "ravi", "meera", "audit"))
    assert client.post("/api/facts/lot_size/correct", json={"value": "21", "reason": ""}, headers=a).status_code == 422
    assert client.post("/api/facts/lot_size/correct", json={"value": "21", "reason": "x"}, headers=au).status_code == 403
    ok = client.post("/api/facts/lot_size/correct", json={"value": "21", "reason": "checked vs price band ad"}, headers=a)
    assert ok.status_code == 200 and ok.json()["version"] == 2
    run = client.get("/api/run", headers=r).json()
    assert run["facts"]["lot_size"]["review"]["kind"] == "correct" and run["facts"]["lot_size"]["original_value"] is not None
    assert client.post("/api/sections/Valuation/status", json={"status": "reviewed"}, headers=r).status_code == 200
    assert client.post("/api/approve", json={"reason": ""}, headers=r).status_code == 403  # reviewer cannot approve
    ap = client.post("/api/approve", json={"reason": "draft fit for IC"}, headers=m)
    assert ap.status_code == 200 and "BLOCKED" in ap.json()["reason"]
    audit = client.get("/api/audit", headers=au).json()
    assert audit["intact"] and audit["items"][0]["action"] == "review:approve"
    assert client.get("/api/deals", headers=au).json()[0]["status"].startswith("Approved")


def test_page_image_and_traversal(client):
    a = tok(client, "asha")
    run = client.get("/api/run", headers=a).json()
    rhp = next(d for d in run["documents"] if d["doc_type"] == "rhp")
    png = client.get(f"/api/docs/{rhp['doc_id']}/pages/94.png", headers=a)
    assert png.status_code == 200 and png.content[:8] == b"\x89PNG\r\n\x1a\n"
    meta = client.get(f"/api/docs/{rhp['doc_id']}/pages/94", headers=a).json()
    assert meta["width"] > 0
    assert client.get("/api/outputs/..%2F..%2Fruns%2Flatest.json", headers=a).status_code == 404
    assert client.get(f"/api/docs/{rhp['doc_id']}/pages/9999.png", headers=a).status_code == 404


def test_upload_quarantine(client):
    a = tok(client, "asha")
    bad = b"%PDF-1.4\n1 0 obj << /Type /Action /S /JavaScript /JS (app.alert(1)) >> endobj\n%%EOF"
    r = client.post("/api/ingest", headers=a, files={"file": ("evil.pdf", bad, "application/pdf")},
                    data={"owner": "test", "confidentiality": "Public"})
    assert r.status_code == 422 and "active content" in r.json()["detail"]
    r = client.post("/api/ingest", headers=a, files={"file": ("x.exe", b"MZ", "application/octet-stream")},
                    data={"owner": "test", "confidentiality": "Internal"})
    assert r.status_code == 422
    au = tok(client, "audit")
    assert client.post("/api/ingest", headers=au, files={"file": ("a.pdf", b"%PDF", "application/pdf")},
                       data={"owner": "t", "confidentiality": "Public"}).status_code == 403
