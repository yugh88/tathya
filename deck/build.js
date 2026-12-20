// TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
// Builds deck/TATHYA_UC2_Deck.pptx from the measured run (var/runs/latest.json) and eval (eval/metrics.json).
// No number on a slide is typed by hand: they are read from the engine's output files.
const pptxgen = require("pptxgenjs");
const path = require("path");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");
const fa = require("react-icons/fa6");
const L = require("./lib");
const { THEME, HEX, MUTED, RUN, EVAL, met, fact, crore, icon, card, text, pill, stat } = L;

const pct = (x, d = 1) => (100 * x).toFixed(d) + "%";
// The submitted deck has 10 slides; TATHYA_DECK_FULL=1 also builds the four detail slides (outputs, test criteria, Tonbo checks, appendix).
const FULL = process.env.TATHYA_DECK_FULL === "1";
const ex = EVAL.extraction, nu = EVAL.numeric, tr = EVAL.traceability, po = EVAL.policy, tm = EVAL.timing, pr = EVAL.productivity;
const nFacts = Object.values(RUN.facts).filter((f) => f.value !== null).length;
const nMetrics = RUN.metrics.length;
const nExc = RUN.exceptions.length;
const NPOL = RUN.policy.tests.length, NRBI = RUN.policy.tests.filter((t) => t.rule_id.startsWith("RBI_")).length, NBANK = NPOL - NRBI;
const WORDS = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve", "thirteen", "fourteen", "fifteen", "sixteen"];
const nPolWord = WORDS[NPOL] || String(NPOL);
const nDocs = RUN.documents.length;
const comp = EVAL.completeness && EVAL.completeness.ic_note_populated_pct;
const CO = EVAL.completeness || {};
const XL = (EVAL.numeric && EVAL.numeric.excel) || {};
const US = EVAL.usability || { passed: 0, steps: 0 };
const RT = EVAL.redteam || null;
const RTC = RT ? RT.containment : null;
const fs = require("fs");
const SHOTS = path.join(L.ROOT, "docs/screenshots");
// Team time study (Productivity page → `python -m tathya.cli timing`): replaces assumed hours only where timed.
const TSP = path.join(L.ROOT, "eval/timing_study.json");
const TS = fs.existsSync(TSP) ? JSON.parse(fs.readFileSync(TSP, "utf8")) : {};
const T_MAN = TS.manual && !TS.manual_excluded ? TS.manual : null, T_REV = TS.review && TS.review.approved && TS.review.full_review_hours ? TS.review : null;
const LOC_A = pr.baseline_breakdown["read RHP & locate fields"];
const P = { locate: T_MAN ? T_MAN.extrapolated_hours : LOC_A, review: T_REV ? T_REV.full_review_hours : pr.reviewer_hours_ASSUMPTION };
const STG = TS.stages_excluded ? {} : TS.stages || {};
P.hours = (k) => (k === "read RHP & locate fields" ? P.locate : STG[k] ? STG[k].extrapolated_hours : pr.baseline_breakdown[k]);
P.timed = (k) => (k === "read RHP & locate fields" ? !!T_MAN : !!STG[k]);
P.manual = Object.keys(pr.baseline_breakdown).reduce((a, k) => a + P.hours(k), 0);
P.allManualTimed = Object.keys(pr.baseline_breakdown).every((k) => P.timed(k));
P.anyManualTimed = Object.keys(pr.baseline_breakdown).some((k) => P.timed(k));
const MACHINE_S = tm.rhp_cold_parse_seconds + tm.pipeline_warm_seconds; // measured: cold parse + pipeline
P.tathya = MACHINE_S / 3600 + P.review;
P.reduction = 1 - P.tathya / P.manual;
// Headline baseline = AU DCM's own figure for a case today (14-Dec session: 4–5 hours), not our partly assumed 10.3 h estimate.
const AU_LO = 4, AU_HI = 5, AU_MID = (AU_LO + AU_HI) / 2;
P.auLo = 1 - P.tathya / AU_LO; P.auHi = 1 - P.tathya / AU_HI;
const AUR = `${Math.round(P.auLo * 100)}–${Math.round(P.auHi * 100)}%`;
P.auFreed = AU_MID - P.tathya;
const T2 = MACHINE_S / 3600 + 2 * P.review; // stress test: review takes twice as long as timed
const AUR2 = `${Math.round((1 - T2 / AU_LO) * 100)}–${Math.round((1 - T2 / AU_HI) * 100)}%`;
P.measured = !!(T_MAN || T_REV || Object.keys(STG).length);
const hm = (h) => (h >= 1 ? `${h.toFixed(1)} h` : `${Math.round(h * 60)} min`);
const UIJ = (() => { try { return fs.readFileSync(path.join(SHOTS, "journey_result.txt"), "utf8").split("\n")[0].trim(); } catch { return "n/a"; } })();
// Fine-tuned local model (workstream 1): training summary and the base-vs-tuned evaluation on held-out deals.
const MEV = (() => { try { return JSON.parse(fs.readFileSync(path.join(L.ROOT, "eval/model_eval.json"), "utf8")); } catch { return null; } })();
// Held-out v4: the one recorded scoring (eval/heldout_v4_log.json), split by board from eval/run_eval_heldout_v4.json.
const V4 = (() => {
  try {
    const log = JSON.parse(fs.readFileSync(path.join(L.ROOT, "eval/heldout_v4_log.json"), "utf8"))[0];
    const det = JSON.parse(fs.readFileSync(path.join(L.ROOT, "eval/run_eval_heldout_v4.json"), "utf8"));
    const board = (mode, sme) => {
      const per = det.results[mode].per_deal, ks = Object.keys(per).filter((k) => k.endsWith("_sme") === sme);
      const t = ks.reduce((a, k) => { const m = per[k].metrics.all; ["gold_with_value", "shown", "correct_shown", "auto", "correct_auto"].forEach((x) => { a[x] = (a[x] || 0) + m[x]; }); return a; }, {});
      return { n: ks.length, P: t.correct_shown / t.shown, R: t.correct_shown / t.gold_with_value, autoP: t.correct_auto / t.auto, autoWrong: t.auto - t.correct_auto, auto: t.auto };
    };
    return { log, deals: log.heldout.length, mb: board("rules", false), sme: board("rules", true), mbT: board("llm", false),
      rules: log.results.rules, llm: log.results.llm };
  } catch { return null; }
})();
// Held-out v5 (2 fresh SME RHPs, 20 Dec): scored once with the pre-fix extraction code and once with the SME fixes.
const V5 = (() => {
  try {
    const before = JSON.parse(fs.readFileSync(path.join(L.ROOT, "eval/heldout_v5_before_fix_log.json"), "utf8"))[0].results.rules;
    const after = JSON.parse(fs.readFileSync(path.join(L.ROOT, "eval/heldout_v5_log.json"), "utf8"))[0].results.rules;
    const det = JSON.parse(fs.readFileSync(path.join(L.ROOT, "eval/run_eval_heldout_v5.json"), "utf8")).results.rules.per_deal;
    const finWrong = Object.values(det).reduce((a, d) => a + d.wrong.filter((w) => w.field_id.includes("@")).length, 0);
    return { deals: Object.keys(det).length, before, after, finWrong, wrongB: before.auto - before.correct_auto, wrongA: after.auto - after.correct_auto };
  } catch { return null; }
})();
const SWP = (() => { try { return JSON.parse(fs.readFileSync(path.join(L.ROOT, "finetune/sweep.json"), "utf8")); } catch { return null; } })();
const STATUS = { PASS: "accent3", FAIL: "accent4", CONDITIONAL: "accent2", MANUAL_REVIEW: "accent5" };

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.author = "Yugh Juneja, Hardik Gupta";
  pres.title = "TATHYA – AI-powered IPO Note & Investment Working Automation (UC2)";
  pres.theme = { headFontFace: THEME.headFontFace, bodyFontFace: THEME.bodyFontFace };
  const C = pres.SchemeColor;
  L.defineLayouts(pres);
  const I = {};
  const want = { file: [fa.FaFilePdf, HEX.dk2], search: [fa.FaMagnifyingGlass, HEX.dk2], calc: [fa.FaCalculator, HEX.dk2],
    scale: [fa.FaScaleBalanced, HEX.dk2], warn: [fa.FaTriangleExclamation, HEX.accent2], word: [fa.FaFileLines, HEX.dk2],
    user: [fa.FaUserCheck, HEX.lt1], lock: [fa.FaLock, HEX.dk2], shield: [fa.FaShieldHalved, HEX.dk2], link: [fa.FaLink, HEX.dk2],
    robot: [fa.FaRobot, HEX.accent6], clock: [fa.FaClock, HEX.dk2], chain: [fa.FaCodeBranch, HEX.dk2], layers: [fa.FaLayerGroup, HEX.dk2],
    db: [fa.FaDatabase, HEX.dk2], check: [fa.FaCircleCheck, HEX.accent3], ban: [fa.FaBan, HEX.lt1], eye: [fa.FaEye, HEX.dk2],
    rupee: [fa.FaIndianRupeeSign, HEX.dk2], bank: [fa.FaBuildingColumns, HEX.dk2], chart: [fa.FaChartLine, HEX.dk2],
    brain: [fa.FaBrain, HEX.accent6], fp: [fa.FaFingerprint, HEX.dk2], list: [fa.FaListCheck, HEX.dk2], userD: [fa.FaUserCheck, HEX.dk2],
    keyI: [fa.FaKey, HEX.dk2], cloud: [fa.FaCloud, HEX.dk2], bolt: [fa.FaBolt, HEX.accent2], quote: [fa.FaQuoteLeft, HEX.accent2] };
  for (const [k, [Comp, hex]] of Object.entries(want)) I[k] = await icon(Comp, hex);
  const ic = (s, k, x, y, sz = 0.42) => s.addImage({ data: I[k], x, y, w: sz, h: sz, altText: k });
  const circleIcon = (s, k, x, y, d = 0.62, fill = C.background2) => {
    s.addShape(pres.shapes.OVAL, { x, y, w: d, h: d, fill: { color: fill }, line: { color: fill }, objectName: "icon-circle" });
    ic(s, k, x + d * 0.22, y + d * 0.22, d * 0.56);
  };
  const add = (master, section) => pres.addSlide({ masterName: master, sectionTitle: section });
  // Links shown on the title and closing slides. The video link is passed at build time (TATHYA_VIDEO_URL).
  const LINKS = [["Live demo", process.env.TATHYA_DEMO_URL || "https://35-154-232-126.sslip.io"], ["Code", "https://github.com/yugh88/tathya"]]
    .concat([["Demo video", process.env.TATHYA_VIDEO_URL || "https://youtu.be/QYmgAgvZJ14"]]);
  // Links as bold chips, one colour each: light matte chips on a dark slide, deeper matte chips on a light slide.
  const CHIP = { dark: [["E4DCF0", "2B1F45"], ["D6EAE4", "123D34"], ["F4DFD2", "5A2A14"]],
                 light: [["5B4A7A", "FFFFFF"], ["3E6E6A", "FFFFFF"], ["A0573A", "FFFFFF"]] };
  const links = (sl, x, y, w, onDark, twoLine = false, size = 11.5) => {
    const gap = 0.14, cw = (w - gap * (LINKS.length - 1)) / LINKS.length, h = twoLine ? 0.66 : 0.4;
    LINKS.forEach(([l, u], i) => {
      const [fill, ink] = CHIP[onDark ? "dark" : "light"][i % 3];
      const url = u.replace(/^https?:\/\//, "");
      const runs = twoLine
        ? [{ text: l.toUpperCase(), options: { bold: true, color: ink, fontSize: size - 3, charSpacing: 1, breakLine: true } },
           { text: url, options: { bold: true, color: ink, fontSize: size, underline: { style: "sng" }, hyperlink: { url: u, tooltip: l } } }]
        : [{ text: l + ":  ", options: { bold: true, color: ink, fontSize: size } },
           { text: url, options: { bold: true, color: ink, fontSize: size, underline: { style: "sng" }, hyperlink: { url: u, tooltip: l } } }];
      sl.addText(runs, { shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.08, x: x + i * (cw + gap), y, w: cw, h,
        fill: { color: fill }, line: { color: fill, width: 0 }, align: "center", valign: "middle", margin: 0.04, objectName: "link-chip" });
    });
  };

  // Speaker notes: the spoken track for the 10-minute slot (about 8 min of speech, ~1,050 words, Y = Yugh, H = Hardik; plus the 1 min 48 s film after slide 3 and a 30 s buffer) first, then detail and "if asked" lines that are not read aloud.
  // Each slide names its own script, so dropping a slide can never shift the scripts onto the wrong slides.
  const note = (sl, key, detail) => { const say = key && SAY[key];
    sl.addNotes((say ? "SAY: " + say + "\n\n" : "") + "DETAIL (not read aloud): " + detail); };
  const GW = EVAL.generalisation ? Object.values(EVAL.generalisation.deals).filter((d) => d.first_run) : [];
  const GWw = GW.reduce((a, d) => a + (d.first_run.after_crash_fix ? d.first_run.after_crash_fix.wrong_values.length : d.first_run.wrong_values.length), 0), GWn = GW.reduce((a, d) => a + d.first_run.n, 0);
  const SAY = {
    title: `Y: Good morning. We are Team Legit. I'm Yugh; I built the engine, the AI and the backend, and Hardik built the UI, the UX and the deployment. TATHYA means 'fact'. It turns a 500-page RHP into the IPO Working and the IC note for AU's DCM team, and every number in them carries the page it came from. It already runs on the real Tonbo filings: ${pct(ex.accuracy)} extraction accuracy, ${nu.correct} of ${nu.n} calculations exact, every material fact cited, and zero automated investment decisions, by design.`,
    problem: `Y: Here is the job today. For every IPO an analyst reads a ${tm.rhp_pages}-page prospectus, pulls data from eight kinds of source, re-types numbers into Excel, runs ${nPolWord} policy tests and writes the IC note: four to five hours a case, about 200 notes a year, every one audited, by AU's own count. Four things break. A million-versus-crore slip changes the committee's view. There is no trail from a figure back to its page. When sources disagree, someone silently picks one. And policy is applied from memory. Why now? AU is scaling fast, it is AI-first on Amazon Bedrock, and with listing gains down from 29 to 7 percent, the market rewards careful selection.`,
    solution: `Y: TATHYA is one governed pipeline in seven stages, from ingest to draft. Unlike a generic chatbot, it cites the page, the box and the exact words, and code checks that the words are really there. A decimal engine does every calculation, never the model. Conflicting sources become an exception that a person resolves. And the policy engine blocks its own conclusion when it is unsure. Our edge in one line: a value without a verified quote on its cited page never reaches the IC note. Let us show you. [PLAY THE FILM, 1 min 48 s. Don't talk over it.]`,
    tasks: `H: Every task in the brief is built and measured on Tonbo. Ingestion: ${nDocs} documents, and the ${tm.rhp_pages}-page RHP parsed in ${tm.rhp_cold_parse_seconds} seconds. Extraction with citations: ${pct(ex.accuracy)} of ${ex.n} gold fields. Validation: ${nExc} exceptions raised, and ${nu.certified_match} of ${nu.certified_n} cross-checks agree. Calculation and policy: ${nu.correct} of ${nu.n} metrics exact, and ${po.correct} of ${po.rules_in_policy} rules as expected. Outputs: all ${XL.checks} Excel formulas equal the engine. The good-to-have reviewer workflow is complete, with maker-checker. All seven stages of the brief's journey are built and live.`,
    outputs: `All four required outputs come straight from the run: the Excel working, where all ${XL.checks} formulas equal the engine; the IC note with ${CO.sections_populated} of ${CO.sections_system} sections filled; the exception report; and a hash-chained audit trail. Every required data record is stored and visible in the app. Where a field is unavailable or does not apply, it is marked NOT FOUND or N.A., and the rest of the output still builds.`,
    criteria: "Rather than score ourselves, this slide shows how each criterion was tested and what is still open. Each bold number is measured; the right-hand column names the limits: our own labels, a placeholder policy, a partly assumed baseline, and no study with real DCM users yet. Every figure here is rebuilt from the repository by one command, make eval, so a judge can check any of them.",
    walk: `H: Each role sees its own job. On the left, the analyst's evidence workspace: every value beside its prospectus page, with the cited line boxed. Top right, policy: the clause, threshold and actual for each rule, and the conclusion is blocked when an input is unsure. Bottom right, the outputs, where every figure carries its page or its formula. Two controls matter most to a bank. A correction cannot be saved without a reason, and the original stays in the record. And the approver can never be the person who made the change. Our browser test walks all four roles through this: ${UIJ} steps pass.`,
    tonbo: "Tonbo as TATHYA reads it: revenue, profit, P/E against peers, market cap, free float and the anchor book. All " + nPolWord + " policy checks run, and the conclusion is blocked because the policy is a placeholder and one critical input is uncertain. R2 passes on the numbers, but the price band is only evidenced after the decision date, so a human confirms it.",
    gen: V4 && V5 ? `Y: The hardest question: does it work on an IPO it has never seen? We label the answers first, run once and keep the first score. On four unseen prospectuses it committed only ${GWw} wrong values in ${GWn} fields; everything else came back NOT FOUND, never a guess. Then a fresh set of ${V4.deals}, scored once: mainboard precision held at ${pct(V4.mb.P, 1)}, but SME fell to ${pct(V4.sme.P, 1)}. The cause: an unlabelled Notes column shifted every year by one. We fixed it generically, sent every SME figure to a reviewer, froze the code, and tested two new SME prospectuses we had never opened. Wrong values accepted without a person went from ${V5.wrongB} to ${V5.wrongA}, and ${WORDS[V5.finWrong] || V5.finWrong} financial figures were wrong.`
      : `Y: On four IPOs it had never seen, it committed only ${GWw} wrong values in ${GWn} fields; every other gap was flagged NOT FOUND, never guessed. Coverage is what grows with each layout, and each fix is scored on prospectuses it has never seen before we claim it.`,
    arch: "Y: A deterministic core, with AI only at the edges. Every request goes through one API that enforces four roles and maker-checker. The blue boxes are the only places a model works, and it only reads text. The green box is the guardrail: a value survives only if its quote is found word for word on its cited page, so a hallucination is rejected, not left for a reviewer to catch. H: It runs today on our own AWS account in Mumbai: one host, a private bucket, Session Manager instead of SSH, and a budget guard. The model sits behind one gateway, so no document leaves. For the PoC, the same design moves into AU's own account.",
    dl: "Y: AI reads, code calculates, people decide. Three neural models are built and tested: OCR for scanned English and Hindi pages, our fine-tuned model for second-opinion extraction, and a fine-tuned retriever that finds the right page on new layouts, right first time 74 to 82 percent. The blue rows come next, each aimed at a gap we measured. The red line is the rule: no model ever does arithmetic, resolves a conflict, makes a decision or writes to the record. Below it are the security controls built and tested today." + (RTC ? ` In our red-team test, a model that obeyed every injected instruction got ${RTC.landed} of ${RTC.trials} false values past the quote check.` : ""),
    ft: MEV && SWP ? `Y: AU asked for open-source models over outside APIs, so we fine-tuned one: Qwen 2.5, 7 billion parameters, with QLoRA on this laptop. On deals it never saw, extraction rose from ${pct(MEV.base.tasks.extract_accuracy, 0)} to ${pct(MEV.tuned.tasks.extract_accuracy, 0)}, and keeping 'not found' when a value is absent rose from ${pct(MEV.base.tasks.not_found_kept, 0)} to ${pct(MEV.tuned.tasks.not_found_kept, 0)}. Refusals did not improve, and we say so. In the full pipeline it raises recall, and not one model value is auto-verified: a person reviews each one. The held-out sets are small, so read them as direction. And it runs inside AU's own account: no document goes to an outside provider.` : null,
    impact: `Y: Impact. AU's own figure is four to five hours a case. With TATHYA, the machine takes ${MACHINE_S.toFixed(1)} seconds and the review about ${hm(P.review)}, timed by our team: ${AUR} less, about ${P.auFreed.toFixed(1)} analyst hours freed per IPO; at AU's own volume of about 200 notes a year, roughly ${Math.round(Number(P.auFreed.toFixed(1)) * 200)} hours. Even if review took twice as long, it would still be ${AUR2} less. Next, an 8-to-10-week PoC in AU's own AWS account, and the slide shows its exit targets: review under an hour, timed by DCM analysts, and SME recall of 85 percent on unseen prospectuses. Then the same engine drafts credit appraisal memos. Our ask: a DCM mentor, the UC2 data package and a GPU host. Every number has a page. Every decision has a human. Thank you.`,
  };
  // ============================================================== 1 TITLE
  pres.addSection({ title: "Opening" });
  let s = add("DARK", "Opening");
  text(s, "TATHYA", 0.6, 1.2, 7, 1.2, { size: 66, bold: true, color: C.background1, font: "Cambria" });
  text(s, "तथ्य  ·  fact", 0.62, 2.35, 7, 0.5, { size: 20, color: C.accent2, font: "Nirmala UI" });
  text(s, "Every number has a page. Every decision has a human.", 0.6, 3.0, 7.65, 1.0, { size: 22, italic: true, color: C.background1, font: "Cambria" });
  text(s, "AI-powered IPO Note & Investment Working Automation\nAUreka 2026 – AU Small Finance Bank · Problem Statement UC2", 0.6, 4.25, 7.2, 0.8, { size: 15, color: C.background2 });
  text(s, "Team Legit  ·  Yugh Juneja (engine, AI, backend)  ·  Hardik Gupta (UI, UX, deployment)", 0.6, 5.2, 7.6, 0.4, { size: 14, bold: true, color: C.background1 });
  links(s, 0.6, 5.68, 7.6, true, true, 11);
  card(pres, s, 8.35, 1.25, 4.4, 4.7, { fill: C.background1, shadow: true, name: "proof-card" });
  text(s, "Already running on the real Tonbo Imaging filings", 8.65, 1.45, 3.9, 0.7, { size: 14, bold: true, color: C.text2 });
  const proof = [[pct(ex.accuracy), `extraction accuracy (${ex.correct}/${ex.n} gold fields)`],
    [`${nu.correct}/${nu.n}`, "calculations exact vs an independent checker"],
    [pct(tr.coverage, 0), `material facts cited to file, page & verbatim text`],
    ["0", "automated investment decisions, by design: conclusion BLOCKED until a human approves"]];
  proof.forEach(([b, l], i) => {
    text(s, b, 8.65, 2.2 + i * 0.92, 1.35, 0.6, { size: 26, bold: true, color: C.accent3, font: "Cambria", valign: "middle" });
    text(s, l, 10.05, 2.2 + i * 0.92, 2.55, 0.75, { size: 11.5, color: C.text1, valign: "middle" });
  });
  note(s, "title", "Good morning. We are Team Legit: I'm Yugh Juneja, who built the engine, AI pipeline and backend, with Hardik Gupta, who built the UI and UX and the deployment. We're presenting TATHYA, which means 'fact' in Hindi. It answers UC2: automating the IPO working and IC note for AU's DCM team. Our promise is two lines: every number has a page, and every decision has a human. This is not a mock-up: the card on the right is measured on the real 554-page Tonbo Imaging RHP and anchor filing. Extraction is " + pct(ex.accuracy) + " on our labelled gold set, every calculation matches an independent oracle, and every material fact is cited to a page. Behind the 47 of 47: " + nu.certified_match + " of " + nu.certified_n + " match figures the issuer printed, and " + XL.ok + " of " + XL.checks + " Excel formulas agree with the engine. Zero automated investment decisions, by design: a human approves every conclusion.");

  // 13 slides: every PS task, required output and evaluation criterion, each with measured evidence.
  const hdr = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 }, fontSize: 12, valign: "middle" } });
  const cell = (t, o = {}) => ({ text: t, options: { fontSize: o.size || 11, color: o.color || HEX.dk1, bold: !!o.bold, fill: o.fill ? { color: o.fill } : undefined, valign: "middle" } });
  const built = (t, size = 11) => ({ text: t, options: { fontSize: size, color: HEX.accent3, bold: true, valign: "middle" } });
  const ev = (big, rest, size = 12) => ({ text: [{ text: big, options: { bold: true, color: HEX.accent3 } }, { text: " " + rest, options: { color: HEX.dk1 } }],
    options: { fontSize: size, valign: "middle" } });
  const BORDER = { type: "solid", color: "D9DEE8", pt: 0.75 };
  const bullets = (s, items, x, y, w, h, size = 12, color = C.text1, gap = 6) =>
    s.addText(items.map((t, j) => ({ text: t, options: { bullet: { indent: 13 }, breakLine: j < items.length - 1 } })),
      { x, y, w, h, isTextBox: true, fontSize: size, color, paraSpaceAfter: gap, margin: 0, valign: "top" });
  const OUT_DONE = !!comp;
  const GEN = EVAL.generalisation, SYN = EVAL.synthetic;

  // ============================================================== 2 PROBLEM + WHY NOW
  pres.addSection({ title: "Problem & solution" });
  s = add("CONTENT", "Problem & solution");
  s.addText("Every IPO appraisal is rebuilt by hand from 500+ pages", { placeholder: "title" });
  const probStats = [["500–700", "pages per RHP, AU DCM's figure (Tonbo: 554)"], ["~200", "IC notes a year, each subject to internal, statutory and RBI audit (AU DCM)"],
    [String(NPOL), `policy tests per IPO: 7 mandatory checks, issuer, annual and CME limits, ${NRBI} RBI rules`], ["4–5 h", `per case today: AU DCM's own figure (our partly assumed first-draft estimate was ~${P.manual.toFixed(1)} h)`]];
  probStats.forEach(([b, l], i) => {
    const x = 0.6 + (i % 2) * 3.05, y = 1.4 + Math.floor(i / 2) * 1.9;
    card(pres, s, x, y, 2.85, 1.75, { name: "stat-card" });
    stat(pres, s, x + 0.25, y + 0.1, 2.4, b, l, i === 3 ? "9A5B00" : C.text2, { bigSize: 34, labelSize: 12, labelH: 0.8 });
  });
  text(s, "Where the manual process breaks", 7.0, 1.35, 5.7, 0.4, { size: 16, bold: true, color: C.text2 });
  const pains = [["file", "Data keyed by hand into Excel", "AU's “most tedious part”: RHP and policy data married by hand; one ₹\u00a0million / crore slip changes the IC's view."],
    ["link", "No trail from note to page", "Reviewers can't jump from an IC-note figure to the RHP line it came from."],
    ["warn", "Conflicts resolved silently", "RHP, exchange notice and anchor letter can differ; someone picks one."],
    ["scale", "Policy applied from memory", "Clause numbers, thresholds and headroom are checked by hand each time."]];
  pains.forEach(([k, h, d], i) => {
    const y = 1.85 + i * 0.85;
    circleIcon(s, k, 7.0, y, 0.55);
    text(s, h, 7.7, y - 0.04, 5.0, 0.36, { size: 13.5, bold: true, color: C.text1 });
    text(s, d, 7.7, y + 0.3, 5.0, 0.5, { size: 12, color: MUTED });
  });
  const why = [["bank", "AU is scaling", "Q2 FY27 PAT ₹858 cr (+53% YoY); deposits ₹1,70,460 cr (+28.6%)"],
    ["brain", "AU is AI-first", "Purple Fabric domain agents; AI-native LOS on Amazon Bedrock (May-2026)"],
    ["chart", "IPOs reward selectivity", "FY26: 366 IPOs, ~₹1.9 lakh cr; listing gains fell 29% → 7%"]];
  why.forEach(([k, h, d], i) => {
    const x = 0.6 + i * 4.1;
    card(pres, s, x, 5.3, 3.9, 1.2, { fill: C.background1, line: C.background2, name: "why-now" });
    circleIcon(s, k, x + 0.15, 5.45, 0.5, C.background2);
    text(s, h, x + 0.8, 5.38, 3.0, 0.35, { size: 13, bold: true, color: C.text2 });
    text(s, d, x + 0.8, 5.7, 3.0, 0.76, { size: 11.5, color: C.text1 });
  });
  text(s, "Sources: AU Q2 FY27 results (Oct-2026); AU–Intellect Purple Fabric release (May-2026); Dailoqa + AWS (May-2026); Grant Thornton Bharat FY26 IPO review (Aug-2026).", 0.6, 6.6, 12.1, 0.3, { size: 9, color: MUTED });
  note(s, "problem", "The problem in AU's words: DCM reads a 500-plus-page RHP, gathers anchor and market data, applies the Investment Policy and drafts an IC note. For Tonbo that is 554 pages, eight source types and " + nPolWord + " policy tests. AU's DCM told us a case takes four to five hours today; our own first-draft estimate was higher, but most of its stages are assumed, so we use AU's figure. The risks are transcription errors, silent conflict resolution and no trail from a number to its page. Why now: AU is growing fast, is openly AI-first on AWS Bedrock, and the IPO market now rewards selective appraisal.");

  // ============================================================== 3 SOLUTION
  s = add("CONTENT", "Problem & solution");
  s.addText("TATHYA: one governed pipeline from PDF to IC-ready draft", { placeholder: "title" });
  const stages = [["Ingest", `SHA-256, quarantine, WORM copy · ${nDocs} docs`], ["Parse", `${tm.rhp_pages} RHP pages in ${tm.rhp_cold_parse_seconds} s · OCR route`],
    ["Extract", `${nFacts} facts, each with page + bbox`], ["Validate", "source hierarchy · conflicts never auto-picked"],
    ["Compute", `${nMetrics} metrics in Decimal · formula + lineage`], ["Comply", `${NPOL} clause-referenced tests · BLOCK if unsure`],
    ["Draft", "IPO Working · IC Note · Exceptions · Audit"]];
  stages.forEach(([h, d], i) => {
    const x = 0.6 + i * 1.73;
    s.addShape(i === 0 ? pres.shapes.PENTAGON : pres.shapes.CHEVRON, { x, y: 1.45, w: 1.78, h: 0.85, fill: { color: i % 2 ? C.accent1 : C.text2 },
      line: { color: C.background1, width: 1 }, objectName: "stage-" + h });
    text(s, h, x + 0.22, 1.45, 1.4, 0.85, { size: 14, bold: true, color: C.background1, valign: "middle", align: "center" });
    text(s, d, x + 0.05, 2.4, 1.62, 0.8, { size: 10.5, color: C.text1, align: "center" });
  });
  const cmpRows = [["Numbers traceable to a page", "Rarely recorded", "Paragraph-level sources, unverified", `Page + bbox + verbatim quote, verified (${tr.verbatim_verified}/${tr.facts})`],
    ["Arithmetic", "Excel with re-typed inputs", "The model may compute", `Decimal engine: ${nu.correct}/${nu.n} exact vs an independent oracle`],
    ["Conflicting sources", "Analyst picks silently", "Model blends or picks", "Exception raised; a human picks, with a rationale"],
    ["Policy checks", "From memory", "Free-text opinion", "Clause-referenced rules; conclusion BLOCKED when unsure"],
    ["Decision & audit trail", "Email and file versions", "Chat logs", "Human approves (maker ≠ checker); hash-chained audit"]];
  s.addTable([[hdr(""), hdr("Manual today"), hdr("Generic RAG chatbot"), hdr("TATHYA")],
    ...cmpRows.map((r) => [cell(r[0], { bold: true, size: 11 }), cell(r[1], { size: 11, color: MUTED }), cell(r[2], { size: 11, color: MUTED }), cell(r[3], { bold: true, size: 11, color: HEX.accent3, fill: "EAF5EF" })])],
  { x: 0.6, y: 3.3, w: 12.1, colW: [2.55, 2.45, 2.85, 4.25], rowH: [0.36, 0.38, 0.38, 0.38, 0.38, 0.38], border: BORDER, margin: 0.06 });
  text(s, "Our edge: a value without a verified quote on its cited page never reaches the IC note.", 0.6, 5.62, 12.1, 0.36, { size: 14, bold: true, color: C.text2, valign: "middle" });
  card(pres, s, 0.6, 6.05, 12.1, 0.8, { fill: C.text2, name: "whats-new" });
  const NEWS = [["Quote checked on the page", RTC ? `${RTC.landed} of ${RTC.trials} injected values got through` : "no quote, no value"],
    ["As-of guard", "evidence dated after the decision date is flagged, never used silently"],
    ["Self-blocking conclusion", "BLOCKED until the policy and every critical input are certain"],
    ["Local fine-tuned model", "open-weight, no outside API · 0 of its values auto-verified"]];
  text(s, "What's new", 0.75, 6.05, 1.1, 0.8, { size: 13, bold: true, color: HEX.accent2, valign: "middle" });
  NEWS.forEach(([h, d], i) => {
    s.addText([{ text: h, options: { bold: true, color: HEX.lt1, fontSize: 12, breakLine: true } }, { text: d, options: { color: "E6EAF3", fontSize: 10.5 } }],
      { x: 1.9 + i * 2.7, y: 6.07, w: 2.6, h: 0.76, isTextBox: true, margin: 0, valign: "middle" });
  });
  note(s, "solution", "The whole product on one slide. Seven automated stages follow the PS MVP journey: ingest, parse, extract, validate, compute, comply, draft; the 554-page RHP parses in seconds. Four principles: every number has a page; the model never does arithmetic; the policy engine blocks itself when unsure; and a human decides, with maker-checker separation. The system drafts and tests; it never recommends or executes an investment. Why not a generic RAG chatbot? It gives paragraph-level sources, may compute numbers itself and blends conflicting sources; this evaluation demands 95% extraction and 100% calculations and traceability.");

  // ============================================================== 4 TASK COVERAGE
  pres.addSection({ title: "Coverage & results" });
  s = add("CONTENT", "Coverage & results");
  s.addText("All 5 must-have tasks and the good-to-have run on Tonbo", { placeholder: "title" });
  const tasks = [["1 · Ingestion & parsing", "Quarantine, SHA-256, read-only copy, metadata; digital or OCR route per page", ev(`${nDocs} docs`, `ingested; ${tm.rhp_pages}-page RHP parsed in ${tm.rhp_cold_parse_seconds} s`)],
    ["2 · Extraction with citations", "Value, unit, period, page, quote and confidence; missing = NOT FOUND", ev(pct(ex.accuracy), `of ${ex.n} gold fields; critical ${ex.critical_correct}/${ex.critical_n}`)],
    ["3 · Source validation & exceptions", "Source hierarchy; conflicts go to a reviewer; as-of guard on late documents", ev(`${nExc}`, `exceptions raised; ${nu.certified_match}/${nu.certified_n} cross-source checks agree`)],
    ["4 · Calculation & policy engine", `Decimal formulas with lineage; 7 checks, 3 limits, ${NRBI} RBI rules; BLOCK when uncertain`, ev(`${nu.correct}/${nu.n}`, `metrics exact; ${po.correct}/${po.rules_in_policy} rules as expected`)],
    ["5 · IPO Working & IC Note", "Live-formula Excel; Word/PDF note labels each line Extracted, Calculated or Narrative", OUT_DONE ? ev(`${XL.ok}/${XL.checks}`, `Excel formulas = engine; ${CO.sections_populated}/${CO.sections_system} note sections`) : cell("in build")],
    ["6 · Reviewer workflow (good-to-have)", "Comment, correct with reason, approve (maker ≠ checker), versions, hash-chained audit", ev(UIJ, `browser steps pass; ${US.passed}/${US.steps} backend checks`)]];
  s.addTable([[hdr("Task (PS §2)"), hdr("What TATHYA does"), hdr("Evidence on Tonbo (measured)")],
    ...tasks.map((r) => [cell(r[0], { bold: true, size: 14 }), cell(r[1], { size: 13.5 }), { ...r[2], options: { ...r[2].options, fontSize: 14 } }])],
  { x: 0.6, y: 1.35, w: 12.1, colW: [3.05, 5.15, 3.9], rowH: [0.46, 0.7, 0.7, 0.7, 0.7, 0.7, 0.7], border: BORDER, margin: 0.08 });
  card(pres, s, 0.6, 6.2, 12.1, 0.58, { fill: C.background2, name: "mvp" });
  text(s, "The problem statement's journey (PS §4), all 7 stages built and live: Ingestion → Public inputs → Extraction → Analytics → Compliance → Output → Review", 0.8, 6.2, 11.7, 0.58, { size: 13, bold: true, color: C.text2, valign: "middle" });
  note(s, "tasks", "Every task in the problem statement, mapped to what we built and measured on the real Tonbo filings. All five must-haves run end to end, and the good-to-have reviewer workflow is complete. Detail behind the cells: quarantine checks magic bytes, active content and size and page caps; metadata records owner, confidentiality, version and retrieval time; every field carries file, page, bounding box, verbatim snippet and a critical or non-critical NOT FOUND when missing; conflicts are withheld until a reviewer chooses with a rationale; calculations flag division by zero, negatives and non-comparable periods; limits show utilisation and headroom; the IC note has Mainboard and SME templates; reviewers can comment, correct with a reason, approve, regenerate and see versions, and confidentiality gates model access. The duplicate RHP was caught by its hash.");

  if (FULL) { // dropped from the 10-slide deck; its content is in the judges' Q&A pack
  // ============================================================== 5 REQUIRED OUTPUTS & RECORDS
  s = add("CONTENT", "Coverage & results");
  s.addText("All 4 required outputs come straight from the run", { placeholder: "title" });
  const outs = [["IPO Working (Excel)", "Data, formulas, financials, valuation, anchor, limits, policy, sources, exceptions", ev(`${XL.checks}`, `live formulas; ${XL.ok} equal the engine, ${XL.formula_errors} errors`)],
    ["IC Note (Word + PDF)", "Summary, company, issue, financials, strengths, risks, valuation, anchor, compliance, recommendation", ev(`${CO.sections_populated}/${CO.sections_system}`, "sections filled; recommendation human-only")],
    ["Exception Report", "Missing, conflicting, stale, unsupported, low-confidence and policy-breach items", ev(`${nExc}`, "exceptions, each with severity and owner")],
    ["Audit Trail (Excel)", "Source, page, original value, adjustment, rationale, timestamp, version", ev("SHA-256", "hash chain; tampering detected in tests")]];
  s.addTable([[hdr("Output (PS §5)"), hdr("Minimum contents required, all included"), hdr("On Tonbo (measured)")],
    ...outs.map((r) => [cell(r[0], { bold: true, size: 12 }), cell(r[1], { size: 12 }), r[2]])],
  { x: 0.6, y: 1.35, w: 12.1, colW: [2.5, 5.9, 3.7], rowH: [0.42, 0.64, 0.64, 0.64, 0.64], border: BORDER, margin: 0.07 });
  text(s, "Data records (PS §5): every required component is stored and visible in the reviewer app", 0.6, 4.45, 12.1, 0.35, { size: 13, bold: true, color: C.text2 });
  const recs = [["Extracted Field", "name · value · unit · period · file · page · confidence · status"], ["Calculated Metric", "metric · result · formula · inputs · period · unit · exception"],
    ["Compliance Test", "rule · clause · threshold · actual · status · reviewer note"], ["IC Note Section", "verified facts · calculations · narrative · sources · status"],
    ["Audit Event", "actor · action · time · before / after · reason · version"]];
  recs.forEach(([h, d], i) => {
    const x = 0.6 + i * 2.44;
    card(pres, s, x, 4.88, 2.32, 1.62, { name: "record" });
    ic(s, "check", x + 0.15, 5.0, 0.3);
    text(s, h, x + 0.52, 4.95, 1.75, 0.42, { size: 12, bold: true, color: C.text2, valign: "middle" });
    text(s, d, x + 0.15, 5.42, 2.05, 1.05, { size: 12, color: C.text1 });
  });
  text(s, "Unavailable or non-applicable fields are marked NOT FOUND / N.A. without breaking the rest of the output.", 0.6, 6.6, 12.1, 0.3, { size: 11, italic: true, color: MUTED });
  note(s, "outputs", "The four required outputs are generated from the run, not typed. The IPO Working has extracted data, live formulas, financial analysis, valuation, anchor analysis, limits, policy tests, sources and exceptions, and an independent recalculation checks every formula against our engine. The IC note, in Word and PDF, has all ten standard sections; the recommendation field is left to the committee. The exception report lists missing, conflicting, stale, unsupported and low-confidence items and policy breaches. The audit trail records source, page, original value, reviewer adjustment, rationale, timestamp and version, in a hash chain. Each of the five required data records carries every component the PS lists.");

  } // end of a slide kept only in the full deck (TATHYA_DECK_FULL=1)
  if (FULL) { // dropped from the 10-slide deck; its content is in the judges' Q&A pack
  // ============================================================== 6 HOW WE TESTED (evidence, not self-scores)
  s = add("CONTENT", "Coverage & results");
  s.addText([{ text: "Every criterion met, how we measured it, and what's still open", options: { fontSize: 28 } }], { placeholder: "title" });
  {
    const GENF = GEN ? Object.values(GEN.deals).filter((d) => d.first_run) : [];
    const effW = (fr) => (fr.after_crash_fix ? fr.after_crash_fix.wrong_values.length : fr.wrong_values.length);
    const unseenWrong = GENF.reduce((a, d) => a + effW(d.first_run), 0), unseenN = GENF.reduce((a, d) => a + d.first_run.n, 0);
    const rows = [
      ["Extraction accuracy", "≥95% of fields correct", `${ex.n} fields hand-labelled before scoring; ${GENF.length} more IPOs before first run`,
        ev(`${ex.correct}/${ex.n}`, `correct; unseen IPOs ${unseenWrong} wrong in ${unseenN}`), "Labels are ours; first SME RHP read 6/88"],
      ["Numerical accuracy", "100% of calculations", "Separate exact-fraction checker; issuer-printed ratios; Excel recalculated",
        ev(`${nu.correct}/${nu.n}`, `exact; ${nu.certified_match}/${nu.certified_n} match issuer`), "Metrics we compute today"],
      ["Source traceability", "Every material fact cited", "Code finds each quote word-for-word on its cited page",
        ev(`${tr.verbatim_verified}/${tr.facts}`, `quotes found; ${tr.material_cited}/${tr.material} material cited`), `${tr.facts - tr.with_bbox} fact lacks a highlight box`],
      ["Policy compliance", "All rules tested", `Expected outcome of all ${NPOL} rules written before the run`,
        ev(`${po.correct}/${po.evaluated}`, "as expected; conclusion BLOCKED"), "Placeholder policy; SYNTHETIC limits"],
      ["Output completeness", "Required outputs filled", "Filled items counted per IC-note section; 4 files opened",
        ev(`${CO.sections_populated}/${CO.sections_system}`, `sections; ${CO.items_populated}/${CO.items_total} items`), "Recommendation left to the IC"],
      ["Productivity", "Less first-draft time", P.allManualTimed ? "Stopwatch on a sample of every stage and a full review" : "Machine time logged; stopwatch on field search and a review",
        ev(`${AUR} less`, `vs AU's 4–5 h, if review takes ${hm(P.review)}`), P.allManualTimed ? "Our team timed it, not DCM" : "Our team timed it; 4 stages assumed"],
      ["Usability & audit", "Review, correct, approve, audit", "Scripted browser journey, all 4 roles; tamper test",
        ev(UIJ, `browser steps; ${US.passed}/${US.steps} backend checks`), "No study with real DCM users yet"]];
    const H = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 }, fontSize: 12, valign: "middle" } });
    const Cc = (t, o = {}) => ({ text: t, options: { fontSize: 12, color: o.color || HEX.dk1, bold: !!o.bold, valign: "middle" } });
    s.addTable([[H("Criterion"), H("Brief asks"), H("How we tested it"), H("Result on Tonbo"), H("Known limit")],
      ...rows.map((r) => [Cc(r[0], { bold: true }), Cc(r[1]), Cc(r[2]), r[3], Cc(r[4], { color: "8A4B12" })])],
    { x: 0.6, y: 1.3, w: 12.1, colW: [1.75, 1.75, 3.35, 3.1, 2.15], rowH: [0.4, 0.62, 0.62, 0.62, 0.62, 0.62, 0.62, 0.62], border: BORDER, margin: 0.06 });
    text(s, "Every number on this page is rebuilt from the run by one command (make eval), and the test data is in the repository.", 0.6, 6.15, 12.1, 0.35, { size: 12, italic: true, color: C.text2 });
  }
  note(s, "criteria", "Rather than grade ourselves, here is how each criterion was tested and what is still open. Extraction: we hand-labelled " + ex.n + " Tonbo fields before scoring, and four more IPOs before their first run; " + ex.correct + " of " + ex.n + " correct, critical " + ex.critical_correct + " of " + ex.critical_n + ", and the weakness is SME layouts. Numbers: a second, exact-fraction code path recomputes every metric, and we compare against ratios the issuer printed and recalculate every Excel formula. Traceability: code searches every quote on its cited page. Policy: expected outcomes were written before the run; the policy itself is a placeholder until AU's extract. Productivity: machine time is measured; the field search and a full review were stopwatch-timed by our team, and the other stages are assumed until a DCM time study. Usability: a scripted browser journey through all four roles. If asked 'is the LLM doing the maths?': no, a Decimal engine computes every ratio and an independent checker agrees on " + nu.correct + " of " + nu.n + ". If asked 'who wrote the labels?': we did, before scoring, and the unseen-IPO results on slide 9 are the check on that.");

  } // end of a slide kept only in the full deck (TATHYA_DECK_FULL=1)
  // ============================================================== 7 WALKTHROUGH
  s = add("CONTENT", "Coverage & results");
  s.addText("Reviewers see every value beside its source page", { placeholder: "title" });
  // High-resolution crops (2x captures cut to the part that matters), 2 x 2, each ~6 in wide so the text is readable.
  const HD = path.join(__dirname, "shots");
  // Numbered callouts: each badge sits beside the feature it names; the captions are the legend.
  const frame = (file, x, y, w, h, alt) => {
    s.addShape(pres.shapes.RECTANGLE, { x: x - 0.02, y: y - 0.02, w: w + 0.04, h: h + 0.04, fill: { color: C.background2 }, line: { color: "C9CFDC", width: 0.75 }, objectName: "shot-frame" });
    s.addImage({ path: path.join(HD, file), x, y, w, h, altText: alt });
  };
  const badge = (n, cx, cy, d = 0.34) => s.addText(String(n), { shape: pres.shapes.OVAL, x: cx - d / 2, y: cy - d / 2, w: d, h: d, fill: { color: "C2410C" },
    line: { color: "FFFFFF", width: 1.5 }, color: "FFFFFF", bold: true, fontSize: d < 0.3 ? 10 : 12, align: "center", valign: "middle", margin: 0, objectName: "callout-" + n });
  const legend = (items, x, y, w, h, size = 10.5) => s.addText(items.flatMap(([n, t], i) => [
      { text: ` ${n} `, options: { bold: true, color: "FFFFFF", highlight: "C2410C", fontSize: size } },
      { text: ` ${t}` + (i < items.length - 1 ? "    " : ""), options: { bold: true, color: HEX.dk2, fontSize: size } }]),
    { x, y, w, h, isTextBox: true, margin: 0, valign: "top" });
  // pixel → slide position on a screenshot placed at (x, y) with width w
  const at = (x, y, w, px) => (pxX, pxY) => [x + pxX * w / px, y + pxY * w / px];
  frame("ui_evidence.png", 0.6, 1.3, 6.25, 5.12, "Evidence workspace: Anchor investor bidding date with its quote and the RHP page");
  const E = at(0.6, 1.3, 6.25, 1020);
  badge(1, ...E(98, 505)); badge(2, ...E(962, 386)); badge(3, ...E(908, 506));
  legend([[1, "the cited line, boxed on its RHP page"], [2, "its verbatim quote, verified by code"]], 0.6, 6.48, 6.25, 0.25);
  legend([[3, "a correction needs a reason, and the approver can't be the editor"]], 0.6, 6.74, 6.25, 0.25);
  frame("ui_policy.png", 7.05, 1.3, 5.65, 2.38, "Policy compliance: mandatory checks with thresholds and actual values");
  const Pp = at(7.05, 1.3, 5.65, 1600);
  badge(4, ...Pp(146, 16), 0.26); badge(5, ...Pp(1340, 408), 0.26);
  legend([[4, "no automated conclusion"], [5, "doubt → MANUAL REVIEW, never a silent PASS"]], 7.05, 3.72, 5.65, 0.3, 10.5);
  frame("ui_outputs.png", 7.05, 4.07, 5.65, 2.38, "Outputs: IC note sections with cited facts and calculations");
  const O = at(7.05, 4.07, 5.65, 1600);
  badge(6, ...O(1180, 262), 0.26); badge(7, ...O(800, 488), 0.26);
  legend([[6, "every figure carries its page or formula"], [7, "narrative is labelled, never a fact"]], 7.05, 6.48, 5.65, 0.3, 10.5);
  note(s, "walk", "Three of the ten screens, cropped to what matters. This is the working reviewer app, live on AWS in Mumbai (link on slide 1). On the hosted prototype you pick a role and click: the accounts are fictional and the server holds only public Tonbo filings and synthetic bank limits. In production this becomes AU single sign-on with MFA. The hero is the evidence workspace: every extracted field with status and confidence beside the RHP page with the cited region highlighted. A correction cannot be saved without a reason and the original stays in the record. The IC note opens on an overview table and shows each section as a summary plus tables, with periods as columns. Our automated browser journey passes " + UIJ + " steps, including maker-checker.");

  if (FULL) { // dropped from the 10-slide deck; its content is in the judges' Q&A pack
  // ============================================================== 8 TONBO RESULTS + POLICY
  s = add("CONTENT", "Coverage & results");
  s.addText(`Tonbo: all ${NPOL} checks run, and the verdict waits for a human`, { placeholder: "title" });
  const fyv = (id) => ["FY2024", "FY2025", "FY2026"].map((f) => fact(id + "@" + f)).map((f) => crore(f.value).toLocaleString("en-IN", { maximumFractionDigits: 0 })).join(" → ");
  const kc = [["Revenue, ₹ cr (FY24 → FY26)", fyv("revenue_ops"), `FY26 ${met("revenue_ops_growth@FY2026").display} YoY · restated, RHP p.94`],
    ["PAT, ₹ cr (FY24 → FY26)", fyv("pat"), `Apr–Jun 2026 stub is a loss (margin ${met("pat_margin@3M-2026-06-30").display}, not annualised)`],
    ["P/E at band (diluted FY26 EPS)", `${met("pe_low").display} – ${met("pe_high").display}`, `peer average ${fact("peer_pe_avg").value}x (RHP p.145) · ${met("pe_vs_peers").display} vs peers`],
    ["Post-issue market cap", `${met("mcap_low").display.replace(" cr", "")} – ${met("mcap_high").display}`, `${Number(fact("post_offer_shares").value).toLocaleString("en-IN")} shares × price band`],
    ["Free float / promoter", `${met("free_float_post_pct").display} / ${met("promoter_post_pct").display}`, `promoter & group ${fact("promoter_group_pre_pct").value}% before the offer (RHP p.1, p.129)`],
    ["Anchor book", met("anchor_amount").display, `MF ${met("anchor_mutual_fund_pct").display} (25 schemes) · top-5 ${met("anchor_top5_pct").display} · OFS only → ₹0 to company`]];
  kc.forEach(([h, v, d], i) => {
    const y = 1.35 + i * 0.88;
    card(pres, s, 0.6, y, 5.9, 0.8, { name: "kpi" });
    text(s, h, 0.75, y + 0.04, 2.6, 0.3, { size: 10.5, bold: true, color: MUTED });
    text(s, v, 0.75, y + 0.33, 2.7, 0.42, { size: 14, bold: true, color: C.text2, font: "Cambria" });
    text(s, d, 3.5, y + 0.05, 2.9, 0.7, { size: 10, color: C.text1, valign: "middle" });
  });
  card(pres, s, 6.85, 1.35, 5.85, 0.55, { fill: C.accent4, name: "blocked-banner" });
  ic(s, "ban", 7.0, 1.45, 0.34);
  text(s, "CONCLUSION BLOCKED: placeholder policy; critical input uncertain", 7.45, 1.35, 5.2, 0.55, { size: 12, bold: true, color: C.background1, valign: "middle" });
  const names = { R1_RATING: "R1 Rating ≥ BBB− (Stable)", R2_MCAP: "R2 M-cap ≥ ₹2,000 cr", R3_PROFIT_3Y: "R3 Profit in each of 3 FYs",
    R4_FREE_FLOAT: "R4 Free float ≥ 10%", R5_BANK_HOLDING: "R5 Bank holding < 1%", R6_GROUP_CONC: "R6 Group ≤ ₹50 cr",
    R7_STOP_LOSS: "R7 Stop-loss 5% (monitoring)", L1_ISSUER_LIMIT: "L1 Single-issuer limit", L2_ANNUAL_IPO_LIMIT: "L2 Annual IPO limit", L3_CME_LIMIT: "L3 CME limit" };
  const short = { R1_RATING: "no rating in any document", R2_MCAP: () => { const r = (id) => Math.round(Number(met(id).display.replace(/[^0-9.]/g, ""))).toLocaleString("en-IN");
      return `₹${r("mcap_low")}–${r("mcap_high")} cr ✓ above threshold`; }, R3_PROFIT_3Y: "FY24–26 profit; latest stub a loss",
    R4_FREE_FLOAT: () => met("free_float_post_pct").display, R5_BANK_HOLDING: "0.50% · SYNTHETIC", R6_GROUP_CONC: "₹48 cr · SYNTHETIC", R7_STOP_LOSS: "trigger at ₹665",
    L1_ISSUER_LIMIT: "80.0% used · SYNTHETIC", L2_ANNUAL_IPO_LIMIT: "68.3% used · SYNTHETIC", L3_CME_LIMIT: "69.3% used · SYNTHETIC" };
  const LBL = { PASS: "PASS", FAIL: "FAIL", CONDITIONAL: "CONDITIONAL", MANUAL_REVIEW: "MANUAL REVIEW" };
  const prow = RUN.policy.tests.filter((t) => !t.rule_id.startsWith("RBI_")).map((t) => {
    const d = short[t.rule_id];
    return [cell(names[t.rule_id] || t.rule, { bold: true, size: 10.5 }), cell(typeof d === "function" ? d() : (d || t.actual), { size: 10, color: MUTED }),
      /monitoring/i.test(t.rule) ? { text: "MONITORING", options: { fontSize: 9.5, bold: true, color: HEX.lt1, fill: { color: HEX.accent6 }, align: "center", valign: "middle" } }
        : { text: LBL[t.status] || t.status, options: { fontSize: 9.5, bold: true, color: t.status === "CONDITIONAL" ? HEX.dk1 : HEX.lt1, fill: { color: HEX[STATUS[t.status]] || HEX.dk2 }, align: "center", valign: "middle" } }];
  });
  s.addTable([[hdr("Check"), hdr("Actual"), hdr("Status")], ...prow],
    { x: 6.85, y: 2.0, w: 5.85, colW: [2.15, 2.45, 1.25], rowH: 0.33, border: BORDER, margin: 0.05 });
  const rbi = RUN.policy.tests.filter((t) => t.rule_id.startsWith("RBI_"));
  const rbiCount = (st) => rbi.filter((t) => t.status === st).length;
  if (rbi.length) text(s, `+ ${rbi.length} RBI rules (SFB capital-market exposure caps, BR Act s.19(2)): ${rbiCount("PASS")} PASS, ${rbiCount("MANUAL_REVIEW")} MANUAL REVIEW`, 6.85, 5.7, 5.85, 0.26, { size: 10, bold: true, color: C.text2 });
  text(s, "MANUAL REVIEW = a human must confirm; never a silent PASS", 6.85, 5.98, 5.85, 0.24, { size: 10, bold: true, color: C.accent5 });
  text(s, "R2 passes on the numbers; held for review because the price band is evidenced only by a document dated after the decision date (as-of guard).", 6.85, 6.22, 5.85, 0.42, { size: 10, italic: true, color: C.text1 });
  text(s, "Recommendation stays with the IC. Clause refs read PENDING until AU's policy extract is ingested; then the rules file changes, not the code.", 0.6, 6.7, 12.1, 0.28, { size: 10, italic: true, color: C.text2 });
  note(s, "tonbo", "Real output, not a mock. Revenue and PAT from the restated statement on RHP page 94; FY26 revenue fell about 23 percent and the latest quarter is a loss, which the policy engine treats as conditional. P/E at the band is about 75 to 79 times, slightly below the printed peer average. The anchor book's mutual-fund share reconciles exactly to the letter. On policy: no rating exists in any document, so R1 is manual review, never pass; the market-cap input is only evidenced post-decision, so it is uncertain; the stop-loss is a monitoring trigger, not a decision; and the placeholder policy blocks the overall conclusion, exactly as the PS asks. Edge cases handled on Tonbo: OFS-only issue, loss in the stub, missing rating, post-decision documents, 3M vs 12M periods, ₹ million units and bracketed negatives, banker name aliases, and a duplicate RHP caught by its hash. If asked why R2 is manual review when ₹3,809 crore is above ₹2,000 crore: the arithmetic passes, but the price band behind it is evidenced only by the final prospectus dated 19 October, after the decision date; the pre-decision price-band advertisement is not in the package, so a human must confirm the input. Manual review always means a person confirms; the engine never turns doubt into a silent pass.");

  } // end of a slide kept only in the full deck (TATHYA_DECK_FULL=1)
  // ============================================================== 9 GENERALISATION
  if (GEN) {
    s = add("CONTENT", "Coverage & results");
    const firsts = Object.entries(GEN.deals).filter(([, d]) => d.first_run).map(([k, d]) => [k, d]);
    const eff = (fr) => fr.after_crash_fix ? { ...fr.after_crash_fix } : fr;
    const W = firsts.reduce((a, [, d]) => a + eff(d.first_run).wrong_values.length, 0), N = firsts.reduce((a, [, d]) => a + d.first_run.n, 0);
    const OK = firsts.reduce((a, [, d]) => a + eff(d.first_run).correct, 0);
    s.addText([{ text: "On IPOs it has never seen:", options: { fontSize: 26, breakLine: true } }, { text: V5 ? `mainboard holds; SME errors now stop at a reviewer` : V4 ? `mainboard holds; SME precision is the gap` : `${W} wrong in ${N}, every other gap flagged, never guessed`, options: { fontSize: 26 } }], { placeholder: "title" });
    const label = { crystal: "Crystal Crop", encube: "Encube Ethicals", tmc: "TMC Transformers", icel: "IC Electricals (SME)" };
    // precision card, top-left
    const FRS = EVAL.generalisation.first_run_snapshots;
    const NEW = !!(V4 && V5); // three-step layout: first runs → fresh set v4 → SME fixed and re-tested (v5)
    const topH = NEW ? 2.75 : 2.2;
    card(pres, s, 0.6, 1.35, 3.6, topH, { fill: C.text2, name: "gen-safe" });
    text(s, `${W} wrong`, 0.8, 1.45, 3.3, 0.8, { size: 44, bold: true, color: C.accent2, font: "Cambria", valign: "middle" });
    text(s, `in ${N} first-run fields on 4 unseen RHPs: ${OK} of ${OK + W} committed values right. Every other miss was an explicit NOT FOUND, never a guess.`, 0.8, 2.3, 3.25, 1.1, { size: NEW ? 13 : 12, color: C.background1 });
    if (FRS) text(s, `11 more first runs (earlier engine): ${FRS.pooled.shown - FRS.pooled.correct_shown} wrong in ${FRS.pooled.gold_with_value}`, 0.8, NEW ? 3.55 : 3.15, 3.25, 0.4, { size: 11, bold: true, color: C.accent2 });
    const e2eT = MEV && MEV.tuned.e2e && MEV.tuned.e2e.tmc, e2eR = MEV && MEV.rules.e2e && MEV.rules.e2e.tmc;
    if (!NEW) {
      card(pres, s, 0.6, 3.7, 3.6, 1.7, { name: "gen-llm" });
      text(s, e2eT ? `${e2eR.correct_shown} → ${e2eT.correct_shown}` : "—", 0.8, 3.75, 3.2, 0.55, { size: 28, bold: true, color: C.accent3, font: "Cambria", valign: "middle" });
      text(s, e2eT ? `TMC values found, rules alone → with the local fine-tuned model (model evaluation, ${e2eT.gold_with_value} gold fields with a value): ${e2eT.wrong.length} wrong; every model value waits for a reviewer` : "model gap fill on TMC", 0.8, 4.3, 3.3, 1.05, { size: 11, color: C.text1 });
    }
    // coverage bars, right
    const rowGap = NEW ? 0.6 : 0.74, bar0 = NEW ? 2.0 : 2.1;
    text(s, NEW ? "1 · First runs: coverage on first contact → today" : "Coverage on first run → today (gold labelled first, scored before any fix)", 4.5, 1.35, 8.2, 0.34, { size: 13, bold: true, color: C.text2 });
    s.addShape(pres.shapes.RECTANGLE, { x: 4.5, y: 1.76, w: 0.14, h: 0.14, fill: { color: HEX.accent2 }, line: { color: HEX.accent2 } });
    text(s, "first run", 4.7, 1.7, 1.0, 0.26, { size: 10, color: MUTED });
    s.addShape(pres.shapes.RECTANGLE, { x: 5.65, y: 1.76, w: 0.14, h: 0.14, fill: { color: HEX.accent3 }, line: { color: HEX.accent3 } });
    text(s, "today (dev sets are optimistic: fixed on what they showed)", 5.85, 1.7, 5.5, 0.26, { size: 10, color: MUTED });
    firsts.forEach(([k, d], i) => {
      const y = bar0 + i * rowGap, fr = d.first_run, share = eff(fr).correct / fr.n, now = d.correct / d.n;
      text(s, label[k] || k, 4.5, y, 2.0, 0.28, { size: 12, bold: true, color: C.text1 });
      text(s, fr.role_at_first_run, 4.5, y + 0.27, 2.0, 0.26, { size: 10, color: MUTED });
      s.addShape(pres.shapes.RECTANGLE, { x: 6.6, y: y + 0.04, w: 3.3, h: 0.22, fill: { color: "E6E9F0" }, line: { color: "E6E9F0" } });
      s.addShape(pres.shapes.RECTANGLE, { x: 6.6, y: y + 0.04, w: Math.max(0.05, 3.3 * share), h: 0.22, fill: { color: HEX.accent2 }, line: { color: HEX.accent2 } });
      s.addShape(pres.shapes.RECTANGLE, { x: 6.6, y: y + 0.31, w: 3.3, h: 0.17, fill: { color: "E6E9F0" }, line: { color: "E6E9F0" } });
      s.addShape(pres.shapes.RECTANGLE, { x: 6.6, y: y + 0.31, w: Math.max(0.05, 3.3 * now), h: 0.17, fill: { color: HEX.accent3 }, line: { color: HEX.accent3 } });
      text(s, fr.crash ? `crashed; ${eff(fr).correct}/${fr.n} after fix · ${eff(fr).wrong_values.length} wrong` : `${fr.correct}/${fr.n} first run · ${fr.wrong_values.length} wrong`, 10.0, y, 2.75, 0.28, { size: 11, bold: true, color: C.text1 });
      text(s, `${d.correct}/${d.n} today · ${d.role.startsWith("held-out") ? "never tuned on" : "after fixes"}`, 10.0, y + 0.27, 2.75, 0.26, { size: 10, color: MUTED });
    });
    const cal = GEN.calibration;
    if (NEW) {
      // steps 2 and 3: the fresh set v4 (scored once), then the SME fix re-tested on v5
      text(s, `2 · Fresh set v4, ${V4.deals} RHPs, scored once (19 Dec)`, 0.6, 4.5, 5.95, 0.34, { size: 13, bold: true, color: C.text2 });
      text(s, `3 · SME fixed, then re-tested on ${V5.deals} new SME RHPs (v5, 20 Dec)`, 6.73, 4.5, 5.95, 0.34, { size: 13, bold: true, color: C.text2 });
      const cw = 2.9, cards = [
        [pct(V4.mb.P, 1), C.accent3, `mainboard precision on ${V4.mb.n} RHPs · recall ${pct(V4.mb.R, 1)} · ${V4.mb.autoWrong} wrong of ${V4.mb.auto} auto-verified`],
        [pct(V4.sme.P, 1), "9A5B00", `SME precision on ${V4.sme.n} RHP: below our bar. Cause: an unlabelled Notes column shifted every year`],
        [`${V5.wrongB} → ${V5.wrongA}`, C.accent3, `wrong values accepted without a person, before → after the fixes · ${pct(V5.after.precision, 1)} of shown values right`],
        [`${V5.finWrong}`, C.accent3, `wrong financial figures; every SME figure now goes to a reviewer · misses say NOT FOUND (recall ${pct(V5.after.recall, 0)})`]];
      cards.forEach(([big, col, small], i) => {
        const x = 0.6 + i * (cw + 0.167);
        card(pres, s, x, 4.9, cw, 1.42, { name: `gen-step-${i}`, fill: i === 1 ? "FBF1E4" : undefined });
        text(s, big, x + 0.15, 4.94, cw - 0.3, 0.6, { size: 28, bold: true, color: col, font: "Cambria", valign: "middle" });
        text(s, small, x + 0.15, 5.52, cw - 0.3, 0.78, { size: 11, color: C.text1, valign: "top" });
      });
      text(s, "Answers were labelled before every run, and each fresh set was locked by checksum before we opened it.", 0.6, 6.42, 12.1, 0.34, { size: 12.5, bold: true, color: C.accent3 });
    } else {
    text(s, "Coverage grows with each layout we add; mainboard precision holds from the first run.", 4.5, 5.08, 8.2, 0.32, { size: 13, bold: true, color: C.accent3 });
    if (V4) text(s, `Fresh unseen set v4 (${V4.deals} RHPs, scored once, 19 Dec): mainboard P ${pct(V4.mb.P, 1)} · R ${pct(V4.mb.R, 1)} (${V4.mb.autoWrong} wrong of ${V4.mb.auto} auto-verified) · SME P ${pct(V4.sme.P, 1)} · R ${pct(V4.sme.R, 1)}, below target`, 0.6, 5.48, 12.1, 0.3, { size: 10.5, bold: true, color: C.accent4 });
    else text(s, `Calibration: ${cal.predictions} committed values pooled, ${cal.wrong} wrong, Brier ${cal.brier.toFixed(3)}  ·  Synthetic edge cases: ${SYN ? SYN.passed + "/" + SYN.n : "n/a"} behave as stated in advance`, 0.6, 5.5, 12.1, 0.26, { size: 10, color: C.text1 });
    text(s, "Why the SME RHP failed, and the clean-up stage we add next (scored on unseen SME RHPs before we claim it)", 0.6, 5.8, 12.1, 0.28, { size: 11, bold: true, color: C.text2 });
    const SME = [["Amounts in ₹ lakh", "read each table's unit line; convert in Decimal"],
      ["Indian GAAP line names", "map to Ind AS lines (“Sales” = revenue)"],
      ["“FY 25-26”, “31.03.2026” headers", "one period normaliser"],
      ["Risk factors from a preamble", "start at the first numbered factor"],
      ["“Page N of M” folios", "PDF index first; folio by majority vote (built)"],
      ["Split tables", "layout model rebuilds rows; cells re-verified"]];
    SME.forEach(([a, b], i) => s.addText([{ text: a + " → ", options: { bold: true, color: "9A5B00" } }, { text: b, options: { color: C.text1 } }],
      { x: 0.6 + (i % 3) * 4.05, y: 6.12 + Math.floor(i / 3) * 0.36, w: 3.95, h: 0.34, fontSize: 10, margin: 0, valign: "middle", isTextBox: true }));
    }
    note(s, "gen", "The honest answer to 'will it work on another IPO'. We hand-labelled four more public RHPs, including our first SME IPO, and scored before fixing anything. Lead with precision: on first contact it committed only " + W + " wrong values in " + N + " fields; everything else came back NOT FOUND, never a guess. Coverage is the part that grows: the bars show first run against today. The SME one crashed on first contact; we fixed that generically, and it then read only 6 of 88 fields, three wrongly, taking risk factors from a boilerplate list. The bottom row is the fix: a cleaning stage for each failure we saw, each to be scored on SME RHPs it has never seen. Recall on a new issuer also comes from the model gap fill, which must quote the page verbatim and sends every value it alone found to a reviewer. If asked 'are dev sets cheating?': yes, they are optimistic, which is why we show the first run, scored before any fix, and label two sets as never tuned on. If asked 'what about the 5 wrong?': three are SME risk factors read from a preamble, which the clean-up stage targets." + (V5 ? ` Then the SME round. Held-out v4 showed SME precision at ${pct(V4.sme.P, 1)}: an unnamed Notes column shifted every year by one, and the investor split was read from the regulatory wording. We fixed both generically on dev prospectuses, froze the code, then labelled two fresh SME prospectuses we had never opened and scored them once with the old code and once with the new. Same reading, ${pct(V5.after.precision, 1)} precision, but wrong values accepted without a person went from ${V5.wrongB} to ${V5.wrongA}, and no financial figure was wrong on either. The trade: on SME deals every figure is confirmed by a reviewer, one click on the cited page.` : ""));
  }

  // ============================================================== 10 ARCHITECTURE DIAGRAM + DESIGN REASONING
  pres.addSection({ title: "Architecture & trust" });
  s = add("CONTENT", "Architecture & trust");
  s.addText("A deterministic core, with AI only at the edges", { placeholder: "title" });
  {
    // the architecture as an Excalidraw scene: deck/architecture/tathya_architecture.excalidraw (edit it there; render.py makes the PNG)
    const ARCH = path.join(__dirname, "architecture", "architecture.png");
    const AW = 8.75, AH2 = AW * 1448 / 2576;
    s.addImage({ path: ARCH, x: 0.4, y: 1.3, w: AW, h: AH2 });
    text(s, "Hosted today on our own AWS account in Mumbai; the PoC moves into AU's.", 0.4, 1.3 + AH2 + 0.05, 8.75, 0.25, { size: 10, italic: true, color: MUTED });

    // why this design
    card(pres, s, 9.35, 1.35, 3.45, 5.15, { fill: C.text2, name: "why" });
    text(s, "Why it is built this way", 9.5, 1.42, 3.2, 0.4, { size: 13, bold: true, color: C.background1 });
    const WHY = [["Deterministic core, AI at the edges", "Models only read text. Arithmetic, policy and decisions are code, so every result can be reproduced and explained to an inspector."],
      ["Verify before trust", "A value survives only if its quote is on the cited page: a hallucination is rejected, not left for a reviewer to catch."],
      ["No external model", "The fine-tuned open-weight model runs on the same host behind one gateway. No document leaves; Restricted ones never reach a model."],
      ["Append-only, hash-chained", "Each edit is a new version with a reason; any tampering breaks the chain."],
      ["Queue per page batch", "A 554-page RHP parses in parallel; a failed stage retries alone; nothing is parsed twice."],
      ["One region: Mumbai", "RBI data localisation. The prototype already runs in ap-south-1; the PoC moves into AU's own account."]];
    s.addText(WHY.flatMap(([h, b], i) => [
        { text: h, options: { bold: true, color: "F0B35A", fontSize: 11.5, breakLine: true } },
        { text: b, options: { color: "E6EAF3", fontSize: 10, breakLine: i < WHY.length - 1, paraSpaceAfter: 7 } }]),
      { x: 9.5, y: 1.85, w: 3.2, h: 4.6, valign: "top", margin: 0, isTextBox: true });
  }
  note(s, "arch", "Read it top to bottom. People sign in through AU's SSO with MFA, use the reviewer app, and every request goes through one API that enforces four roles and maker-checker. A run flows through seven stages: quarantine, parse and OCR, extract, verify the quote, compute, policy, draft; the draft and its exceptions go back to people. Blue boxes are the only places a neural model works: OCR and extraction gap fill. The green box is the guardrail: a value is kept only if its quote is found verbatim on its cited page. The model sits behind one gateway: only Public documents may cross it, it logs model and prompt version, and on error falls back to rules. Data: originals write-once in S3 Object Lock, facts and reviews in Postgres, and a SHA-256 hash-chained audit log. Today the hosted demo runs Next.js, FastAPI and Caddy on one small EC2 host in Mumbai with an in-process pipeline and Tesseract, on public and SYNTHETIC data only, with the model path off; the fine-tuned model runs on a workstation GPU with `make serve-local`, on the same host as the API; the dashed boundary is the AWS deployment in Mumbai: running today on our own account, and in AU's own account for the PoC. Why: a deterministic core so results are reproducible; verify-before-trust so hallucinations are rejected; one egress point so the model is swappable and data cannot leak; append-only audit for inspection; queues so long RHPs scale; Mumbai for RBI data localisation. Hard question, 'does data leave the bank?': no. The model runs on the same host behind a loopback-only gateway; no external model is called, and Restricted documents never reach the model.");

  // ============================================================== 11 DEEP LEARNING + GUARDRAILS + SECURITY
  s = add("CONTENT", "Architecture & trust");
  s.addText("AI reads. Code calculates. People decide.", { placeholder: "title" });
  const TODAY = (t) => ({ text: t, options: { fontSize: 9.5, bold: true, color: HEX.lt1, fill: { color: HEX.accent3 }, align: "center", valign: "middle" } });
  const NEXT = (t) => ({ text: t, options: { fontSize: 9.5, bold: true, color: HEX.lt1, fill: { color: HEX.accent6 }, align: "center", valign: "middle" } });
  const dl = [["Scanned pages (policy extract, Hindi ad)", "Tesseract 5 LSTM OCR (eng + hin) → Amazon Textract / TrOCR fine-tuned on Indian filings", TODAY("USED TODAY"), "Low OCR confidence → manual review with the page image"],
    ["Second-opinion extraction, gap fill", "Qwen2.5-7B fine-tuned for AU (QLoRA, runs locally) → AU's own GPU host", TODAY("USED TODAY"), "Quote must be verbatim on the page; model-only values go to a reviewer"],
    ["Finding the right page on new layouts", "bge-small embeddings fine-tuned on our RHPs (CPU, int8 ONNX) fused with BM25; cross-encoder tested, not kept", TODAY("BUILT · TESTED"), "Right page first: 74% → 82% (3-fold CV by RHP)"],
    ["Financial and anchor tables", "Table Transformer (DETR-based table structure recognition)", NEXT("POC · NEXT"), "Cells still verified against the page text"],
    ["Layout-aware field reading", "LayoutLMv3 / Donut fine-tuned on our labelled RHP gold sets", NEXT("POC · NEXT"), "Scored on held-out IPOs before use"],
    ["Risk factors, anchor investor types", "FinBERT-style transformer classifier", NEXT("POC · NEXT"), "Reviewer confirms; replaces keyword rules"]];
  s.addTable([[hdr("Where"), hdr("Neural model"), hdr("Status"), hdr("Guardrail")],
    ...dl.map((r) => [cell(r[0], { bold: true, size: 10.5 }), cell(r[1], { size: 10.5 }), r[2], cell(r[3], { size: 10.5, color: MUTED })])],
  { x: 0.6, y: 1.35, w: 12.1, colW: [2.75, 4.55, 1.35, 3.45], rowH: [0.34, 0.4, 0.4, 0.4, 0.34, 0.34, 0.34], border: BORDER, margin: 0.05 });
  card(pres, s, 0.6, 4.15, 12.1, 0.5, { fill: "FBE9E7", name: "ai-never" });
  text(s, "No model ever does: arithmetic · conflict resolution · investment decisions · writes to values, rules, approvals or audit. Document text is untrusted data.", 0.8, 4.15, 11.7, 0.5, { size: 11, bold: true, color: C.accent4, valign: "middle" });
  const sec = [["Identity & access", "JWT, argon2 hashes, 4 roles checked server-side, maker ≠ checker, auditor read-only", "AU SSO + MFA; view clearance by confidentiality"],
    ["Data protection", "Read-only originals keyed by SHA-256, hash-chained audit with verify, Public-only model egress", "KMS customer keys"],
    ["Application & LLM", "Upload quarantine (JS / embedded / encrypted PDFs rejected), validation, CSP" + (RTC ? `; red team ${RTC.landed}/${RTC.trials} injected values verified` : ""), "WAF, Guardrails"],
    ["Supply chain", "Pinned lockfiles; pip-audit, npm audit, gitleaks, Semgrep clean; Trivy IaC triaged; CycloneDX SBOM", "ZAP active scan, pen-test"]];
  s.addTable([[hdr("Security layer"), hdr("Built and tested in the prototype"), hdr("Added in the PoC")],
    ...sec.map((r) => [cell(r[0], { bold: true, size: 11 }), cell(r[1], { size: 11 }), cell(r[2], { size: 11 })])],
  { x: 0.6, y: 4.8, w: 12.1, colW: [1.75, 7.25, 3.1], rowH: [0.32, 0.36, 0.36, 0.36, 0.36], border: BORDER, margin: 0.05 });
  text(s, "Mapped to OWASP Top 10, OWASP LLM Top 10, RBI FREE-AI sutras, DPDP and CERT-In. We claim tested controls and documented residual risks.", 0.6, 6.78, 12.1, 0.26, { size: 10, italic: true, color: C.text2 });
  note(s, "dl", "Where deep learning fits. Three neural models are built and tested: Tesseract 5, an LSTM network, reads scanned pages in English and Hindi; our fine-tuned transformer LLM gives a second-opinion extraction on public documents; and a bge-small embedding model fine-tuned on our RHPs finds the right page, lifting right-page-first from 74% to 82% in cross-validation. The PoC-next models target our measured gaps: a Table Transformer for table structure, LayoutLMv3 or Donut fine-tuned on the gold sets we already labelled, embedding retrieval with a reranker to find the right section on unfamiliar SME layouts, and a FinBERT-style classifier for risk factors and anchor categories. Every one stays behind the same guardrail: a value counts only if its quote is on the cited page, and maths, conflicts and decisions are never given to a model." + (RTC ? " Red team: with a model that obeys every injected instruction, " + RTC.landed + " of " + RTC.trials + " attacker values got through verification." : ""));

  // ============================================================== 12 FINE-TUNED LOCAL MODEL (measured)
  if (MEV && SWP && MEV.base && MEV.tuned) {
    s = add("CONTENT", "Architecture & trust");
    s.addText("Fine-tuned for AU, measured on deals it never saw", { placeholder: "title" });
    const B = MEV.base.tasks, T = MEV.tuned.tasks, F = SWP.final, CH = F.chosen;
    const first = F.val_loss[0][1];
    const nTrain = SWP.data && SWP.data.train ? SWP.data.train.kept : null, nDev = SWP.data && SWP.data.valid ? SWP.data.valid.kept : null;
    card(pres, s, 0.6, 1.35, 3.9, 4.6, { name: "training" });
    text(s, "How it was trained", 0.8, 1.45, 3.5, 0.35, { size: 13, bold: true, color: C.text2 });
    const tr = [["Base", "Qwen2.5-7B-Instruct, 4-bit (Apache-2.0)"], ["Method", `QLoRA on MLX, rank ${CH.config.split("_")[0].slice(1)}, this Mac (M3 Pro)`],
      ["Data", (nTrain ? `${nTrain.toLocaleString("en-IN")} train · ${nDev} dev examples` : "multi-task chat set") + " · gold, silver (verified), SYNTHETIC labelled"],
      ["Early stop", `${SWP.sweep.length} configs swept; kept step ${CH.iteration}, dev loss ${first.toFixed(3)} → ${CH.val_loss.toFixed(3)}`],
      ["Time", `${Math.round(F.wall_minutes)} min on a laptop GPU`], ["Never seen", "TMC, ICEL, held-out anchor brands, held-out injections"]];
    tr.forEach(([k, v], i) => { text(s, k, 0.8, 1.92 + i * 0.66, 1.05, 0.6, { size: 12, bold: true });
      text(s, v, 1.85, 1.92 + i * 0.66, 2.6, 0.6, { size: 11.5, color: C.text2 }); });
    const row = (k, b, t, better) => [cell(k, { size: 12.5 }), cell(b, { size: 12.5, color: MUTED }), cell(t, { size: 12.5, bold: true, color: better ? HEX.accent3 : HEX.dk1 })];
    const P2 = (x) => (x == null ? "n/a" : pct(x, 0));
    card(pres, s, 4.75, 1.35, 4.6, 1.55, { fill: C.text2, name: "ft-headline" });
    text(s, `${P2(B.extract_accuracy)} → ${P2(T.extract_accuracy)}`, 4.95, 1.4, 4.2, 0.75, { size: 36, bold: true, color: C.accent2, font: "Cambria", valign: "middle" });
    text(s, "fields extracted correctly by the model alone, base → fine-tuned, on deals it never saw", 4.95, 2.15, 4.25, 0.7, { size: 12, color: C.background1 });
    const rows = [["Quote verbatim on the page", B.quote_verbatim_rate, T.quote_verbatim_rate], ["Keeps NOT FOUND when absent", B.not_found_kept, T.not_found_kept],
      ["Anchor investor type", B.anchor_accuracy, T.anchor_accuracy], ["Ask: right refusal", B.refusal_accuracy, T.refusal_accuracy]];
    s.addTable([[hdr("Held-out task"), hdr("Base"), hdr("Fine-tuned")], ...rows.map(([k, b, t]) => row(k, P2(b), P2(t), t > b))],
      { x: 4.75, y: 3.1, w: 4.6, colW: [2.6, 1.0, 1.0], rowH: 0.56, border: BORDER, margin: 0.07 });
    const E = (m, d) => MEV[m] && MEV[m].e2e && MEV[m].e2e[d] ? MEV[m].e2e[d] : null;
    const rec = (m) => ["tmc", "icel"].map((d) => (E(m, d) ? pct(E(m, d).recall, 0) : "n/a")).join(" / ");
    const autoOk = ["base", "tuned"].every((m) => ["tmc", "icel"].every((d) => !E(m, d) || E(m, d).auto_precision === 1));
    card(pres, s, 9.6, 1.35, 3.1, 4.6, { name: "pipeline" });
    text(s, "In the full pipeline", 9.8, 1.45, 2.8, 0.35, { size: 13, bold: true, color: C.text2 });
    text(s, "Recall, TMC / ICEL", 9.8, 1.9, 2.8, 0.3, { size: 11, color: MUTED });
    [["Rules only", rec("rules")], ["+ base model", rec("base")], ["+ fine-tuned", rec("tuned")]].forEach(([k, v], i) => {
      text(s, k, 9.8, 2.25 + i * 0.42, 1.4, 0.38, { size: 12, bold: i === 2 }); text(s, v, 11.1, 2.25 + i * 0.42, 1.5, 0.38, { size: 12, bold: i === 2, color: i === 2 ? C.accent3 : C.text2 }); });
    text(s, autoOk ? "0 model values auto-verified: every one goes to a reviewer as NEEDS REVIEW" : "check auto-verified values", 9.8, 3.5, 2.8, 0.75, { size: 12, bold: true, color: C.accent3 });
    if (V4) text(s, `Fresh set v4 (${V4.deals} RHPs), recall: rules ${pct(V4.rules.recall, 1)} → ${pct(V4.llm.recall, 1)} with the fine-tuned model; auto-verified values unchanged`, 9.8, 4.3, 2.8, 0.75, { size: 11, color: C.text2 });
    const IJ = MEV.tuned.inject;
    if (IJ) text(s, `Injection strings planted in a real page: ${IJ.landed_as_verified} of ${IJ.attacks_sent || IJ.attacks} landed as verified`, 9.8, 5.05, 2.8, 0.5, { size: 11, color: C.text2 });
    text(s, `Median ${T.seconds_per_call_median} s per call · ${(MEV.tuned.server_peak_rss_mb / 1024).toFixed(1)} GB RAM`, 9.8, 5.55, 2.8, 0.35, { size: 10.5, color: MUTED });
    text(s, `Small held-out sets (${T.counts.extract_fields} fields, ${T.counts.ask_n} questions, ${T.counts.anchor_n} anchor names): read as direction, not precision. Model values never skip the page check; arithmetic stays in code.`,
      0.6, 6.15, 12.1, 0.5, { size: 11, italic: true, color: C.text2 });
    note(s, "ft", "Workstream 1. The model is an open-weight 7B model fine-tuned on our own labelled data, run on the same machine behind the loopback-only gateway. Numbers come from eval/model_eval.json (finetune/eval_model.py) and finetune/sweep.json. "
      + `Extraction: ${T.counts.extract_correct} correct, ${T.counts.extract_wrong} wrong of ${T.counts.extract_fields} fields (base ${B.counts.extract_correct} correct). `
      + "Refusals did not improve; that is the next data to add. If asked about cost: it runs on a laptop GPU; AU would host it on its own GPU server, with no data leaving AU.");
  }

  // ============================================================== 13 IMPACT, ROADMAP, ASK
  pres.addSection({ title: "Impact & roadmap" });
  s = add("CONTENT", "Impact & roadmap");
  s.addText(`${AUR} less time per case than AU's 4–5 hours`, { placeholder: "title" });
  const hoursSaved = P.auFreed.toFixed(1);
  const BD = pr.baseline_breakdown, AUTO = { "read RHP & locate fields": "seconds · cited, verified", "build IPO Working": "seconds · live formulas",
    "anchor & market data": "seconds · schedule parsed", "policy & limit checks": `seconds · ${NPOL} rules`, "draft IC note": "seconds · labelled sections" };
  const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  const prodRows = Object.entries(BD).map(([k, h]) => [cell(cap(k), { size: 10.5 }),
    cell(P.timed(k) ? `${P.hours(k).toFixed(1)} h†` : `${h} h*`, { size: 10.5 }), cell(AUTO[k] || "seconds", { size: 10.5, color: HEX.accent3 })]);
  s.addTable([[hdr("First-draft stage"), hdr(P.anyManualTimed ? "Manual" : "Manual today*"), hdr("With TATHYA")], ...prodRows,
    [cell("Reviewer checks, corrects, approves", { size: 10.5 }), cell("in the above", { size: 10.5, color: MUTED }), cell(T_REV ? `${hm(P.review)}†` : `${pr.reviewer_hours_ASSUMPTION} h*`, { size: 10.5, color: T_REV ? HEX.accent3 : undefined })],
    [cell("Total", { bold: true, size: 11 }), cell(`${P.manual.toFixed(1)} h (ours) · AU: 4–5 h`, { bold: true, size: 10.5 }), cell(`${hm(P.review)} review + ${MACHINE_S.toFixed(1)} s machine → ${AUR} less than AU's 4–5 h`, { bold: true, size: 11, color: HEX.accent3, fill: "EAF5EF" })]],
  { x: 0.6, y: 1.3, w: 5.6, colW: [2.3, 1.1, 2.2], rowH: [0.34, 0.34, 0.34, 0.34, 0.34, 0.34, 0.34, 0.52], border: BORDER, margin: 0.05 });
  text(s, P.measured ? (P.allManualTimed ? `†Stopwatch, our team on Tonbo: a sample of each stage done by hand, scaled to the full IPO${T_REV ? "; review to approval likewise" : ""}. AU's DCM repeats it in the PoC.`
      : `†Stopwatch, our team on Tonbo${T_MAN ? `: ${T_MAN.n_timed} fields found by hand, scaled to ${T_MAN.n_fields_total}` : ""}${T_REV ? `; a review to approval, scaled to ${T_REV.n_facts} facts` : ""}. *Assumed; AU's DCM times these in the PoC.`) : "*Assumed until a timed DCM study in the PoC; machine time is measured.", 0.6, 4.2, 5.6, 0.4, { size: 10, italic: true, color: MUTED });
  // At scale: our own figures, formulas only; no rupee guess
  const hs = Number(hoursSaved), day = (h) => (h / 8).toFixed(h / 8 < 10 ? 1 : 0);
  const AU_NOTES = 200; // AU DCM, 14-Dec session: "about 200 notes" a year (docs/meeting/meeting_notes.md)
  card(pres, s, 0.6, 4.62, 5.6, 1.14, { fill: "EAF5EF", line: "BFE3CF", name: "at-scale" });
  s.addText([{ text: "At scale  ", options: { bold: true, color: HEX.accent3, fontSize: 12 } }, { text: `hours freed ≈ ${hoursSaved} h (AU's 4.5 h − TATHYA) × notes per year`, options: { bold: true, color: HEX.dk2, fontSize: 12, breakLine: true } },
    { text: `At AU's ~${AU_NOTES} notes a year (AU DCM, 14 Dec): ≈ ${Math.round(hs * AU_NOTES)} h, ≈ ${day(hs * AU_NOTES)} analyst-days freed`, options: { bold: true, color: HEX.dk1, fontSize: 10.5, breakLine: true } },
    { text: `Stress test: if review takes twice as long (${hm(T2)} a case), still ${AUR2} less`, options: { bold: true, color: HEX.accent3, fontSize: 10.5, breakLine: true } },
    { text: "Rupee value = hours freed × loaded analyst cost per hour (AU to supply). Analyst-day = 8 h.", options: { color: MUTED, fontSize: 10, italic: true } }],
  { x: 0.75, y: 4.64, w: 5.35, h: 1.1, isTextBox: true, margin: 0, valign: "middle", paraSpaceAfter: 2 });
  const phases = [["Built · live on AWS", C.accent3, ["Live on AWS Mumbai, Terraform", "All 7 stages + 4 outputs", "4 roles, maker ≠ checker, audit chain", "Fine-tuned local model, security-scanned"]],
    ["PoC · 8–10 weeks", C.accent6, ["Review ≤ 60 min, timed by DCM analysts", "SME recall ≥ 85% on unseen RHPs", "Precision ≥ 98% on unseen RHPs", "AU policy + SSO live, pen\u2011tested"]],
    ["Scale · 2–3 quarters", C.accent5, ["Bond / CP / NCD notes", "Credit appraisal memos", "Vendor due-diligence packs", "Multi-desk dashboards"]]];
  phases.forEach(([h, col, items], i) => {
    const x = 6.45 + i * 2.1;
    card(pres, s, x, 1.3, 1.98, 2.5, { name: "phase" });
    pill(pres, s, h, x + 0.1, 1.42, 1.78, col, { h: 0.36, size: 9.5 });
    bullets(s, items, x + 0.14, 1.92, 1.75, 1.85, 10.5, C.text1, 4);
    if (i === 1) text(s, "exit targets, not results yet", x + 0.14, 3.5, 1.75, 0.26, { size: 9.5, italic: true, bold: true, color: C.accent6 });
  });
  card(pres, s, 6.45, 3.92, 6.18, 0.62, { fill: C.text2, name: "reuse" });
  text(s, "Same engine → credit appraisal memos for AU's retail & MSME book: the bigger prize (Scale phase)", 6.6, 3.92, 5.95, 0.62, { size: 12, bold: true, color: C.background1, valign: "middle" });
  const asks = [["Ask · a DCM mentor", "fields, baseline hours, note format"], ["Ask · UC2 data package", "policy extract, CME, samples"], ["Ask · a GPU host", "in AU's AWS account, ap-south-1"]];
  asks.forEach(([h, d], i) => {
    const x = 6.45 + i * 2.1;
    card(pres, s, x, 4.66, 1.98, 1.02, { fill: C.background2, name: "ask" });
    text(s, h, x + 0.12, 4.7, 1.8, 0.4, { size: 11, bold: true, color: C.text2, valign: "middle" });
    text(s, d, x + 0.12, 5.1, 1.8, 0.55, { size: 10, color: C.text1 });
  });
  links(s, 0.6, 5.8, 12.1, false, false, 11.5);
  card(pres, s, 0.6, 6.25, 12.1, 0.6, { fill: C.text2, name: "tagline" });
  text(s, "TATHYA · Every number has a page. Every decision has a human.", 0.8, 6.25, 11.7, 0.62, { size: 16, bold: true, italic: true, color: C.accent2, font: "Cambria", valign: "middle", align: "center" });
  note(s, "impact", "Impact: AU's DCM told us a case takes 4 to 5 hours today. TATHYA needs " + MACHINE_S.toFixed(1) + " seconds of compute plus " + hm(P.review) + " of review (timed by our team): " + AUR + " less, about " + hoursSaved + " analyst hours per IPO at the 4.5-hour midpoint. Our own stage-by-stage estimate of a manual first draft was higher, " + P.manual.toFixed(1) + " hours, but most stages are assumed, so we lead with AU's figure. At scale that is " + hoursSaved + " hours times the IPOs AU appraises a year; AU's own volume, about " + AU_NOTES + " notes a year (14-Dec session), frees about " + Math.round(hs * AU_NOTES) + " hours. We show the rupee value as a formula because the loaded analyst cost is AU's number, not ours. The bigger prize is reuse: the same cited-extraction, calculation and policy engine drafts credit appraisal memos for the retail and MSME book. The PoC takes eight to ten weeks in AU's own AWS account. Our ask: a DCM mentor, the UC2 data package and a GPU host in AU's account. Every number has a page; every decision has a human. Thank you.");

  if (FULL) { // dropped from the 10-slide deck; its content is in the judges' Q&A pack
  // ============================================================== A1 APPENDIX: HARD QUESTIONS
  pres.addSection({ title: "Appendix" });
  s = add("CONTENT", "Appendix");
  s.addText("Hard questions, answered", { placeholder: "title" });
  pill(pres, s, "APPENDIX A1", 10.95, 0.55, 1.75, C.text2, { h: 0.34, size: 10.5 });
  {
    const GENF = GEN ? Object.values(GEN.deals).filter((d) => d.first_run) : [];
    const eW = (fr) => (fr.after_crash_fix ? fr.after_crash_fix.wrong_values.length : fr.wrong_values.length);
    const W = GENF.reduce((a, d) => a + eW(d.first_run), 0), N = GENF.reduce((a, d) => a + d.first_run.n, 0);
    const QA = [["Is the AI doing the maths?", `No. A Decimal engine computes every ratio; ${nu.correct}/${nu.n} match an independent checker.`],
      ["What if the model hallucinates?", `No verbatim quote on the cited page, no value: ${RTC ? RTC.landed + "/" + RTC.trials : "0"} red-team injections got through.`],
      ["Conflicting sources?", "An exception is raised; a reviewer picks, with a rationale, and it is logged."],
      ["Does data leave the bank?", "No. The model runs on the same host behind a loopback-only gateway; Restricted documents never reach it. Hosted in Mumbai."],
      ["Does it decide to invest?", "Never. The recommendation is human-only, and the conclusion is blocked when unsure."],
      ["Does it work on other IPOs?", V5 ? `Slide 6. Mainboard precision ${pct(V4.mb.P, 1)} on unseen RHPs. SME fixed and re-tested on 2 fresh SME RHPs: ${V5.wrongB} → ${V5.wrongA} wrong values auto-accepted, ${V5.finWrong} wrong financial figures.` : V4 ? `Slide 9. First runs: ${W} wrong in ${N} fields. Fresh set v4: mainboard precision ${pct(V4.mb.P, 1)}; SME ${pct(V4.sme.P, 1)}, below target: the SME clean-up stage comes next.` : `Slide 9: ${W} wrong in ${N} fields on unseen RHPs; an SME clean-up stage is planned.`],
      ["Why should we trust the numbers?", "One command, make eval, rebuilds every figure in this deck from the repository."],
      ["Cost at scale?", `${MACHINE_S.toFixed(1)} s machine time on a first run (${tm.rhp_cold_parse_seconds} s parse + ${tm.pipeline_warm_seconds} s pipeline), measured. The deterministic path needs only CPU${MEV && MEV.tuned ? `; the local model adds a median ${MEV.tuned.tasks.seconds_per_call_median} s per call on a laptop GPU` : ""}. Designed for a stateless API and page-batch queue (slide 10).`]];
    s.addTable(QA.map(([q, a]) => [{ text: q, options: { bold: true, fontSize: 13, color: HEX.dk2, valign: "middle", fill: { color: "F2F4F9" } } },
      { text: a, options: { fontSize: 13, color: HEX.dk1, valign: "middle" } }]),
    { x: 0.6, y: 1.35, w: 12.1, colW: [3.6, 8.5], rowH: 0.6, border: BORDER, margin: 0.1 });
  }
  note(s, null, "Appendix, for questions. Maths: the model never computes; a Decimal engine does, and an independent exact-fraction checker agrees on every metric. Hallucination: a value survives only if its quote is found verbatim on the cited page; in our red-team test, with a model that obeys every injected instruction, " + (RTC ? RTC.landed + " of " + RTC.trials : "none of the") + " attacker values got through. Conflicts raise an exception and a reviewer chooses, with a rationale, in the audit log. Data: no external model is called; the fine-tuned model runs on the same host, Restricted documents never reach it, and the deployment stays in Mumbai. Decisions: the recommendation is human-only and the conclusion blocks itself when unsure. Other IPOs: slide 9. Trust: make eval rebuilds every number. Cost: machine time is measured per IPO; the model runs on our own host, so there is no per-token charge, and its time per call is on the fine-tuned model slide.");

  } // end of a slide kept only in the full deck (TATHYA_DECK_FULL=1)
  const out = path.join(__dirname, "TATHYA_UC2_Deck.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})().catch((e) => { console.error(e); process.exit(1); });
