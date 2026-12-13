# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Prompt B check (Playwright, against a scratch API, never the real var/):

1. screenshots of screens 01-05 at 1440 wide, next to the approved mocks, in docs/ui/compare/;
2. the analyst opens a low-confidence field in Evidence and corrects it with a reason; the toast reports a new version
   and what turned STALE, and the dependent calculation shows STALE on Analysis;
3. the reviewer resolves one exception with a rationale, then moves to Overview with the rail (no reload): the open
   exception count and the Overview table have changed.

Usage: python e2e/stale_flow.py <web_url> <out_dir>
"""
import json
import pathlib
import re
import sys

from playwright.sync_api import expect, sync_playwright

WEB = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
OUT = pathlib.Path(sys.argv[2] if len(sys.argv) > 2 else "docs/ui/compare")
OUT.mkdir(parents=True, exist_ok=True)
RID = json.loads((pathlib.Path(__file__).resolve().parents[2] / "var/runs/latest.json").read_text())["run_id"]
results: list[tuple[str, bool, str]] = []


def step(name, fn):
    try:
        note = fn() or ""
        results.append((name, True, note)); print("ok  ", name, note)
    except Exception as e:  # noqa: BLE001
        results.append((name, False, f"{type(e).__name__}: {str(e)[:300]}")); print("FAIL", name, str(e)[:300])


def login(ctx, user):
    page = ctx.new_page()
    page.goto(WEB + "/login")
    page.select_option("select", user)
    page.fill("input[type=password]", "tathya-demo")
    page.click("button.primary")
    page.wait_for_url(WEB + "/")
    return page


def settle(page):
    page.wait_for_load_state("networkidle")
    page.wait_for_timeout(500)


with sync_playwright() as p:
    b = p.chromium.launch()
    errors: list[str] = []
    ctx = b.new_context(viewport={"width": 1440, "height": 900})
    asha = login(ctx, "asha")
    asha.on("pageerror", lambda e: errors.append(str(e)))

    def screens():
        for n, path in (("01_overview", ""), ("02_documents", "/documents"), ("03_evidence", "/evidence?f=lot_size"),
                        ("04_exceptions", "/exceptions"), ("05_analysis", "/analysis?m=ev_ebitda_high")):
            asha.goto(f"{WEB}/run/{RID}{path}"); settle(asha)
            asha.screenshot(path=str(OUT / f"B_{n}.png"), full_page=False)
        return "5 screens at 1440x900"
    step("screens 01-05", screens)

    def correct():
        asha.goto(f"{WEB}/run/{RID}/evidence?filter=review"); settle(asha)
        asha.locator("[data-testid=field-row]", has_text="Bid lot").first.click()
        expect(asha.locator("[data-testid=detail] h2")).to_have_text("Bid lot (shares)")
        expect(asha.locator("[data-testid=detail]")).to_contain_text("LOW CONFIDENCE")
        expect(asha.locator("[data-testid=highlight]")).to_be_visible()
        asha.keyboard.press("e")
        asha.fill("[data-testid=new-value]", "22")
        asha.fill("[data-testid=reason]", "e2e: checking the stale chain")
        asha.click("[data-testid=save]")
        toast = asha.locator(".toast")
        expect(toast).to_contain_text(re.compile(r"Version 2 saved\. STALE until regenerated: \d+ calculation"))
        expect(asha.locator("[data-testid=detail]")).to_contain_text("CORRECTED")
        msg = toast.inner_text()
        asha.locator(".rail a", has_text="Analysis").click()  # client-side route change, same store
        row = asha.locator("[data-testid=metric-row][data-metric=lot_value_high]")
        expect(row).to_contain_text("STALE")
        expect(asha.locator(".banner.warn").first).to_contain_text("use a value changed since version 1")
        asha.screenshot(path=str(OUT / "B_flow_1_stale.png"))
        return msg
    step("analyst corrects a low-confidence field; dependents STALE", correct)

    def resolve():
        ravi = login(ctx, "ravi")
        ravi.goto(f"{WEB}/run/{RID}"); settle(ravi)
        rail = ravi.locator(".rail a", has_text="Exceptions").locator(".c")
        before = int(rail.inner_text())
        before_row = ravi.locator("[data-testid=progress] tr", has_text="Exceptions").inner_text()
        ravi.locator(".rail a", has_text="Exceptions").click()
        ravi.locator("[data-testid=exc-row]", has_text="Price band – floor").click()
        expect(ravi.locator("[data-testid=reruns]")).to_contain_text("re-run")
        ravi.fill("[data-testid=rationale]", "e2e: floor confirmed against the price-band advertisement")
        ravi.click("[data-testid=resolve-btn]")
        expect(ravi.locator(".toast")).to_contain_text("Version 3 saved")
        expect(rail).to_have_text(str(before - 1))
        ravi.locator(".rail a", has_text="Overview").click()
        expect(ravi.locator("[data-testid=progress] tr", has_text="Exceptions")).to_contain_text(f"{before - 1} open")
        ravi.screenshot(path=str(OUT / "B_flow_2_resolved.png"))
        return f"rail {before} → {before - 1}; overview row was '{before_row.split(chr(9))[-2] if chr(9) in before_row else before_row}'"
    step("reviewer resolves an exception; counts update without a reload", resolve)
    if errors:
        results.append(("no page errors", False, "; ".join(errors[:3])))
    b.close()

ok = all(r[1] for r in results)
(OUT / "B_result.json").write_text(json.dumps([{"step": n, "ok": o, "note": t} for n, o, t in results], indent=1, ensure_ascii=False))
print("PASS" if ok else "FAIL", f"{sum(r[1] for r in results)}/{len(results)}")
sys.exit(0 if ok else 1)
