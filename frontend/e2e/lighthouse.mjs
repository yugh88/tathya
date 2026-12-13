// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
// Lighthouse accessibility and performance (desktop preset, production build) on signed-in pages: sign in on one tab, then audit that tab (sessionStorage is per tab).
// Usage (lighthouse and puppeteer-core are not app dependencies; install them in a scratch folder and run from there):
//   npm i lighthouse puppeteer-core && node lighthouse.mjs http://localhost:3000 <chrome binary> docs/ui/lighthouse overview=/run/<id> evidence=/run/<id>/evidence
import fs from "node:fs";
import puppeteer from "puppeteer-core";
import lighthouse from "lighthouse";
import desktop from "lighthouse/core/config/desktop-config.js";
const [, , web, chrome, out, ...pages] = process.argv;
fs.mkdirSync(out, { recursive: true });
const browser = await puppeteer.launch({ executablePath: chrome, headless: true, defaultViewport: null, args: ["--window-size=1440,900"] });
const page = await browser.newPage();
await page.goto(web + "/login", { waitUntil: "load" });
await page.select("select", "asha");
await page.type("input[type=password]", "tathya-demo");
await Promise.all([page.waitForNavigation(), page.click("button.primary")]);
await new Promise((r) => setTimeout(r, 1500));
const scores = {};
for (const spec of pages) {
  const [name, path] = spec.split("=");
  const r = await lighthouse(web + path, { onlyCategories: ["accessibility", "performance"], disableStorageReset: true, output: ["html", "json"] },
    desktop, page);
  fs.writeFileSync(`${out}/${name}.html`, r.report[0]);
  const lhr = r.lhr;
  const m = (id) => lhr.audits[id]?.displayValue;
  scores[name] = { accessibility: Math.round(lhr.categories.accessibility.score * 100), performance: Math.round(lhr.categories.performance.score * 100),
    fcp: m("first-contentful-paint"), lcp: m("largest-contentful-paint"), tbt: m("total-blocking-time"), cls: m("cumulative-layout-shift"),
    lighthouse: lhr.lighthouseVersion, fetched: lhr.fetchTime };
  const failed = Object.values(lhr.audits).filter((a) => a.score === 0 && a.scoreDisplayMode === "binary").map((a) => `${a.id}: ${(a.details?.items || []).length} items`);
  console.log(name, JSON.stringify(scores[name]), failed.join("; "));
}
fs.writeFileSync(`${out}/scores.json`, JSON.stringify(scores, null, 2) + "\n");
await browser.close();
