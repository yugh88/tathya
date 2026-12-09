"""UI journey (Playwright): log in per role, review a field with the keyboard, correct with reason,
mark a section reviewed, approve as a different user, regenerate, verify audit chain. Saves screenshots.
Usage: python e2e/journey.py <web_url> <out_dir>"""
import pathlib
import sys

from playwright.sync_api import expect, sync_playwright

WEB = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "docs/screenshots")
OUT.mkdir(parents=True, exist_ok=True)
results: list[tuple[str, bool]] = []


def step(name, fn):
    try:
        fn()
        results.append((name, True))
    except Exception as e:  # noqa: BLE001
        results.append((name, False))
        print("FAIL", name, type(e).__name__, str(e)[:200])


def login(page, user):
    page.goto(WEB + "/login")
    page.select_option("select", user)
    page.fill("input[type=password]", "tathya-demo")
    page.click("button.primary")
    page.wait_for_url(WEB + "/")


with sync_playwright() as p:
    b = p.chromium.launch()
    ctx = b.new_context(viewport={"width": 1440, "height": 900}, device_scale_factor=1)
    page = ctx.new_page()
    errors: list[str] = []
    page.on("pageerror", lambda e: errors.append(str(e)))

    step("login as analyst", lambda: login(page, "asha"))
    step("inbox shows deal and BLOCKED", lambda: (expect(page.get_by_text("TONBO IMAGING INDIA LIMITED").first).to_be_visible(),
                                                 expect(page.get_by_role("alert").first).to_contain_text("Conclusion blocked")))
    page.wait_for_timeout(600)
    page.screenshot(path=str(OUT / "01_inbox.png"))

    page.goto(WEB + "/deal/evidence?f=revenue_ops@FY2026")
    step("evidence page renders cited quote + page image", lambda: (expect(page.locator(".quote")).to_contain_text("3,626.48"),
                                                                     expect(page.locator(".pagebox img")).to_be_visible(timeout=15000),
                                                                     expect(page.locator(".hl")).to_be_visible()))
    page.wait_for_timeout(500)
    page.screenshot(path=str(OUT / "02_evidence.png"))

    def keyboard_accept():
        page.locator("body").click(position={"x": 5, "y": 5})
        page.keyboard.press("a")
        expect(page.locator(".toast")).to_contain_text("Accepted")
    step("keyboard A accepts a field", keyboard_accept)

    def correct_with_reason():
        page.goto(WEB + "/deal/evidence?f=lot_size")
        expect(page.locator(".quote")).to_be_visible()
        expect(page.locator(".field.sel")).to_be_visible()  # the deep-linked field is selected before the shortcut is used
        page.wait_for_timeout(300)
        page.keyboard.press("c")
        dlg = page.get_by_role("dialog")
        expect(dlg).to_be_visible()
        expect(dlg.get_by_role("button", name="Save")).to_be_disabled()
        dlg.locator("input").fill("21")
        dlg.locator("textarea").fill("Confirmed against the 12-Oct price band advertisement")
        dlg.get_by_role("button", name="Save").click()
        expect(page.locator(".toast")).to_contain_text("new version")
    step("correction requires reason and saves a version", correct_with_reason)
    page.screenshot(path=str(OUT / "03_evidence_corrected.png"))

    for path, name in (("/deal/conflicts", "04_conflicts"), ("/deal/calculations", "05_calculations"), ("/deal/policy", "06_policy"),
                       ("/deal/note", "07_ic_note"), ("/deal/exceptions", "08_exceptions"), ("/deal/ingest", "10_ingestion"),
                       ("/deal/productivity", "11_productivity")):
        page.goto(WEB + path)
        step(f"{path} renders", lambda: expect(page.locator("h1")).to_be_visible(timeout=10000))
        page.wait_for_timeout(700)
        page.screenshot(path=str(OUT / f"{name}.png"))

    def expand_metric():
        page.goto(WEB + "/deal/calculations")
        page.get_by_text("P/E @ high band", exact=False).first.click()
        expect(page.get_by_text("Unrounded result", exact=True)).to_be_visible()
    step("metric expands to formula, inputs and unrounded value", expand_metric)
    page.screenshot(path=str(OUT / "05b_calculation_detail.png"))

    # reviewer marks a section reviewed
    ctx2 = b.new_context(viewport={"width": 1440, "height": 900})
    p2 = ctx2.new_page()
    step("login as reviewer", lambda: login(p2, "ravi"))

    def review_section():
        p2.goto(WEB + "/deal/note")
        expect(p2.get_by_role("heading", name="Sections")).to_be_visible()  # overview first: one table of all sections
        p2.get_by_role("navigation", name="Note sections").get_by_role("button", name="Financial analysis").click()
        grid = p2.locator(".tbl", has=p2.get_by_role("heading", name="By period"))
        expect(grid.get_by_role("columnheader", name="FY2024")).to_be_visible()  # periods laid out as columns
        expect(grid.get_by_role("cell", name="Revenue", exact=True)).to_be_visible()
        p2.get_by_role("button", name="Mark reviewed").first.click()
        expect(p2.locator(".toast")).to_contain_text("reviewed")
    step("IC note: overview table, period grid, reviewer marks section reviewed", review_section)

    # approver: approve and regenerate
    ctx3 = b.new_context(viewport={"width": 1440, "height": 900})
    p3 = ctx3.new_page()
    step("login as approver", lambda: login(p3, "meera"))

    def approve():
        p3.goto(WEB + "/deal/note")
        p3.get_by_role("button", name="Approve draft for IC").click()
        expect(p3.locator(".toast")).to_contain_text("BLOCKED")
    step("independent approver approves draft (still BLOCKED for decision)", approve)

    def regenerate():
        p3.get_by_role("button", name="Regenerate outputs").click()
        expect(p3.locator(".toast")).to_contain_text("Regenerated", timeout=60000)
        expect(p3.get_by_role("button", name="IPO_Working_TONBO-2026.xlsx")).to_be_visible()
    step("regenerate produces the four outputs", regenerate)
    p3.screenshot(path=str(OUT / "07b_ic_note_regenerated.png"), full_page=False)

    def audit():
        p3.goto(WEB + "/deal/audit")
        expect(p3.get_by_text("Hash chain verified")).to_be_visible()
        expect(p3.get_by_text("review:approve").first).to_be_visible()
        expect(p3.get_by_text("review:correct").first).to_be_visible()
    step("audit timeline shows actions and verified chain", audit)
    p3.wait_for_timeout(400)
    p3.screenshot(path=str(OUT / "09_audit.png"))

    # ---- navigation and tab connectivity
    def stages_and_history():
        page.goto(WEB + "/deal/evidence")
        page.get_by_role("navigation", name="Evidence tabs").get_by_role("link", name="Conflicts").click()
        page.wait_for_url("**/deal/conflicts")
        page.get_by_role("navigation", name="Stages").get_by_role("link", name="Analysis").click()
        page.wait_for_url("**/deal/calculations")
        page.go_back(); page.wait_for_url("**/deal/conflicts")
        page.go_back(); page.wait_for_url("**/deal/evidence")
        page.go_forward(); page.wait_for_url("**/deal/conflicts")
        # the Evidence pill returns to the sub-tab last visited in that stage
        page.get_by_role("navigation", name="Stages").get_by_role("link", name="Govern").click(); page.wait_for_url("**/deal/audit")
        page.get_by_role("navigation", name="Stages").get_by_role("link", name="Evidence").click(); page.wait_for_url("**/deal/conflicts")
    step("stage pills + sub-tabs are real routes (back/forward work, last sub-tab remembered)", stages_and_history)

    def alt_shortcuts():
        page.locator("body").click(position={"x": 5, "y": 5})
        page.keyboard.press("Alt+Digit7"); page.wait_for_url("**/deal/policy")
        page.keyboard.press("Alt+Digit1"); page.wait_for_url(WEB + "/")
    step("Alt+1..0 shortcuts switch tabs", alt_shortcuts)

    def drafts_survive():
        page.goto(WEB + "/deal/exceptions")
        page.get_by_label("Comment on EXC-001").fill("draft kept across tabs")
        page.get_by_role("navigation", name="Stages").get_by_role("link", name="Analysis").click(); page.wait_for_url("**/deal/calculations")
        page.get_by_role("navigation", name="Stages").get_by_role("link", name="Evidence").click(); page.wait_for_url("**/deal/exceptions")
        expect(page.get_by_label("Comment on EXC-001")).to_have_value("draft kept across tabs")
        page.get_by_label("Comment on EXC-001").fill("")
    step("unsaved form input survives switching tabs", drafts_survive)

    def context_strip_persists():
        page.goto(WEB + "/deal/policy")
        strip = page.get_by_label("Deal context")
        page.get_by_role("button", name="₹ million").click()
        run_id = strip.inner_text()
        page.get_by_role("navigation", name="Stages").get_by_role("link", name="Output").click(); page.wait_for_url("**/deal/note")
        expect(page.get_by_role("button", name="₹ million")).to_have_attribute("aria-pressed", "true")
        assert strip.inner_text() == run_id
        page.get_by_role("button", name="₹ crore").click()
    step("deal context strip (units, as-of, run) persists across tabs", context_strip_persists)

    def cross_links():
        page.goto(WEB + "/deal/policy")
        page.get_by_role("link", name="free float post pct →").click()
        page.wait_for_url("**/deal/calculations?m=free_float_post_pct")
        expect(page.get_by_text("Unrounded result", exact=True)).to_be_visible()
        page.locator("tr.sel + tr").get_by_role("link").first.click()
        page.wait_for_url("**/deal/evidence?f=**")
        expect(page.locator(".pagebox img")).to_be_visible(timeout=15000)
    step("policy card → its calculation → its source page", cross_links)

    def modal_a11y():
        page.goto(WEB + "/deal/evidence?f=revenue_ops@FY2026")
        expect(page.locator(".quote")).to_be_visible()
        btn = page.get_by_role("button", name="Correct C")
        btn.click()
        dlg = page.get_by_role("dialog")
        expect(dlg).to_be_visible()
        for _ in range(6):
            page.keyboard.press("Tab")
        assert page.evaluate("document.activeElement.closest('[role=dialog]') !== null"), "focus escaped the dialog"
        page.keyboard.press("Escape")
        expect(dlg).to_be_hidden()
        assert page.evaluate("document.activeElement.textContent.startsWith('Correct')"), "focus not returned to opener"
        btn.click(); expect(dlg).to_be_visible()
        page.mouse.click(5, 450)  # outside click on the scrim
        expect(dlg).to_be_hidden()
    step("modal: focus trapped, Esc and outside click close, focus returned", modal_a11y)

    def reduced_motion():
        ctx4 = b.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce")
        p4 = ctx4.new_page(); login(p4, "asha")
        p4.goto(WEB + "/deal/evidence?f=lot_size"); expect(p4.locator(".quote")).to_be_visible()
        p4.get_by_role("button", name="N.A. N").click()
        anim = p4.evaluate("getComputedStyle(document.querySelector('.modal')).animationName")
        assert anim == "fade", anim
        ctx4.close()
    step("prefers-reduced-motion: plain fade, no 3D", reduced_motion)

    def no_dark_mode():
        assert page.get_by_role("button", name="Toggle dark mode").count() == 0
        assert page.evaluate("getComputedStyle(document.documentElement).colorScheme") == "light"
    step("light mode only", no_dark_mode)

    def phone():
        ctx5 = b.new_context(viewport={"width": 390, "height": 844})
        p5 = ctx5.new_page(); login(p5, "asha")
        for path in ("/", "/deal/ingest", "/deal/evidence", "/deal/exceptions", "/deal/policy", "/deal/note"):
            p5.goto(WEB + path); p5.wait_for_timeout(800)
            ov = p5.evaluate("document.documentElement.scrollWidth - innerWidth")
            assert ov <= 0, f"{path} overflows by {ov}px at 390"
        p5.goto(WEB + "/deal/policy"); p5.wait_for_timeout(600)
        p5.screenshot(path=str(OUT / "12_policy_phone.png"))
        ctx5.close()
    step("390px phone: no horizontal overflow", phone)

    step("no uncaught page errors", lambda: (_ for _ in ()).throw(AssertionError(errors)) if errors else None)
    b.close()

ok = sum(r for _, r in results)
print(f"UI journey: {ok}/{len(results)} steps passed")
for n, r in results:
    print(("  ✅ " if r else "  ❌ ") + n)
(OUT / "journey_result.txt").write_text(f"{ok}/{len(results)}\n" + "\n".join(f"{'PASS' if r else 'FAIL'} {n}" for n, r in results))
sys.exit(0 if ok == len(results) else 1)
