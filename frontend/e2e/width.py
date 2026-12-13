# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Every screen at 1280 wide (and 1440) with no horizontal page scroll. Usage: python e2e/width.py <web_url>"""
import json
import pathlib
import sys

from playwright.sync_api import sync_playwright

WEB = sys.argv[1] if len(sys.argv) > 1 else "http://localhost:3000"
RID = json.loads((pathlib.Path(__file__).resolve().parents[2] / "var/runs/latest.json").read_text())["run_id"]
PATHS = ["/", "/analyse", f"/run/{RID}", f"/run/{RID}/start", f"/run/{RID}/documents", f"/run/{RID}/evidence", f"/run/{RID}/exceptions",
         f"/run/{RID}/analysis", f"/run/{RID}/policy", f"/run/{RID}/outputs", f"/run/{RID}/audit"]
bad = []
with sync_playwright() as p:
    b = p.chromium.launch()
    for user in ("asha", "meera"):
        for w in (1280, 1440):
            pg = b.new_page(viewport={"width": w, "height": 900})
            pg.goto(WEB + "/login"); pg.select_option("select", user); pg.fill("input[type=password]", "tathya-demo")
            pg.click("button.primary"); pg.wait_for_url(WEB + "/")
            for path in PATHS:
                pg.goto(WEB + path); pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(300)
                sw = pg.evaluate("document.documentElement.scrollWidth")
                if sw > w:
                    wide = pg.evaluate(f"""[...document.querySelectorAll('main *')].filter(e => e.getBoundingClientRect().right > {w} + 1)
                        .slice(0, 3).map(e => e.tagName + '.' + e.className + ' ' + Math.round(e.getBoundingClientRect().right))""")
                    bad.append((user, w, path, sw, wide))
            pg.close()
    b.close()
for x in bad:
    print("SCROLL", *x)
print("PASS" if not bad else "FAIL", f"{len(PATHS) * 4 - len(bad)}/{len(PATHS) * 4} screen x role x width without horizontal scroll")
sys.exit(0 if not bad else 1)
