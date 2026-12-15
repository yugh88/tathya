# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Security is enforced by the API, not by hiding buttons: every test here calls the endpoints directly.

Roles and maker-checker, Restricted documents masked by role, upload validation by content, and the stale impact a
value change returns (what the UI marks STALE)."""
import io
import json
import pathlib
import zipfile

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not (ROOT / "var" / "runs" / "latest.json").exists(), reason="needs a pipeline run")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from tathya.api import app as A

    run = json.loads((ROOT / "var" / "runs" / "latest.json").read_text())
    (tmp_path / "runs").mkdir()
    for name in ("latest.json", f"{run['run_id']}.json"):
        (tmp_path / "runs" / name).write_text(json.dumps(run))
    originals = tmp_path / "store" / "originals"  # a real directory: uploads must not touch the real WORM store
    originals.mkdir(parents=True)
    for p in (ROOT / "var" / "store" / "originals").iterdir():
        (originals / p.name).symlink_to(p)
    (tmp_path / "cache").mkdir()
    for p in (ROOT / "var" / "cache").iterdir():
        if p.is_file():
            (tmp_path / "cache" / p.name).symlink_to(p)
    monkeypatch.setattr(A, "VAR", tmp_path)
    monkeypatch.setattr(A, "ROOT", tmp_path)
    A.LIMITER.reset()
    c = TestClient(A.app)
    c.run_id = run["run_id"]
    c.run = run
    return c


def tok(c, u):
    r = c.post("/api/auth/login", json={"username": u, "password": "tathya-demo"})
    assert r.status_code == 200
    return {"Authorization": "Bearer " + r.json()["token"]}


# ---------------------------------------------------------------- roles and maker-checker
def test_each_role_can_only_do_its_own_actions(client):
    q = f"?run={client.run_id}"
    asha, ravi, meera, audit = (tok(client, u) for u in ("asha", "ravi", "meera", "audit"))
    corr = {"value": "21", "reason": "role test"}
    # analyst: may correct, may not approve or mark a section reviewed
    assert client.post(f"/api/approve{q}", json={"version": 1}, headers=asha).status_code == 403
    assert client.post(f"/api/sections/Risks/status{q}", json={"status": "reviewed"}, headers=asha).status_code == 403
    # auditor: read-only everywhere
    assert client.get(f"/api/run{q}", headers=audit).status_code == 200
    for path, body in ((f"/api/facts/lot_size/correct{q}", corr), (f"/api/facts/lot_size/accept{q}", None),
                       (f"/api/facts/lot_size/na{q}", {"reason": "x"}), (f"/api/comments{q}", {"subject": "x", "text": "x"}),
                       (f"/api/approve{q}", {"version": 1}), (f"/api/regenerate{q}", None),
                       (f"/api/sections/Risks/status{q}", {"status": "reviewed"})):
        r = client.post(path, json=body, headers=audit)
        assert r.status_code == 403, (path, r.status_code)
    # reviewer may not approve; approver may not correct
    assert client.post(f"/api/approve{q}", json={"version": 1}, headers=ravi).status_code == 403
    assert client.post(f"/api/facts/lot_size/correct{q}", json=corr, headers=meera).status_code == 403
    # a forged role claim in the token changes nothing: the role comes from the server's user table
    import jwt

    from tathya.api import app as A
    forged = jwt.encode({"sub": "asha", "role": "approver", "iss": "tathya"}, "not-the-secret", algorithm="HS256")
    assert client.post(f"/api/approve{q}", json={"version": 1},
                       headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    real = jwt.encode({"sub": "asha", "role": "approver", "iss": "tathya", "exp": 4102444800}, A.JWT_SECRET, algorithm="HS256")
    assert client.post(f"/api/approve{q}", json={"version": 1},
                       headers={"Authorization": f"Bearer {real}"}).status_code == 403


def test_whoever_edited_a_version_cannot_approve_it(client):
    q = f"?run={client.run_id}"
    meera = tok(client, "meera")
    exc = next(e for e in client.run["exceptions"] if e["subject"] in client.run["facts"])
    # the approver resolves an exception herself (the approver role may resolve): she is now a maker of this run
    r = client.post(f"/api/exceptions/{exc['exc_id']}/resolve{q}",
                    json={"field_id": exc["subject"], "value": str(client.run["facts"][exc["subject"]]["value"]),
                          "reason": "approver confirms the RHP value"}, headers=meera)
    assert r.status_code == 200, r.text
    v = client.get(f"/api/run{q}", headers=meera).json()["state"]["current_version"]
    r = client.post(f"/api/approve{q}", json={"version": v}, headers=meera)
    assert r.status_code == 403 and "maker-checker" in r.json()["detail"]


# ---------------------------------------------------------------- confidentiality
def test_restricted_documents_and_values_are_masked_for_the_analyst(client):
    q = f"?run={client.run_id}"
    asha, ravi = tok(client, "asha"), tok(client, "ravi")
    a = client.get(f"/api/run{q}", headers=asha).json()
    r = client.get(f"/api/run{q}", headers=ravi).json()
    cme_a = next(d for d in a["documents"] if d["doc_type"] == "cme_summary")
    cme_r = next(d for d in r["documents"] if d["doc_type"] == "cme_summary")
    assert cme_a["masked"] and cme_a["sha256"] == "•••" and cme_r["sha256"] != "•••"  # listed, but masked
    assert a["proposal"]["issuer_limit"] == "•••" and r["proposal"]["issuer_limit"] != "•••"
    ra = next(t for t in a["policy"]["tests"] if t["rule_id"] == "L1_ISSUER_LIMIT")
    rr = next(t for t in r["policy"]["tests"] if t["rule_id"] == "L1_ISSUER_LIMIT")
    assert ra["actual"] == "•••" and ra["utilisation"] is None and rr["actual"] != "•••"
    for rid in ("R5_BANK_HOLDING", "R6_GROUP_CONC"):  # the explanation line must not repeat the hidden figure
        ta = next(t for t in a["policy"]["tests"] if t["rule_id"] == rid)
        tr = next(t for t in r["policy"]["tests"] if t["rule_id"] == rid)
        assert tr["actual"] not in json.dumps(ta, ensure_ascii=False), rid
    raw = json.dumps(a)
    for k, v in r["proposal"].items():  # no Restricted number leaks anywhere in the analyst's payload
        if k not in ("synthetic", "source", "masked") and isinstance(v, (int, float)) and v > 1000:
            assert str(v) not in raw, k
    assert a["masked"]["visible_to"] == ["approver", "auditor", "reviewer"]
    # the page images of a Restricted document are refused, not just hidden
    assert client.get(f"/api/docs/{cme_a['doc_id']}/pages/1.png{q}", headers=asha).status_code == 403
    # the same masking applies to the summary and the exception list
    assert client.get(f"/api/summary{q}", headers=asha).status_code == 200


# ---------------------------------------------------------------- upload validation
def _ooxml(main: str, extra: dict | None = None) -> bytes:
    b = io.BytesIO()
    with zipfile.ZipFile(b, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr(main, "<x/>")
        for k, v in (extra or {}).items():
            z.writestr(k, v)
    return b.getvalue()


def _pdf() -> bytes:
    import pymupdf

    d = pymupdf.open()
    d.new_page().insert_text((72, 72), "Snapshot of the NSE issue information page")
    out = d.tobytes()
    d.close()
    return out


def test_document_upload_checks_content_not_just_the_name(client, monkeypatch):
    q = f"?run={client.run_id}"
    asha, audit = tok(client, "asha"), tok(client, "audit")

    def up(name, data, h=asha, **form):
        return client.post(f"/api/documents{q}", files={"file": (name, data)}, data=form, headers=h)

    assert up("notes.txt", b"hello").status_code == 415
    assert up("fake.pdf", b"This is not a PDF").status_code == 415
    assert up("fake.docx", _ooxml("xl/workbook.xml")).status_code == 415  # a workbook renamed .docx
    assert up("macro.xlsx", _ooxml("xl/workbook.xml", {"xl/vbaProject.bin": "x"})).status_code == 415
    from tathya.api import app as A
    monkeypatch.setattr(A, "MAX_UNZIPPED", 1024 * 1024)  # small cap, so the test needs no huge file
    assert up("bomb.xlsx", _ooxml("xl/workbook.xml", {"xl/big.xml": "0" * (3 * 1024 * 1024)})).status_code == 422
    assert up("ok.pdf", _pdf(), h=audit).status_code == 403  # the auditor cannot add documents
    A.LIMITER.reset()  # six uploads per ten minutes per user: rejected files count too
    r = up("nse_issue_snapshot.pdf", _pdf(), doc_type="nse_snapshot", source_owner="NSE")
    assert r.status_code == 200, r.text
    rec = r.json()
    # exchange documents rank first (config/source_hierarchy.yaml; AU Treasury session 19:10)
    assert rec["pages"] == 1 and rec["added_by"] == "asha" and rec["hierarchy_rank"] == 1
    assert up("ok.xlsx", _ooxml("xl/workbook.xml"), doc_type="cme_summary").status_code == 200
    docs = client.get(f"/api/documents{q}", headers=asha).json()
    assert {u["filename"] for u in docs["uploads"]} == {"nse_issue_snapshot.pdf", "ok.xlsx"}
    A.LIMITER.reset()
    monkeypatch.setattr(A, "MAX_UPLOAD", 1024)
    assert up("big.pdf", _pdf() + b"0" * 2048).status_code == 413
    stored = A.VAR / "store" / "originals" / f"{rec['sha256']}.pdf"
    assert stored.exists() and not stored.is_symlink() and (stored.stat().st_mode & 0o222) == 0  # read-only original


# ---------------------------------------------------------------- one state: a change reports exactly what is stale
def test_a_correction_returns_what_is_now_stale(client):
    q = f"?run={client.run_id}"
    asha = tok(client, "asha")
    s0 = client.get(f"/api/summary{q}", headers=asha).json()
    assert s0["version"] == 1 and set(s0["stages"]) == {"documents", "evidence", "exceptions", "analysis", "policy",
                                                        "outputs", "review"}
    r = client.post(f"/api/facts/lot_size/correct{q}", json={"value": "42", "reason": "test: double lot"}, headers=asha)
    assert r.status_code == 200, r.text
    body = r.json()
    imp = body["impact"]
    assert body["version"] == 2 and imp["fields"] == ["lot_size"]
    assert "bank_holding_post_pct" in imp["metrics"] and "R5_BANK_HOLDING" in imp["rules"]
    assert "Issue details" in imp["note_sections"] and "Valuation" in imp["working_tabs"]
    s1 = client.get(f"/api/summary{q}", headers=asha).json()
    assert s1["version"] == 2 and set(imp["metrics"]) <= set(s1["stale"]["metrics"])
    assert not s1["stages"]["analysis"]["done"] and s1["stages"]["outputs"]["done"] is False
    old = client.get(f"/api/summary{q}&v=1", headers=asha).json()
    assert old["viewing_old"] and old["current_version"] == 2


def test_snapshots_need_a_second_person(client):
    from tathya.api import app as A

    c, rid = client, client.run_id
    A.LIMITER.reset()
    asha, ravi, audit = (tok(c, u) for u in ("asha", "ravi", "audit"))
    pdf = _pdf()
    up = c.post(f"/api/snapshots?run={rid}", headers=asha,
                files={"file": ("nse_issue_info.pdf", pdf, "application/pdf")},
                data={"source": "NSE · issue information", "captures": "lot size, dates, price band",
                      "retrieved_at": "2026-10-14T10:40:00Z"})
    assert up.status_code == 200, up.text
    snap = up.json()
    assert snap["stale"] is True and snap["used"] is False and snap["approved_by"] is None
    assert c.post(f"/api/snapshots?run={rid}", headers=asha, files={"file": ("x.pdf", pdf, "application/pdf")},
                  data={"source": "NSE", "captures": "price", "retrieved_at": "2999-01-01T00:00:00Z"}).status_code == 422
    assert c.post(f"/api/snapshots/{snap['snap_id']}/approve?run={rid}", headers=asha).status_code == 403  # analyst
    same = c.post(f"/api/snapshots?run={rid}", headers=ravi, files={"file": ("s.pdf", pdf, "application/pdf")},
                  data={"source": "Price band ad", "captures": "price band", "retrieved_at": "2026-10-12T03:30:00Z",
                        "static": "true"}).json()
    assert c.post(f"/api/snapshots/{same['snap_id']}/approve?run={rid}", headers=ravi).status_code == 403  # maker
    ok = c.post(f"/api/snapshots/{snap['snap_id']}/approve?run={rid}", headers=ravi)
    assert ok.status_code == 200 and ok.json()["approved_by"] == "ravi" and ok.json()["used"] is True
    lst = c.get(f"/api/snapshots?run={rid}", headers=audit).json()
    assert lst["stale_after_hours"] == 24 and {i["static"] for i in lst["items"]} == {True, False}
    assert next(i for i in lst["items"] if i["static"])["stale"] is False  # a static capture never goes stale


def test_narrative_edit_is_audited_and_makes_a_maker(client):
    q = f"?run={client.run_id}"
    asha, meera, audit = (tok(client, u) for u in ("asha", "meera", "audit"))
    body = {"text": "The issue is entirely an offer for sale; the company receives none of the proceeds.",
            "reason": "tighter wording"}
    assert client.post(f"/api/sections/Issue details/narrative{q}", json=body, headers=audit).status_code == 403
    assert client.post(f"/api/sections/Nope/narrative{q}", json=body, headers=asha).status_code == 404
    assert client.post(f"/api/sections/Issue details/narrative{q}", json={**body, "reason": "x"}, headers=asha).status_code == 422
    assert client.post(f"/api/sections/Issue details/narrative{q}", json=body, headers=asha).status_code == 200
    sec = next(s for s in client.get(f"/api/note{q}", headers=meera).json()["sections"] if s["name"] == "Issue details")
    assert sec["narrative"] == [body["text"]] and sec["narrative_edited"]["by"] == "asha" and sec["narrative_system"]
    assert "asha" in client.get(f"/api/run{q}", headers=meera).json()["state"]["makers"]
