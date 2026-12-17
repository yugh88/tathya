# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Load test (brief 8.1): N concurrent reviewers doing what reviewers do, against a running API.

Each simulated reviewer signs in once, then loops for DURATION seconds over a reviewer's reads: deals, summary, run,
exceptions, documents, a source-page image, the clock, the pipeline and the audit log, with a short think time.
Writes latency percentiles per endpoint and the error count to eval/load_test.json.

The API applies a per-IP sign-in limit (20 per 5 minutes); all simulated users come from one IP, so start the API
with TATHYA_RL_LOGIN_IP=200/300 for the test. No model calls are made (they are rate-limited per user by design).

    TATHYA_RL_LOGIN_IP=200/300 make api        # in another terminal, on a scratch TATHYA_VAR
    backend/.venv/bin/python scripts/load_test.py http://localhost:8000 --users 20 --seconds 120
"""
from __future__ import annotations

import argparse
import json
import pathlib
import random
import statistics
import threading
import time

import httpx

ROOT = pathlib.Path(__file__).resolve().parents[1]
USERS = ["asha", "ravi", "meera", "audit"]


def pct(xs: list[float], p: float) -> float:
    if not xs:
        return 0.0
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, round(p / 100 * (len(xs) - 1)))] * 1000, 1)


def worker(i: int, api: str, until: float, out: dict, lock: threading.Lock, seed: int) -> None:
    rng = random.Random(seed + i)
    c = httpx.Client(base_url=api, timeout=60)
    who = USERS[i % len(USERS)]
    tok = c.post("/api/auth/login", json={"username": who, "password": "tathya-demo"}).json()["token"]
    c.headers["Authorization"] = f"Bearer {tok}"
    run = c.get("/api/runs").json()[0]["run_id"]
    docs = c.get(f"/api/documents?run={run}").json()
    doc = next((d for d in docs["documents"] if d.get("doc_type") == "rhp"), None)
    paths = ["/api/runs", f"/api/summary?run={run}", f"/api/run?run={run}", f"/api/exceptions?run={run}",
             f"/api/documents?run={run}", f"/api/clock?run={run}", "/api/pipeline", f"/api/audit?run={run}&limit=100"]
    if doc:
        paths.append(f"/api/docs/{doc['doc_id']}/pages/{rng.randint(1, 40)}.png?run={run}")
    while time.time() < until:
        p = rng.choice(paths)
        t0 = time.perf_counter()
        try:
            r = c.get(p)
            ok = r.status_code < 400
        except httpx.HTTPError:
            ok = False
        dt_ = time.perf_counter() - t0
        key = p.split("?")[0].rsplit("/", 1)[0] + "/<page>.png" if p.endswith(".png") or ".png?" in p else p.split("?")[0]
        with lock:
            out.setdefault(key, {"lat": [], "errors": 0})
            out[key]["lat"].append(dt_)
            out[key]["errors"] += 0 if ok else 1
        time.sleep(rng.uniform(0.5, 2.0))  # think time between screens


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("api")
    ap.add_argument("--users", type=int, default=20)
    ap.add_argument("--seconds", type=int, default=120)
    ap.add_argument("--seed", type=int, default=20261217)
    a = ap.parse_args()
    out: dict = {}
    lock = threading.Lock()
    until = time.time() + a.seconds
    ts = [threading.Thread(target=worker, args=(i, a.api, until, out, lock, a.seed)) for i in range(a.users)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    every = [x for v in out.values() for x in v["lat"]]
    res = {"users": a.users, "seconds": a.seconds, "requests": len(every), "errors": sum(v["errors"] for v in out.values()),
           "throughput_rps": round(len(every) / a.seconds, 1), "p50_ms": pct(every, 50), "p95_ms": pct(every, 95),
           "p99_ms": pct(every, 99), "mean_ms": round(statistics.mean(every) * 1000, 1) if every else 0,
           "per_endpoint": {k: {"n": len(v["lat"]), "p50_ms": pct(v["lat"], 50), "p95_ms": pct(v["lat"], 95),
                                "errors": v["errors"]} for k, v in sorted(out.items())},
           "think_time_s": [0.5, 2.0], "note": "reads only; one machine runs both the load and the API"}
    (ROOT / "eval" / "load_test.json").write_text(json.dumps(res, indent=1) + "\n")
    print(json.dumps({k: res[k] for k in ("users", "requests", "errors", "p50_ms", "p95_ms", "p99_ms")}))


if __name__ == "__main__":
    main()
