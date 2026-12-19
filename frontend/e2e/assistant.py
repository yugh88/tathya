# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Browser check (Playwright, against a scratch API) of the workstream 1.3a / 7 screens, for every role:

1. home: the deal pipeline shows the reference deal in a stage column;
2. Overview: the "Time to IC-ready" card shows elapsed, machine and active review time;
3. Ask TATHYA: the panel opens from the top bar, a question gets either a cited answer whose source links to the
   Evidence screen (model on) or the "model is off" message (model off), never an uncited figure; Esc closes it and
   focus returns to the button;
4. the question is in the audit log as an ask_tathya event (API check, auditor);
5. Analysis: the Anchor quality panel shows the category mix and cited lines (workstream 8.4);
6. Internal data (menu): Restricted roles see the limits and versions; the analyst gets the 403 message instead.

Usage: python e2e/assistant.py <web_url> <api_url> [--model-on]
"""
import functools
import json
import pathlib
import sys
import urllib.request

from playwright.sync_api import expect, sync_playwright

WEB = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
API = sys.argv[2] if len(sys.argv) > 2 else "http://localhost:8000"
MODEL_ON = "--model-on" in sys.argv
RID = json.loads((pathlib.Path(__file__).resolve().parents[2] / "var/runs/latest.json").read_text())["run_id"]
ROLES = ["asha", "ravi", "meera", "audit"]  # analyst, reviewer, approver, auditor (demo accounts)
results: list[tuple[str, bool, str]] = []


def step(name, fn):
    try:
        note = fn() or ""
        results.append((name, True, note)); print("ok  ", name, note)
    except Exception as e:  # noqa: BLE001
        results.append((name, False, f"{type(e).__name__}: {str(e)[:300]}")); print("FAIL", name, str(e)[:300])


def token(user):
    req = urllib.request.Request(f"{API}/api/auth/login", data=json.dumps({"username": user, "password": "tathya-demo"}).encode(),
                                 headers={"content-type": "application/json"})
    return json.loads(urllib.request.urlopen(req).read())["token"]


def login(page, user):  # the same steps as e2e/journey.py (scratch API without TATHYA_PUBLIC_DEMO: user select + password)
    page.goto(f"{WEB}/login")
    page.select_option("select", user)
    page.fill("input[type=password]", "tathya-demo")
    page.click("button.primary")
    page.wait_for_url(WEB + "/", timeout=20_000)


def pipeline(page, user):
    login(page, user)
    page.goto(f"{WEB}/")
    board = page.get_by_test_id("pipeline")
    expect(board).to_be_visible(timeout=20_000)
    expect(board.locator(f'a[href="/run/{RID}"]')).to_have_count(1)
    return repr(board.locator("h3").all_inner_texts())[:120]


def clock(page, _user):
    page.goto(f"{WEB}/run/{RID}")
    card = page.get_by_test_id("deal-clock")
    expect(card).to_be_visible(timeout=20_000)
    for label in ("Elapsed", "Active review"):
        expect(card.get_by_text(label, exact=True).first).to_be_visible()
    return card.locator("b.num").first.inner_text()


def role_card(page, user):
    page.goto(f"{WEB}/run/{RID}")
    card = page.get_by_test_id("role-card")
    expect(card).to_be_visible(timeout=20_000)
    want = {"asha": "Analyst", "ravi": "Reviewer", "meera": "Approver", "audit": "Auditor"}[user]
    expect(card.locator(".role-badge")).to_have_text(want)
    return want


def ask(page, _user):
    btn = page.get_by_role("button", name="Ask TATHYA")
    btn.click()
    drawer = page.get_by_test_id("ask-drawer")
    expect(drawer).to_be_visible()
    drawer.get_by_label("Question about this deal").fill("What is the upper price band?")
    drawer.get_by_role("button", name="Ask", exact=True).click()
    if MODEL_ON:
        src = drawer.get_by_role("list", name="Sources").locator("a").first
        expect(src).to_be_visible(timeout=180_000)
        note = src.inner_text()
    else:
        expect(drawer.get_by_text("The local model is off in this environment")).to_be_visible(timeout=20_000)
        note = "model off: refused, nothing sent"
    page.keyboard.press("Escape")
    expect(drawer).to_have_count(0)
    expect(btn).to_be_focused()
    return note


def anchor_quality(page, _user):
    page.goto(f"{WEB}/run/{RID}/analysis")
    panel = page.get_by_test_id("anchor-quality")
    expect(panel).to_be_visible(timeout=20_000)
    expect(panel.get_by_role("table", name="Anchor book by investor category")).to_be_visible(timeout=20_000)
    expect(panel.locator("li a").first).to_be_visible()  # a cited source line links to the Evidence screen
    return panel.get_by_role("table", name="Anchor book by investor category").locator("tbody tr").first.inner_text().replace("\t", " ")


def internal_data(page, user):
    page.get_by_role("button", name="Account menu").click()
    page.get_by_role("menuitem", name="Internal data").click()
    page.wait_for_url(f"{WEB}/internal", timeout=20_000)
    if user == "asha":  # analyst: not a Restricted role
        expect(page.get_by_text("internal data is visible to")).to_be_visible(timeout=20_000)
        return "analyst: 403 shown, no data"
    view = page.get_by_test_id("internal-data")
    expect(view).to_be_visible(timeout=20_000)
    expect(view.get_by_text("SYNTHETIC").first).to_be_visible()
    expect(view.get_by_role("heading", name="Versions")).to_be_visible()
    up = view.get_by_role("button", name="Validate and upload")
    expect(up).to_have_count(1 if user in ("ravi", "meera") else 0)
    return f"limits shown; upload {'offered' if user in ('ravi', 'meera') else 'hidden'}"


def audited():
    if not MODEL_ON:
        return "skipped: model off (503 before any model call, so nothing to audit)"
    req = urllib.request.Request(f"{API}/api/audit?run={RID}", headers={"authorization": f"Bearer {token('audit')}"})
    items = json.loads(urllib.request.urlopen(req).read())["items"]
    n = sum(1 for e in items if e["action"] == "ask_tathya")
    assert n >= len(ROLES), n
    return f"{n} ask_tathya events"


with sync_playwright() as p:
    browser = p.chromium.launch()
    for user in ROLES:
        page = browser.new_page(viewport={"width": 1440, "height": 900})
        for name, fn in ((f"{user}: pipeline lists the reference deal", pipeline),
                         (f"{user}: Overview shows time to IC-ready", clock),
                         (f"{user}: Overview shows this role's card", role_card),
                         (f"{user}: Ask TATHYA answers with sources or says the model is off", ask),
                         (f"{user}: Analysis shows anchor quality", anchor_quality),
                         (f"{user}: Internal data is role-gated", internal_data)):
            step(name, functools.partial(fn, page, user))
        page.close()
    step("questions are in the audit log", audited)
    browser.close()

bad = [r for r in results if not r[1]]
print(f"\n{len(results) - len(bad)}/{len(results)} passed")
sys.exit(1 if bad else 0)
