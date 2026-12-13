# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Prompt C check (Playwright, against a scratch API, never the real var/): the whole journey, by role, in one browser.

1. screens 06-08 at 1440 wide in docs/ui/compare/ (09 is written by e2e/appraise.py);
2. the analyst corrects a low-confidence field with a reason (version 2);
3. the reviewer resolves an exception (version 3), regenerates the stale outputs, marks a section reviewed and sends
   the version for approval;
4. the approver, who changed nothing, approves version 3;
5. self-approval is refused: the approver resolves an exception herself (version 4); the screen disables Approve with
   the reason, and the API itself answers 403 maker-checker when asked directly; the analyst's attempt is 403 too.

Usage: python e2e/journey.py <web_url> <api_url> <out_dir>
"""
import json
import pathlib
import re
import sys
import urllib.error
import urllib.request

from playwright.sync_api import expect, sync_playwright

WEB = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
API = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:8000"
OUT = pathlib.Path(sys.argv[3] if len(sys.argv) > 3 else "docs/ui/compare")
OUT.mkdir(parents=True, exist_ok=True)
RID = json.loads((pathlib.Path(__file__).resolve().parents[2] / "var/runs/latest.json").read_text())["run_id"]
results: list[tuple[str, bool, str]] = []


def step(name, fn):
    try:
        note = fn() or ""
        results.append((name, True, note)); print("ok  ", name, note)
    except Exception as e:  # noqa: BLE001
        results.append((name, False, f"{type(e).__name__}: {str(e)[:300]}")); print("FAIL", name, str(e)[:300])


def call(path, user, body):
    tok = json.loads(urllib.request.urlopen(urllib.request.Request(
        f"{API}/api/auth/login", data=json.dumps({"username": user, "password": "tathya-demo"}).encode(),
        headers={"content-type": "application/json"})).read())["token"]
    req = urllib.request.Request(f"{API}{path}", data=json.dumps(body).encode(), method="POST",
                                 headers={"content-type": "application/json", "authorization": f"Bearer {tok}"})
    try:
        r = urllib.request.urlopen(req); return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()


def settle(page):
    page.wait_for_load_state("networkidle"); page.wait_for_timeout(500)


with sync_playwright() as p:
    b = p.chromium.launch()
    errors: list[str] = []

    def login(user):
        ctx = b.new_context(viewport={"width": 1440, "height": 900})
        page = ctx.new_page(); page.on("pageerror", lambda e: errors.append(f"{user}: {e}"))
        page.goto(WEB + "/login"); page.select_option("select", user)
        page.fill("input[type=password]", "tathya-demo"); page.click("button.primary"); page.wait_for_url(WEB + "/")
        return page

    asha, ravi, meera = login("asha"), login("ravi"), login("meera")

    def screens():
        for who, n, path in ((ravi, "06_policy", "/policy"), (ravi, "07_outputs", "/outputs"), (meera, "08_audit", "/audit")):
            who.goto(f"{WEB}/run/{RID}{path}"); settle(who)
            who.screenshot(path=str(OUT / f"C_{n}.png"), full_page=False)
            if n == "06_policy":
                expect(who.locator("[data-testid=policy-tag]")).to_contain_text("SYNTHETIC LIMITS")
        return "3 screens at 1440x900"
    step("screens 06-08", screens)

    def policy():
        ravi.goto(f"{WEB}/run/{RID}/policy"); settle(ravi)
        expect(ravi.locator("[data-testid=no-conclusion]")).to_contain_text("NO AUTOMATED CONCLUSION")
        n = ravi.locator("[data-testid=policy] tbody tr").count()
        assert n == 7, f"{n} mandatory checks"
        expect(ravi.locator("[data-testid=limits]")).to_contain_text("Headroom")
        return "7 mandatory checks, limits with headroom, no automated conclusion"
    step("policy: seven checks, limits, uncertainty banner", policy)

    def correct():
        asha.goto(f"{WEB}/run/{RID}/evidence?filter=review"); settle(asha)
        asha.locator("[data-testid=field-row]", has_text="Bid lot").first.click()
        asha.keyboard.press("e")
        asha.fill("[data-testid=new-value]", "22")
        asha.fill("[data-testid=reason]", "e2e journey: lot size read from the price-band advertisement")
        asha.click("[data-testid=save]")
        expect(asha.locator(".toast")).to_contain_text(re.compile(r"Version 2 saved\. STALE until regenerated"))
        return asha.locator(".toast").inner_text()
    step("analyst corrects a value (v2, dependents STALE)", correct)

    def review():
        ravi.goto(f"{WEB}/run/{RID}/exceptions"); settle(ravi)
        ravi.locator("[data-testid=exc-row]", has_text="Price band – floor").click()
        ravi.fill("[data-testid=rationale]", "e2e journey: floor confirmed against the price-band advertisement")
        ravi.click("[data-testid=resolve-btn]")
        expect(ravi.locator(".toast")).to_contain_text("Version 3 saved")
        ravi.locator(".rail a", has_text="Outputs").click(); settle(ravi)
        btn = ravi.locator("[data-testid=regen-stale]")
        expect(btn).to_be_enabled()
        btn.click()
        expect(ravi.locator(".toast")).to_contain_text(re.compile(r"[Rr]egenerat|v3"), timeout=120000)
        settle(ravi)
        ravi.locator("[data-testid=section-row]").first.click()
        ravi.click("[data-testid=mark-reviewed]")
        expect(ravi.locator("[data-testid=section-row]").first).to_contain_text("REVIEWED")
        ravi.get_by_role("button", name="Send for approval").click()
        ravi.locator(".modal textarea").fill("e2e journey: v3 regenerated; executive summary reviewed")
        ravi.locator(".modal").get_by_role("button", name="Send").click()
        expect(ravi.locator(".modal")).to_have_count(0)
        ravi.screenshot(path=str(OUT / "C_flow_1_reviewed.png"))
        return "resolved, regenerated at v3, section 1 reviewed, sent for approval"
    step("reviewer resolves (v3), regenerates, reviews a section", review)

    def approve():
        meera.goto(f"{WEB}/run/{RID}/audit"); settle(meera)
        expect(meera.locator("[data-testid=approve]")).to_be_enabled()
        meera.click("[data-testid=approve]")
        meera.locator(".modal input").fill("e2e journey: v3 reviewed by the reviewer; released for IC circulation")
        meera.click("[data-testid=approve-confirm]")
        expect(meera.locator(".toast")).to_contain_text("Version 3 approved")
        expect(meera.locator("[data-testid=roles]")).to_contain_text("APPROVED")
        expect(meera.locator("[data-testid=approve]")).to_be_disabled()
        expect(meera.locator("[data-testid=chain]")).to_contain_text("intact")
        meera.screenshot(path=str(OUT / "C_flow_2_approved.png"))
        return "v3 approved by the approver; hash chain intact"
    step("approver (not a maker) approves v3", approve)

    def self_approval():
        meera.goto(f"{WEB}/run/{RID}/exceptions"); settle(meera)
        meera.locator("[data-testid=exc-row]", has_text="Price band – cap").click()
        meera.fill("[data-testid=rationale]", "e2e journey: the approver resolving an exception herself")
        meera.click("[data-testid=resolve-btn]")
        expect(meera.locator(".toast")).to_contain_text("Version 4 saved")
        meera.locator(".rail a", has_text="Review & audit").click(); settle(meera)
        btn = meera.locator("[data-testid=approve]")
        expect(btn).to_be_disabled()
        why = btn.get_attribute("title") or ""
        assert "maker" in why, why
        code, body = call(f"/api/approve?run={RID}", "meera", {"reason": "e2e: self-approval attempt", "version": 4})
        assert code == 403 and "maker-checker" in body, (code, body)
        code2, body2 = call(f"/api/approve?run={RID}", "asha", {"reason": "e2e: analyst approval attempt", "version": 4})
        assert code2 == 403, (code2, body2)
        meera.screenshot(path=str(OUT / "C_flow_3_self_approval_refused.png"))
        return f"screen: '{why}'; API: {code} {json.loads(body)['detail'][:90]}; analyst: {code2}"
    step("self-approval refused (screen and server)", self_approval)

    if errors:
        results.append(("no page errors", False, "; ".join(errors[:3])))
    b.close()

ok = all(r[1] for r in results)
(OUT / "C_result.json").write_text(json.dumps([{"step": n, "ok": o, "note": t} for n, o, t in results], indent=1, ensure_ascii=False))
print("PASS" if ok else "FAIL", f"{sum(r[1] for r in results)}/{len(results)}")
sys.exit(0 if ok else 1)
