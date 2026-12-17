# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Reviewer API: auth, roles and maker-checker enforced in the API (not only in the UI), one run state with versions,
STALE and stamped outputs, model suggestions queued, upload validation, rate limits, safe errors."""
import json
import pathlib
import time

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[2]
pytestmark = pytest.mark.skipif(not (ROOT / "var" / "runs" / "latest.json").exists(), reason="needs a pipeline run")


@pytest.fixture()
def client(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from tathya.api import app as A

    run = json.loads((ROOT / "var" / "runs" / "latest.json").read_text())
    run["facts"]["registrar"].update(value=None, source=None, validation_status="not_found")  # a NOT FOUND the model covers
    (tmp_path / "runs").mkdir()
    for name in ("latest.json", f"{run['run_id']}.json"):
        (tmp_path / "runs" / name).write_text(json.dumps(run))
    (tmp_path / "store").mkdir()
    (tmp_path / "store" / "originals").symlink_to(ROOT / "var" / "store" / "originals")
    (tmp_path / "cache").mkdir()  # reuse parsed pages, but write new ones into the scratch dir
    for p in (ROOT / "var" / "cache").iterdir():
        (tmp_path / "cache" / p.name).symlink_to(p)
    monkeypatch.setattr(A, "VAR", tmp_path)
    monkeypatch.setattr(A, "ROOT", tmp_path)
    A.LIMITER.reset()
    A.JOBS.clear()
    c = TestClient(A.app)
    c.run_id = run["run_id"]
    return c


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
    q = f"?run={client.run_id}"
    assert client.post(f"/api/facts/lot_size/correct{q}", json={"value": "21", "reason": ""}, headers=a).status_code == 422
    assert client.post(f"/api/facts/lot_size/correct{q}", json={"value": "21", "reason": "x"}, headers=au).status_code == 403
    ok = client.post(f"/api/facts/lot_size/correct{q}", json={"value": "21", "reason": "checked vs price band ad"}, headers=a)
    assert ok.status_code == 200 and ok.json()["version"] == 2 and ok.json()["run_version"] == 2
    run = client.get(f"/api/run{q}", headers=r).json()
    assert run["facts"]["lot_size"]["review"]["kind"] == "correct" and run["facts"]["lot_size"]["original_value"] is not None
    assert client.post(f"/api/sections/Valuation/status{q}", json={"status": "reviewed"}, headers=r).status_code == 200
    assert client.post(f"/api/approve{q}", json={"reason": ""}, headers=r).status_code == 403  # reviewer cannot approve
    ap = client.post(f"/api/approve{q}", json={"reason": "draft fit for IC", "version": 2}, headers=m)
    assert ap.status_code == 200 and "BLOCKED" in ap.json()["reason"] and ap.json()["run_version"] == 2
    audit = client.get("/api/audit", headers=au).json()
    assert audit["intact"] and audit["items"][0]["action"] == "review:approve"
    assert client.get("/api/deals", headers=au).json()[0]["status"].startswith("Approved")


def test_maker_checker_enforced_in_the_api(client):
    """An analyst cannot approve their own correction even by calling the endpoint directly: not with their own
    token, not with a token whose 'role' claim says approver, and an approver who touched the run cannot approve it."""
    import jwt

    from tathya.api import app as A

    a, r, m = (tok(client, u) for u in ("asha", "ravi", "meera"))
    q = f"?run={client.run_id}"
    assert client.post(f"/api/facts/lot_size/correct{q}", json={"value": "22", "reason": "test correction"},
                       headers=a).status_code == 200
    assert client.post(f"/api/approve{q}", json={"reason": "self", "version": 2}, headers=a).status_code == 403
    forged = jwt.encode({"sub": "asha", "role": "approver", "exp": int(time.time()) + 600}, A.JWT_SECRET, algorithm="HS256")
    assert client.post(f"/api/approve{q}", json={"version": 2}, headers={"Authorization": f"Bearer {forged}"}).status_code == 403
    other = jwt.encode({"sub": "meera", "exp": int(time.time()) + 600}, "not-the-server-secret", algorithm="HS256")
    assert client.post(f"/api/approve{q}", json={"version": 2}, headers={"Authorization": f"Bearer {other}"}).status_code == 401
    exc = next(e for e in client.get(f"/api/run{q}", headers=m).json()["exceptions"] if e["type"] == "stale_market_data")
    assert client.post(f"/api/exceptions/{exc['exc_id']}/resolve{q}", headers=m,
                       json={"field_id": exc["subject"], "value": "1", "reason": "approver resolving"}).status_code == 200
    res = client.post(f"/api/approve{q}", json={"version": 3}, headers=m)
    assert res.status_code == 403 and "maker-checker" in res.json()["detail"]
    for path in ("/api/facts/lot_size/accept", "/api/regenerate"):  # read-only auditor
        assert client.post(path + q, headers=tok(client, "audit")).status_code == 403


def test_approval_is_bound_to_the_version_seen(client):
    a, m = tok(client, "asha"), tok(client, "meera")
    q = f"?run={client.run_id}"
    client.post(f"/api/facts/lot_size/correct{q}", json={"value": "22", "reason": "a correction"}, headers=a)
    stale = client.post(f"/api/approve{q}", json={"version": 1}, headers=m)
    assert stale.status_code == 409 and "current version is 2" in stale.json()["detail"]
    assert client.get(f"/api/run{q}", headers=m).json()["state"]["approval"] is None
    assert client.post(f"/api/approve{q}", json={"version": 2}, headers=m).status_code == 200
    st = client.get(f"/api/run{q}", headers=m).json()["state"]
    assert st["approval"]["by"] == "meera" and st["approval"]["version"] == 2
    client.post(f"/api/facts/lot_size/correct{q}", json={"value": "21", "reason": "back again"}, headers=a)
    assert client.get(f"/api/run{q}", headers=m).json()["state"]["approval"] is None  # v3 is not approved


def test_versions_stale_and_stamped_outputs(client):
    a = tok(client, "asha")
    q = f"?run={client.run_id}"
    v1 = client.get(f"/api/run{q}", headers=a).json()
    assert v1["state"]["version"] == 1 and not v1["state"]["stale"]["calculations"]
    lot = v1["facts"]["lot_size"]["value"]
    assert client.post(f"/api/facts/lot_size/correct{q}", json={"value": "42", "reason": "test: double lot"},
                       headers=a).status_code == 200
    v2 = client.get(f"/api/run{q}", headers=a).json()
    st = v2["state"]
    assert st["version"] == 2 and st["stale"]["calculations"] and st["stale"]["policy"] and st["stale"]["outputs"]
    assert "lot_size" in st["stale"]["changed_fields"] and "bank_holding_post_pct" in st["stale"]["metrics"]
    assert "R5_BANK_HOLDING" in st["stale"]["rules"] and "R1_RATING" not in st["stale"]["rules"]
    old = client.get(f"/api/run{q}&v=1", headers=a).json()  # an older version is still readable, and says so
    assert old["state"]["viewing_old"] and old["facts"]["lot_size"]["value"] == lot
    assert client.get(f"/api/run{q}&v=9", headers=a).status_code == 404
    rv = tok(client, "ravi")  # bank_shares comes from the bank's own bid (Restricted): read it as a reviewer
    before = {m["metric_id"]: m["result"] for m in client.get(f"/api/run{q}", headers=rv).json()["metrics"]}
    reg = client.post(f"/api/regenerate{q}", headers=a)
    assert reg.status_code == 200 and reg.json()["version"] == 2
    v2b = client.get(f"/api/run{q}", headers=a).json()
    assert not any(v2b["state"]["stale"][k] for k in ("calculations", "policy", "outputs"))
    after = {m["metric_id"]: m["result"] for m in client.get(f"/api/run{q}", headers=rv).json()["metrics"]}
    assert after["bank_shares"] != before["bank_shares"]  # recomputed from the corrected lot size, by the engine
    man = client.get(f"/api/outputs{q}", headers=a).json()
    assert man["run_id"] == client.run_id and man["version"] == 2 and man["files"]
    from docx import Document

    from tathya.api import app as A

    note = next(f["name"] for f in man["files"] if f["name"].endswith(".docx"))
    doc = Document(str(A.VAR / "outputs" / client.run_id / "v2" / note))
    text = "\n".join(p.text for p in doc.paragraphs) + doc.sections[0].footer.paragraphs[0].text
    assert f"Run {client.run_id} · version 2 · not approved" in text
    assert doc.core_properties.author == "Yugh Juneja" and "github.com/yugh88/tathya" in doc.core_properties.comments
    from openpyxl import load_workbook

    for x in (f["name"] for f in man["files"] if f["name"].endswith(".xlsx")):  # Working, exception report, audit trail
        props = load_workbook(A.VAR / "outputs" / client.run_id / "v2" / x, read_only=True).properties
        assert props.creator == "Yugh Juneja" and "github.com/yugh88/tathya" in props.description, x
    assert client.get(f"/api/outputs/{note}{q}", headers=a).status_code == 200


def test_find_with_the_model_queues_never_applies(client, monkeypatch):
    from tathya.api import app as A

    a = tok(client, "asha")
    q = f"?run={client.run_id}"
    assert client.post(f"/api/facts/registrar/find{q}", headers=a).status_code == 503  # model path off: nothing sent
    assert client.post(f"/api/facts/lot_size/find{q}", headers=a).status_code in (409, 503)
    calls = []

    class Fake:
        enabled, provider, model, tag = True, "fake", "fake-1", "llm:fake/fake-1@test"

        def extract_json(self, records, prompt):
            assert all(r.confidentiality.value == "Public" for r in records)
            calls.append(prompt)
            return {"registrar": {"value": "KFin Technologies Limited", "quote": "KFin Technologies Limited", "page": 3}}

    monkeypatch.setattr(A, "_gateway", lambda: Fake())
    assert client.post(f"/api/facts/registrar/find{q}", headers=tok(client, "audit")).status_code == 403
    r = client.post(f"/api/facts/registrar/find{q}", headers=a)
    assert r.status_code == 200 and len(calls) == 1
    sug = r.json()["suggestion"]
    assert sug["value"] == "KFin Technologies Limited" and sug["status"] in ("MANUAL REVIEW", "NOT FOUND")
    run = client.get(f"/api/run{q}", headers=a).json()
    assert run["facts"]["registrar"]["value"] is None and run["state"]["version"] == 1  # queued, not applied
    assert run["facts"]["registrar"]["suggestion"]["model"] == "fake-1"


def test_upload_validation(client, monkeypatch):
    import pymupdf

    from tathya.api import app as A

    a = tok(client, "asha")

    def up(name, data, **form):
        return client.post("/api/analyses", headers=a, files={"file": (name, data, "application/pdf")},
                           data={"board": "mainboard", **form})

    assert up("x.exe", b"MZ").status_code == 415
    assert up("fake.pdf", b"<html>not a pdf</html>").status_code == 415
    evil = b"%PDF-1.4\n1 0 obj << /Type /Action /S /JavaScript /JS (app.alert(1)) >> endobj\n%%EOF"
    r = up("evil.pdf", evil)
    assert r.status_code == 422 and "active content" in r.json()["detail"]
    assert up("rhp.pdf", b"%PDF-1.4", board="nasdaq").status_code == 422
    d = pymupdf.open()
    for _ in range(3):
        d.new_page().insert_text((72, 72), "RED HERRING PROSPECTUS")
    pdf = d.tobytes()
    monkeypatch.setattr(A, "MAX_PAGES", 2)
    r = up("long.pdf", pdf)
    assert r.status_code == 422 and "too many pages" in r.json()["detail"]
    monkeypatch.setattr(A, "MAX_UPLOAD", 100)
    assert up("big.pdf", pdf).status_code == 413
    assert not list((A.VAR / "analyses").glob("*/inputs/*/*.pdf")) if (A.VAR / "analyses").exists() else True
    assert client.post("/api/analyses", headers=tok(client, "meera"), files={"file": ("a.pdf", pdf, "application/pdf")},
                       data={"board": "sme"}).status_code == 403


def test_analyse_a_new_rhp_runs_in_stages(client):
    import pymupdf

    a = tok(client, "asha")
    d = pymupdf.open()
    for t in ("RED HERRING PROSPECTUS\nSAMPLE LIMITED", "TABLE OF CONTENTS", "RISK FACTORS"):
        d.new_page().insert_text((72, 72), t)
    r = client.post("/api/analyses", headers=a, files={"file": ("sample_rhp.pdf", d.tobytes(), "application/pdf")},
                    data={"board": "sme", "as_of": "2026-12-01"})
    assert r.status_code == 200, r.text
    job = r.json()
    for _ in range(300):
        job = client.get(f"/api/analyses/{job['id']}", headers=a).json()
        if job["status"] != "running":
            break
        time.sleep(0.1)
    assert job["status"] == "done", job
    started = [s["stage"] for s in job["stages"] if s["started_s"] is not None]
    assert started[:4] == ["register", "parse", "locate", "extract"] and started[-1] == "draft"
    assert all(s["ended_s"] >= s["started_s"] for s in job["stages"] if s["started_s"] is not None)
    outs = client.get(f"/api/outputs?run={job['run_id']}", headers=a).json()
    assert outs["version"] == 1 and any(f["name"].startswith("IC_Note") for f in outs["files"])  # v1 draft built
    assert job["coverage"]["fields"] == job["coverage"]["found"] + job["coverage"]["not_found"]
    assert job["parse_cached"] is False  # a fresh PDF: its time is a cold parse
    runs = client.get("/api/runs", headers=a).json()
    assert any(w["run_id"] == job["run_id"] and w["board"] == "sme" for w in runs)
    assert client.get("/api/run", headers=a).json()["run_id"] == client.run_id  # the reference deal is untouched


def test_rate_limits_and_safe_errors(client):
    for _ in range(5):
        assert client.post("/api/auth/login", json={"username": "ravi", "password": "wrong"}).status_code == 401
    locked = client.post("/api/auth/login", json={"username": "ravi", "password": "tathya-demo"})
    assert locked.status_code == 429 and "Retry-After" in locked.headers
    a = tok(client, "asha")
    codes = [client.post("/api/analyses", headers=a, files={"file": ("x.txt", b"x", "text/plain")}).status_code
             for _ in range(7)]
    assert codes[:6] == [415] * 6 and codes[6] == 429
    bad = client.post(f"/api/facts/lot_size/correct?run={client.run_id}", headers=a,
                      json={"value": ["SECRET-PAYLOAD-123"], "reason": 5})
    assert bad.status_code == 422 and "SECRET-PAYLOAD-123" not in bad.text and "value" in bad.json()["detail"]
    assert client.get("/api/run?run=../../etc/passwd", headers=a).status_code == 422
    assert client.get("/api/run?run=RUN-20000101T000000Z", headers=a).status_code == 404


def test_page_image_and_traversal(client):
    a = tok(client, "asha")
    run = client.get("/api/run", headers=a).json()
    rhp = next(d for d in run["documents"] if d["doc_type"] == "rhp")
    png = client.get(f"/api/docs/{rhp['doc_id']}/pages/94.png?run={client.run_id}", headers=a)
    assert png.status_code == 200 and png.content[:8] == b"\x89PNG\r\n\x1a\n"
    meta = client.get(f"/api/docs/{rhp['doc_id']}/pages/94", headers=a).json()
    assert meta["width"] > 0
    assert client.get("/api/outputs/..%2F..%2Fruns%2Flatest.json", headers=a).status_code == 404
    assert client.get(f"/api/docs/{rhp['doc_id']}/pages/9999.png", headers=a).status_code == 404
    f = run["facts"]["post_offer_shares"]  # grouped by the RHP chapter its cited page falls in
    assert f["rhp_section"] == "Capital structure"
    row = next(x for x in run["facts"].values() if x["group"] == "anchor_table" and x.get("source"))
    assert row["rhp_section"] == "Anchor allocation (exchange filing)"


def test_health_is_public_and_carries_no_run_data(client):
    r = client.get("/health")
    assert r.status_code == 200
    h = r.json()
    assert h["ok"] and h["checks"] == {"reference_run": True, "audit_chain": True, "storage_writable": True}
    assert not {"run_id", "issuer", "facts", "user"} & set(h)
    assert client.get("/api/health").json()["ok"]


def test_outputs_go_to_private_s3_and_download_by_presigned_link(client, monkeypatch):
    from tathya import storage

    class FakeS3:
        def __init__(self):
            self.put, self.signed = [], []

        def upload_file(self, path, bucket, key, ExtraArgs=None):  # noqa: N803 - boto3's spelling
            assert ExtraArgs == {"ServerSideEncryption": "AES256"}
            self.put.append((bucket, key))

        def generate_presigned_url(self, op, ExpiresIn, Params):  # noqa: N803
            self.signed.append((op, ExpiresIn, Params))
            return f"https://s3.example/{Params['Key']}?X-Amz-Signature=abc"

    a, m = tok(client, "asha"), tok(client, "meera")
    assert client.get(f"/api/outputs/x.docx/link?run={client.run_id}", headers=a).status_code == 404  # S3 off: 404
    fake = FakeS3()
    monkeypatch.setattr(storage, "_client", fake)
    monkeypatch.setenv("TATHYA_S3_BUCKET", "tathya-test-bucket")
    r = client.post(f"/api/regenerate?run={client.run_id}", headers=m)
    assert r.status_code == 200, r.text
    names = [f["name"] for f in r.json()["files"]]
    assert {k for _, k in fake.put} == {f"outputs/{client.run_id}/v1/{n}" for n in names}
    link = client.get(f"/api/outputs/{names[0]}/link?run={client.run_id}", headers=a).json()
    assert link["url"].startswith("https://s3.example/outputs/") and link["expires_in"] == storage.PRESIGN_SECONDS
    op, exp, params = fake.signed[-1]
    assert op == "get_object" and exp == storage.PRESIGN_SECONDS and params["Bucket"] == "tathya-test-bucket"
    assert params["ResponseContentDisposition"] == f'attachment; filename="{names[0]}"'
    assert client.get(f"/api/outputs/../../etc/passwd/link?run={client.run_id}", headers=a).status_code == 404
    assert client.get(f"/api/outputs/{names[0]}/link?run={client.run_id}").status_code == 401


def test_health_names_the_owner(client):
    for path in ("/api/health", "/health"):
        h = client.get(path).json()
        assert h["owner"] == "Yugh Juneja" and h["source"] == "https://github.com/yugh88/tathya"
        assert h["copyright"].startswith("TATHYA (c) 2026 Yugh Juneja")


def test_ask_tathya_answers_from_records_only_and_is_audited(client, monkeypatch):
    from tathya.api import app as A

    a, q = tok(client, "asha"), f"?run={client.run_id}"
    assert client.post(f"/api/ask{q}", headers=a, json={"question": "What is the lot size?"}).status_code == 503
    seen = []

    class Fake:
        enabled, provider, model = True, "local", "fake-ask"

        def __init__(self, reply):
            self.reply = reply

        def complete_json(self, system, prompt, docs, max_tokens=None):
            assert all(d.confidentiality.value == "Public" for d in docs)  # never a Restricted document
            seen.append(prompt)
            return self.reply

    run = client.get(f"/api/run{q}", headers=a).json()
    fid = next(k for k, f in run["facts"].items() if f.get("validation_status") == "verified" and f.get("raw_text"))
    f = run["facts"][fid]
    good = {"answer": f"{f['field_name']}: {f['raw_text']}.", "citations": [fid]}
    monkeypatch.setattr(A, "_gateway", lambda: Fake(good))
    r = client.post(f"/api/ask{q}", headers=a, json={"question": f"What is the {f['field_name']}?"})
    assert r.status_code == 200 and r.json()["citations"][0]["id"] == fid, r.json()
    assert "•••" not in seen[-1] and "cme" not in seen[-1].lower()  # masked or Restricted values are never sent
    monkeypatch.setattr(A, "_gateway", lambda: Fake({"answer": "It grew 37.25%.", "citations": [fid]}))
    r = client.post(f"/api/ask{q}", headers=a, json={"question": f"growth of {f['field_name']}"}).json()
    assert r["refusal"] == "unverified" and r["answer"] is None  # a number the records do not hold: withheld
    assert client.post(f"/api/ask{q}", headers=a, json={"question": "x" * 501}).status_code == 422
    aud = client.get(f"/api/audit{q}", headers=tok(client, "audit")).json()
    events = [e for e in aud["items"] if e["action"] == "ask_tathya"]  # newest first
    assert aud["intact"] and len(events) == 2 and events[0]["after"]["refusal"] == "unverified"


def test_clock_and_pipeline_views(client):
    a, q = tok(client, "asha"), f"?run={client.run_id}"
    c = client.get(f"/api/clock{q}", headers=a).json()
    assert c["state"] == "running" and c["machine_seconds"] > 0 and {s["stage"] for s in c["human_stages"]} == {
        "evidence", "exceptions", "analysis", "review"}
    p = client.get("/api/pipeline", headers=tok(client, "audit")).json()
    d = next(x for x in p["deals"] if x["run_id"] == client.run_id)
    assert d["stage"] in p["stages"] and d["clock"]["state"] == "running"


def test_batch_analyses_queue_behind_the_worker_limit(client, monkeypatch):
    import threading

    from tathya.api import app as A

    gate = threading.Event()
    started = []

    def slow(job, inputs, cfg):
        started.append(job["id"])
        gate.wait(5)
        job["status"] = "done"

    monkeypatch.setattr(A, "ANALYSIS_SLOTS", threading.BoundedSemaphore(1))
    monkeypatch.setattr(A, "_analyse_now", slow)
    jobs = [{"id": f"J{i}", "created": "2026-12-17T09:00:00+00:00", "status": "running"} for i in range(2)]
    monkeypatch.setattr(A, "_save_job", lambda job: None)
    ts = [threading.Thread(target=A._analyse, args=(j, None, {})) for j in jobs]
    for t in ts:
        t.start()
    for _ in range(100):
        if started and any(j["status"] == "queued" for j in jobs):
            break
        threading.Event().wait(0.02)
    assert len(started) == 1 and sum(j["status"] == "queued" for j in jobs) == 1  # one runs, one waits
    gate.set()
    for t in ts:
        t.join(5)
    assert len(started) == 2 and all(j["status"] == "done" for j in jobs)
