# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Timed end-to-end trial (brief 7.3): several RHPs uploaded together through the real upload path, timed from upload to
a first draft ready for review, stage by stage, then each deal's time-to-IC-ready clock as the API reports it.

Run it against a scratch API on an empty TATHYA_VAR (so every RHP is parsed cold), never the real var/:

    V=$(mktemp -d)/var; mkdir -p $V/runs $V/store/originals $V/cache $V/audit $V/review
    (cd backend && TATHYA_VAR=$V .venv/bin/uvicorn tathya.api.app:app --port 8011) &
    backend/.venv/bin/python scripts/timed_trial.py http://localhost:8011 \\
        inputs/public/tonbo_RHP_2026-10-10_SEBI.pdf:mainboard:2026-10-14 \\
        deals/tmc/inputs/public/tmc_RHP_SEBI.pdf:mainboard:2026-12-03 \\
        deals/icel/inputs/public/icel_RHP_NSE.pdf:sme:2026-07-02

Machine time is measured. Human review time is not: it needs DCM reviewers working on the drafts, so the clock's
"active review" stays at zero here and the result says so.
"""
from __future__ import annotations

import datetime as dt
import json
import pathlib
import platform
import sys
import time

import httpx

ROOT = pathlib.Path(__file__).resolve().parents[1]


def main() -> None:
    api, specs = sys.argv[1].rstrip("/"), sys.argv[2:]
    if not specs:
        sys.exit(__doc__)
    c = httpx.Client(base_url=api, timeout=120)
    tok = c.post("/api/auth/login", json={"username": "ravi", "password": "tathya-demo"}).raise_for_status().json()["token"]
    c.headers["authorization"] = f"Bearer {tok}"
    jobs, t0 = [], time.perf_counter()
    for spec in specs:
        path, board, *rest = spec.split(":")
        p = ROOT / path
        with p.open("rb") as fh:
            r = c.post("/api/analyses", files={"file": (p.name, fh, "application/pdf")},
                       data={"board": board, "as_of": rest[0] if rest else "", "confidentiality": "Public"})
        r.raise_for_status()
        jobs.append({"file": p.name, "board": board, "id": r.json()["id"], "pages": r.json()["pages"],
                     "uploaded_s": round(time.perf_counter() - t0, 2)})
        print("uploaded", p.name, r.json()["id"], flush=True)
    pending = {j["id"] for j in jobs}
    while pending:
        time.sleep(2)
        for j in jobs:
            if j["id"] not in pending:
                continue
            s = c.get(f"/api/analyses/{j['id']}").raise_for_status().json()
            if s["status"] in ("done", "failed", "cancelled"):
                pending.discard(j["id"])
                j.update(status=s["status"], done_s=round(time.perf_counter() - t0, 2), job_seconds=s.get("seconds"),
                         pipeline_seconds=s.get("pipeline_seconds"), run_id=s.get("run_id"), error=s.get("error"),
                         coverage=s.get("coverage"), conclusion=s.get("conclusion"),
                         stages=[{k: v for k, v in x.items() if k in ("stage", "started_s", "ended_s")} for x in s["stages"]])
                print(j["file"], s["status"], j["done_s"], "s", flush=True)
    for j in jobs:
        if j.get("run_id"):
            j["clock"] = c.get("/api/clock", params={"run": j["run_id"]}).raise_for_status().json()
            sm = c.get("/api/summary", params={"run": j["run_id"]}).raise_for_status().json()
            j["summary"] = {k: sm.get(k) for k in ("counts", "stages") if k in sm}
            j["outputs"] = c.get("/api/outputs", params={"run": j["run_id"]}).raise_for_status().json()
    out = {"date": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), "api": "scratch API, empty var (cold parse)",
           "host": f"{platform.machine()} {platform.system()} {platform.release()}",
           "deals": jobs, "all_drafts_ready_s": round(time.perf_counter() - t0, 2),
           "human_review": "not measured: needs DCM reviewers working on the drafts; the clock's active review is 0 here"}
    (ROOT / "eval" / "timed_trial.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    print(json.dumps({"all_drafts_ready_s": out["all_drafts_ready_s"],
                      "per_deal": [(j["file"], j.get("status"), j.get("job_seconds")) for j in jobs]}))


if __name__ == "__main__":
    main()
