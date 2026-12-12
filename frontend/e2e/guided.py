"""End-to-end UI test (Playwright): the "Start here" guided path, then "Analyse a new RHP".

Guided path: analyst opens the evidence (split view with highlighted source) -> corrects a value with a reason
(version 2; dependent calculations, policy and outputs STALE) -> the analyst cannot approve (maker != checker) ->
a different user, the approver, approves version 2 -> regenerates the IC note (files stamped run ID + version 2,
STALE cleared) -> history and audit (versions, view version 1, hash chain verified) -> downloads the outputs.
Analyse: upload one RHP, watch the staged progress, coverage summary, "Find with the model" on a NOT FOUND field
(a 503/429 from a disabled or capped model is reported, not failed), open the new workspace.

Run against a scratch API (never the real var/): see docs/ui/README.md.
Usage: python e2e/guided.py <web_url> <rhp_pdf> <screenshot_dir>
"""
import io
import pathlib
import re
import sys
import zipfile

from playwright.sync_api import expect, sync_playwright

WEB = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
RHP = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else None
OUT = pathlib.Path(sys.argv[3] if len(sys.argv) > 3 else "docs/ui/prompt2_after")
OUT.mkdir(parents=True, exist_ok=True)
FIELD = "lot_size"
results: list[tuple[str, bool, str]] = []


def step(name, fn):
    try:
        note = fn() or ""
        results.append((name, True, note))
        print("ok  ", name, note)
    except Exception as e:  # noqa: BLE001
        results.append((name, False, f"{type(e).__name__}: {str(e)[:300]}"))
        print("FAIL", name, type(e).__name__, str(e)[:300])


def shot(page, name, full=True):
    page.wait_for_timeout(600)
    if full:  # a full-page capture of a scrolled page draws the sticky top bar mid-page
        page.evaluate("window.scrollTo(0, 0)")
        page.wait_for_timeout(200)
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=full)


def login(ctx, user):
    page = ctx.new_page()
    page.goto(WEB + "/login")
    page.select_option("select", user)
    page.fill("input[type=password]", "tathya-demo")
    page.click("button.primary")
    page.wait_for_url(WEB + "/")
    return page


with sync_playwright() as p:
    b = p.chromium.launch()
    errors: list[str] = []

    def context():
        ctx = b.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True)
        ctx.on("page", lambda pg: pg.on("pageerror", lambda e: errors.append(str(e))))
        return ctx

    analyst, approver = context(), context()
    pa = login(analyst, "asha")
    run_id = {}

    def workspaces():
        expect(pa.get_by_role("heading", name="IPO workspaces")).to_be_visible()
        shot(pa, "00_workspaces")
        pa.get_by_role("link", name=re.compile("^TONBO IMAGING", re.I)).first.click()
        pa.wait_for_url(re.compile(r"/run/RUN-[0-9TZ]+$"))
        run_id["id"] = pa.url.rsplit("/", 1)[1]
        return run_id["id"]
    step("analyst opens the workspace list and the run", workspaces)

    def overview():
        expect(pa.get_by_text(re.compile(r"\d+ of \d+ found"))).to_be_visible()
        expect(pa.get_by_test_id("next-action")).to_be_visible()
        expect(pa.locator(".env-badge")).to_contain_text("public + synthetic data only")
        expect(pa.locator("footer")).to_contain_text(run_id["id"])
        shot(pa, "01_overview")
    step("overview: coverage, scorecard, next action, footer with run ID", overview)

    def start_here():
        pa.locator(".ws-rail a.start").click()
        expect(pa.locator("ol.steps > li")).to_have_count(6)
        shot(pa, "02_start_here")
    step("start here lists the six steps", start_here)

    def evidence():
        pa.goto(f"{WEB}/run/{run_id['id']}/evidence")
        expect(pa.locator("details.group").first).to_be_visible()
        assert pa.locator("details.group[open]").count() == 0, "sections should start collapsed"
        shot(pa, "03_evidence")
        pa.get_by_role("button", name=re.compile("Needs review")).click()
        expect(pa.locator("details.group[open]").first).to_be_visible()
        shot(pa, "03b_evidence_needs_review")
        pa.goto(f"{WEB}/run/{run_id['id']}/evidence?f={FIELD}")
        expect(pa.get_by_test_id("field-value")).to_have_text("21")
        expect(pa.get_by_test_id("highlight")).to_be_visible()
        shot(pa, "04_split_view", full=False)
    step("1. open the evidence: split view with the highlighted source", evidence)

    def correct():
        pa.keyboard.press("c")
        dlg = pa.get_by_role("dialog")
        dlg.locator("input").fill("21")
        dlg.locator("textarea").fill("Checked against the Bid Lot row of the final prospectus, p.9: 21 equity shares")
        shot(pa, "05_correct_with_reason", full=False)
        dlg.get_by_role("button", name="Save").click()
        expect(pa.locator(".topbar")).to_contain_text("version 2")
        expect(pa.locator(".ws-rail ol")).to_contain_text("STALE")
        pa.goto(f"{WEB}/run/{run_id['id']}/calculations")
        expect(pa.locator(".banner.stale")).to_be_visible()
        expect(pa.locator("tbody").get_by_text("STALE").first).to_be_attached()
        shot(pa, "06_calculations_stale")
        pa.goto(f"{WEB}/run/{run_id['id']}/policy")
        shot(pa, "07_policy")
    step("2. correct with reason: version 2, dependants STALE", correct)

    def analyst_cannot_approve():
        pa.goto(f"{WEB}/run/{run_id['id']}/outputs")
        expect(pa.get_by_role("button", name="Approve version 2")).to_be_disabled()
        r = pa.request.post(f"http://localhost:8000/api/approve?run={run_id['id']}", data={"reason": "self-approval attempt", "version": 2},
                            headers={"Authorization": "Bearer " + pa.evaluate("JSON.parse(sessionStorage.getItem('tathya.session')).token")})
        assert r.status in (401, 403), f"API accepted self-approval: {r.status}"
        return f"API refused the analyst's direct call with {r.status}"
    step("maker-checker: the analyst cannot approve, in the UI or by calling the API", analyst_cannot_approve)

    pm = login(approver, "meera")

    def approve():
        pm.goto(f"{WEB}/run/{run_id['id']}/outputs#approval")
        btn = pm.get_by_role("button", name="Approve version 2")
        expect(btn).to_be_enabled()
        btn.click()
        expect(pm.locator("#approval")).to_contain_text("version 2 approved by meera")
        shot(pm, "08_approved")
    step("3. the approver (a different user) approves version 2", approve)

    def regenerate():
        pm.get_by_role("button", name="Regenerate at version 2").click()
        expect(pm.locator("#files table")).to_be_visible(timeout=180_000)
        expect(pm.locator("#files")).to_contain_text(f"Built from run {run_id['id']} · version 2 · approved by meera")
        expect(pm.locator(".banner.stale")).to_have_count(0)
        expect(pm.locator(".ws-rail ol")).not_to_contain_text("STALE")
        shot(pm, "09_outputs_regenerated")
    step("4. regenerate the IC note: stamped with run ID and version 2, STALE cleared", regenerate)

    def history():
        pm.goto(f"{WEB}/run/{run_id['id']}/audit")
        expect(pm.locator("#versions")).to_contain_text("Corrected")
        expect(pm.locator("#chain")).to_contain_text("hash chain verified")
        shot(pm, "10_audit_history")
        pm.locator("#versions").get_by_role("button", name="View").click()
        expect(pm.locator(".banner.old")).to_contain_text("version 1")
        shot(pm, "11_viewing_version_1", full=False)
        pm.locator(".banner.old").get_by_role("button").click()
        expect(pm.locator(".banner.old")).to_have_count(0)
    step("5. history and audit: versions, view version 1, chain verified", history)

    def downloads():
        pm.goto(f"{WEB}/run/{run_id['id']}/outputs#files")
        names = []
        for pat in (r"^IC_Note.*\.docx$", r"^IPO_Working.*\.xlsx$"):
            link = pm.locator("#files button.dl").filter(has_text=re.compile(pat)).first
            with pm.expect_download() as d:
                link.click()
            dl = d.value
            data = pathlib.Path(dl.path()).read_bytes()
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                xml = " ".join(z.read(n).decode("utf8", "ignore") for n in z.namelist() if n.endswith(".xml"))
            assert run_id["id"] in xml and "version 2" in xml, f"{dl.suggested_filename} is not stamped with run ID and version 2"
            names.append(dl.suggested_filename)
        return ", ".join(names) + " stamped with run ID and version 2"
    step("6. download the outputs (stamped)", downloads)

    def start_done():
        pm.goto(f"{WEB}/run/{run_id['id']}/start")
        expect(pm.locator("ol.steps > li.done")).to_have_count(5)  # step 1 was done in the analyst's browser
        shot(pm, "12_start_here_done")
    step("start here shows the steps done", start_done)

    def auditor_read_only():
        ctx = context()
        pg = login(ctx, "audit")
        pg.goto(f"{WEB}/run/{run_id['id']}/evidence?f={FIELD}")
        expect(pg.get_by_role("button", name=re.compile("^Correct"))).to_be_disabled()
        ctx.close()
    step("auditor is read-only", auditor_read_only)

    # ---------- Analyse a new RHP ----------
    if RHP:
        def analyse():
            pa.goto(WEB + "/")
            pa.get_by_role("link", name="Analyse a new RHP").click()
            pa.set_input_files("input[type=file]", str(RHP))
            shot(pa, "13_analyse_upload")
            pa.get_by_role("button", name="Start analysis").click()
            expect(pa.locator(".stages-list li").first).to_be_visible()
            pa.wait_for_timeout(2500)
            shot(pa, "14_analyse_progress")
            expect(pa.get_by_test_id("coverage")).to_be_visible(timeout=900_000)
            for s in ("parse", "locate", "extract", "verify", "calculate", "policy"):
                expect(pa.locator(f'.stages-list li[data-stage="{s}"]')).to_have_class(re.compile("done"))
            cov = pa.get_by_test_id("coverage").inner_text()
            shot(pa, "15_analyse_coverage")
            return cov.replace("\n", " ")
        step("analyse: upload, six stages, coverage summary", analyse)

        def find_with_model():
            btn = pa.locator(".nf-table").get_by_role("button", name="Find with the model").first
            if btn.count() == 0:
                return "no NOT FOUND field the model path covers"
            with pa.expect_response(lambda r: "/find" in r.url) as resp:
                btn.click()
            code = resp.value.status
            pa.wait_for_timeout(800)
            shot(pa, "16_find_with_model")
            if code == 200:
                expect(pa.locator(".nf-table")).to_contain_text("model")
                return "answer queued for review (not applied)"
            assert code in (429, 503), f"unexpected {code}"
            return f"model unavailable ({code}: disabled or capped); the button reports it and nothing is applied"
        step("analyse: find with the model on a NOT FOUND field", find_with_model)

        def open_ws():
            pa.get_by_role("link", name="Open the workspace").click()
            pa.wait_for_url(re.compile(r"/run/RUN-"))
            expect(pa.get_by_text(re.compile(r"\d+ of \d+ found"))).to_be_visible()
            shot(pa, "17_new_run_overview")
        step("analyse: the run opens as its own workspace", open_ws)

    b.close()

print("\npage errors:", errors[:5] or "none")
ok = sum(r[1] for r in results)
print(f"{ok}/{len(results)} steps passed")
sys.exit(0 if ok == len(results) and not errors else 1)
