# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Prompt C check: a new appraisal through the UI (screen 09), against a scratch API, never the real var/.

The analyst uploads one RHP on New appraisal; the page streams the staged pipeline with measured timings and the values
as they are verified; when it finishes the run opens as its own deal (rail and header show its own counts).
Screenshots: <out>/C_09_new_appraisal_running.png, _done.png, _overview.png; timings: <out>/C_09_result.json (from the
job record the API wrote, not from the browser).

Usage: python e2e/appraise.py <web_url> <var_dir> <rhp.pdf> <as_of> <out_dir>
"""
import json
import pathlib
import sys
import time

from playwright.sync_api import sync_playwright

WEB, VAR, PDF, AS_OF, OUT = sys.argv[1], pathlib.Path(sys.argv[2]), sys.argv[3], sys.argv[4], pathlib.Path(sys.argv[5])
OUT.mkdir(parents=True, exist_ok=True)
with sync_playwright() as p:
    b = p.chromium.launch(); pg = b.new_page(viewport={"width": 1440, "height": 900})
    errs: list[str] = []; pg.on("pageerror", lambda e: errs.append(str(e)))
    pg.goto(WEB + "/login"); pg.select_option("select", "asha"); pg.fill("input[type=password]", "tathya-demo")
    pg.click("button.primary"); pg.wait_for_url(WEB + "/")
    pg.goto(WEB + "/analyse"); pg.wait_for_selector("[data-testid=rhp-file]")
    pg.set_input_files("[data-testid=rhp-file]", PDF); pg.fill("input[type=date]", AS_OF)
    t0 = time.time(); pg.click("[data-testid=start]"); pg.wait_for_selector("[data-testid=pipeline]", timeout=120000)
    mid = False
    while time.time() - t0 < 900:
        rows = pg.locator("[data-testid=live-rows] tbody tr").count()
        if not mid and rows >= 5 and pg.get_attribute("[data-stage=verify]", "data-state") == "RUNNING":
            pg.screenshot(path=str(OUT / "C_09_new_appraisal_running.png")); mid = True
        if pg.locator("[data-testid=open-run]").count() or pg.locator(".banner.fail").count():
            break
        pg.wait_for_timeout(250)
    pg.wait_for_timeout(1200); pg.screenshot(path=str(OUT / "C_09_new_appraisal_done.png"), full_page=True)
    job_id = pg.url.split("job=")[-1]
    href = pg.get_attribute("[data-testid=open-run]", "href")
    pg.goto(WEB + href); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(800)
    rail = pg.locator(".rail").inner_text()
    pg.screenshot(path=str(OUT / "C_09_new_appraisal_overview.png"))
    b.close()
job = json.loads((VAR / "analyses" / job_id / "job.json").read_text())
res = {"file": job["file"], "pages": job["pages"], "board": job["board"], "as_of": job["as_of"], "run_id": job["run_id"],
       "parse_cached": job["parse_cached"], "seconds_total": job["seconds"], "coverage": job["coverage"],
       "stages_seconds": {s["stage"]: round(s["ended_s"] - s["started_s"], 2) for s in job["stages"] if s["started_s"] is not None},
       "screenshot_while_verifying": mid, "rail_text": " | ".join(rail.split("\n")[:24]), "page_errors": errs[:3]}
(OUT / "C_09_result.json").write_text(json.dumps(res, indent=1))
print(json.dumps(res, indent=1))
