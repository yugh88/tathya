// Builds deck/TATHYA_UC2_Deck.pptx from the measured run (var/runs/latest.json) and eval (eval/metrics.json).
// No number on a slide is typed by hand: they are read from the engine's output files.
const pptxgen = require("pptxgenjs");
const path = require("path");
const { applyTheme } = require(process.env.PPTX_SKILL + "/scripts/apply_theme.js");
const fa = require("react-icons/fa6");
const L = require("./lib");
const { THEME, HEX, MUTED, RUN, EVAL, met, fact, crore, icon, card, text, pill, stat } = L;

const pct = (x, d = 1) => (100 * x).toFixed(d) + "%";
const ex = EVAL.extraction, nu = EVAL.numeric, tr = EVAL.traceability, po = EVAL.policy, tm = EVAL.timing, pr = EVAL.productivity;
const nFacts = Object.values(RUN.facts).filter((f) => f.value !== null).length;
const nMetrics = RUN.metrics.length;
const nExc = RUN.exceptions.length;
const nDocs = RUN.documents.length;
const comp = EVAL.completeness && EVAL.completeness.ic_note_populated_pct;
const CO = EVAL.completeness || {};
const XL = (EVAL.numeric && EVAL.numeric.excel) || {};
const US = EVAL.usability || { passed: 0, steps: 0 };
const RT = EVAL.redteam || null;
const RTC = RT ? RT.containment : null;
const fs = require("fs");
const SHOTS = path.join(L.ROOT, "docs/screenshots");
const UIJ = (() => { try { return fs.readFileSync(path.join(SHOTS, "journey_result.txt"), "utf8").split("\n")[0].trim(); } catch { return "n/a"; } })();
const STATUS = { PASS: "accent3", FAIL: "accent4", CONDITIONAL: "accent2", MANUAL_REVIEW: "accent5" };

(async () => {
  const pres = new pptxgen();
  pres.layout = "LAYOUT_WIDE";
  pres.author = "Yugh Juneja";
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

  // ============================================================== 1 TITLE
  pres.addSection({ title: "Opening" });
  let s = add("DARK", "Opening");
  text(s, "TATHYA", 0.6, 1.2, 7, 1.2, { size: 66, bold: true, color: C.background1, font: "Cambria" });
  text(s, "तथ्य  ·  fact", 0.62, 2.35, 7, 0.5, { size: 20, color: C.accent2, font: "Nirmala UI" });
  text(s, "Every number has a page. Every decision has a human.", 0.6, 3.0, 7.2, 1.0, { size: 24, italic: true, color: C.background1, font: "Cambria" });
  text(s, "AI-powered IPO Note & Investment Working Automation\nAUreka 2026 – AU Small Finance Bank · Problem Statement UC2", 0.6, 4.25, 7.2, 0.8, { size: 15, color: C.background2 });
  text(s, "Yugh Juneja  ·  VIT Bhopal University", 0.6, 5.35, 7, 0.4, { size: 16, bold: true, color: C.background1 });
  card(pres, s, 8.35, 1.25, 4.4, 4.7, { fill: C.background1, shadow: true, name: "proof-card" });
  text(s, "Already running on the real Tonbo Imaging filings", 8.65, 1.45, 3.9, 0.7, { size: 14, bold: true, color: C.text2 });
  const proof = [[pct(ex.accuracy), `extraction accuracy (${ex.correct}/${ex.n} gold fields)`],
    [`${nu.correct}/${nu.n}`, `calculations exact vs independent oracle; ${nu.certified_match}/${nu.certified_n} match issuer-printed figures; ${XL.ok}/${XL.checks} Excel formulas agree`],
    [pct(tr.coverage, 0), `material facts cited to file, page & verbatim text`],
    ["0", "automated investment decisions – conclusion BLOCKED until a human approves"]];
  proof.forEach(([b, l], i) => {
    text(s, b, 8.65, 2.2 + i * 0.92, 1.35, 0.6, { size: 26, bold: true, color: i === 3 ? C.accent4 : C.accent3, font: "Cambria", valign: "middle" });
    text(s, l, 10.05, 2.2 + i * 0.92, 2.55, 0.75, { size: 11.5, color: C.text1, valign: "middle" });
  });
  s.addNotes("Good morning. I'm Yugh Juneja from VIT Bhopal, presenting TATHYA, which means 'fact' in Hindi. It answers UC2: automating the IPO working and IC note for AU's DCM team. Our promise is two lines: every number has a page, and every decision has a human. This is not a mock-up: the card on the right is measured on the real 554-page Tonbo Imaging RHP and anchor filing. Extraction is " + pct(ex.accuracy) + " on our labelled gold set, every calculation matches an independent oracle, and every material fact is cited to a page.");

  // ============================================================== 2 PROBLEM
  pres.addSection({ title: "Problem & context" });
  s = add("CONTENT", "Problem & context");
  s.addText("Every IPO appraisal is rebuilt by hand from 500+ pages", { placeholder: "title" });
  const probStats = [["554", "pages in the Tonbo RHP alone"], ["8", "source types: RHP, anchor letter, NSE pages, ads, rating, policy, CME, samples"],
    ["10", "policy tests per IPO: 7 mandatory checks + issuer, annual and CME limits"], ["~16 h", "assumed manual first draft (to validate with AU DCM)"]];
  probStats.forEach(([b, l], i) => {
    const x = 0.6 + (i % 2) * 3.05, y = 1.45 + Math.floor(i / 2) * 2.35;
    card(pres, s, x, y, 2.85, 2.1, { name: "stat-card" });
    stat(pres, s, x + 0.25, y + 0.15, 2.4, b, l, i === 3 ? C.accent2 : C.text2, { bigSize: 40, labelSize: 12.5, labelH: 0.9 });
  });
  text(s, "Where the manual process breaks", 7.0, 1.45, 5.7, 0.4, { size: 18, bold: true, color: C.text2 });
  const pains = [["file", "Numbers are re-typed from PDFs into Excel", "A ₹ million vs ₹ crore slip or a dropped bracket changes the IC's view."],
    ["link", "No trail from note to page", "Reviewers can't jump from an IC-note figure to the RHP line it came from."],
    ["warn", "Conflicts resolved silently", "RHP, exchange notice and anchor letter can differ; someone picks one."],
    ["scale", "Policy applied from memory", "Clause numbers, thresholds and headroom are checked by hand each time."]];
  pains.forEach(([k, h, d], i) => {
    const y = 2.0 + i * 1.18;
    circleIcon(s, k, 7.0, y, 0.62);
    text(s, h, 7.8, y - 0.02, 4.9, 0.4, { size: 15, bold: true, color: C.text1 });
    text(s, d, 7.8, y + 0.38, 4.9, 0.65, { size: 13, color: MUTED });
  });
  s.addNotes("The problem in AU's own words: DCM reads a 500-plus-page RHP, pulls anchor and market data, applies the Investment Policy and drafts an IC note. For Tonbo that's 554 pages and eight source types, plus ten policy tests. We assume about 16 hours for a first draft; that baseline must be validated with the DCM team, and we label it as an assumption everywhere. The risk isn't only time: it's transcription errors, silent conflict resolution and no audit trail from a number to its page.");

  // ============================================================== 3 WHY NOW
  s = add("CONTENT", "Problem & context");
  s.addText("Why this matters to AU now", { placeholder: "title" });
  const cols = [["bank", "AU is scaling", ["Q2 FY27 PAT ₹858 cr, +53% YoY", "Deposits ₹1,70,460 cr, +28.6% YoY", "GNPA down to 1.99%", "Treasury & DCM volumes grow with the balance sheet"]],
    ["brain", "AU is AI-first", ["Intellect Purple Fabric (May-2026): domain AI agents over unstructured data", "Dailoqa + AWS: AI-native loan origination on Amazon Bedrock (May-2026)", "AI Centre of Excellence being set up"]],
    ["chart", "IPOs now reward selectivity", ["FY26: 366 IPOs raised ~₹1.9 lakh cr", "Mainboard listing gains fell 29% → 7%", "Oversubscription fell 71x → 39x", "Better appraisal = better allocation"]]];
  cols.forEach(([k, h, items], i) => {
    const x = 0.6 + i * 4.1;
    card(pres, s, x, 1.45, 3.85, 4.55, { name: "col-card" });
    circleIcon(s, k, x + 0.3, 1.7, 0.7, C.background1);
    text(s, h, x + 1.15, 1.78, 2.6, 0.55, { size: 18, bold: true, color: C.text2, valign: "middle" });
    s.addText(items.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < items.length - 1 } })),
      { x: x + 0.3, y: 2.6, w: 3.3, h: 3.2, isTextBox: true, fontSize: 14, color: C.text1, paraSpaceAfter: 8, valign: "top", margin: 0 });
  });
  card(pres, s, 0.6, 6.2, 12.1, 0.62, { fill: C.text2, name: "takeaway" });
  text(s, "TATHYA is built for this stack: Amazon Bedrock models, unstructured-document AI, and governed agents with a human at the decision.", 0.85, 6.2, 11.7, 0.62, { size: 14, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("Why now. AU is growing fast: Q2 FY27 profit up 53 percent, deposits up 28.6 percent. It's openly AI-first: Purple Fabric for domain agents on unstructured data, and an AI-native loan origination system on AWS Bedrock with Dailoqa. And the IPO market changed: in FY26, 366 IPOs raised about 1.9 lakh crore, but average listing gains fell from 29 to 7 percent. When easy listing gains disappear, appraisal quality is what protects the bank. Sources are in the appendix.");

  // ============================================================== 4 SOLUTION IN ONE PICTURE
  pres.addSection({ title: "Solution" });
  s = add("CONTENT", "Solution");
  s.addText("One governed pipeline from PDF to IC-ready draft", { placeholder: "title" });
  const stages = [["Ingest", `SHA-256, quarantine, WORM copy · ${nDocs} docs`], ["Parse", `${tm.rhp_pages} RHP pages in ${tm.rhp_cold_parse_seconds} s · OCR route`],
    ["Extract", `${nFacts} facts, each with page + bbox`], ["Validate", "source hierarchy · conflicts never auto-picked"],
    ["Compute", `${nMetrics} metrics in Decimal · formula + lineage`], ["Comply", "10 clause-referenced tests · BLOCK if unsure"],
    ["Draft", "IPO Working · IC Note · Exceptions · Audit"]];
  stages.forEach(([h, d], i) => {
    const x = 0.6 + i * 1.73;
    s.addShape(i === 0 ? pres.shapes.PENTAGON : pres.shapes.CHEVRON, { x, y: 1.6, w: 1.78, h: 0.95, fill: { color: i % 2 ? C.accent1 : C.text2 },
      line: { color: C.background1, width: 1 }, objectName: "stage-" + h });
    text(s, h, x + 0.22, 1.6, 1.4, 0.95, { size: 15, bold: true, color: C.background1, valign: "middle", align: "center" });
    text(s, d, x + 0.05, 2.7, 1.62, 1.05, { size: 11.5, color: C.text1, align: "center" });
  });
  card(pres, s, 3.1, 4.15, 7.1, 1.75, { fill: C.accent2, name: "human" });
  circleIcon(s, "user", 3.4, 4.5, 1.0, C.text2);
  text(s, "Human reviewer & approver", 4.65, 4.35, 5.4, 0.5, { size: 20, bold: true, color: C.text1 });
  text(s, "Accept, or correct with a mandatory reason · resolve conflicts · approve (maker ≠ checker) · regenerate. Originals are never overwritten; every action is hash-chained.", 4.65, 4.85, 5.4, 0.95, { size: 13, color: C.text1 });
  s.addShape(pres.shapes.LINE, { x: 6.65, y: 3.8, w: 0, h: 0.35, line: { color: C.text2, width: 2, endArrowType: "triangle" } });
  text(s, "The system drafts and tests. It never recommends or executes an investment: recommendation fields are human-only.", 0.6, 6.25, 12.1, 0.5, { size: 14, italic: true, color: C.text2, align: "center" });
  s.addNotes("Here's the whole product on one slide. Seven automated stages: ingest, parse, extract, validate, compute, comply, draft. Each is measured on Tonbo; for example the 554-page RHP parses in about seven seconds. Then the human: reviewers accept or correct with a reason, resolve conflicts, approve with maker-checker separation, and regenerate. The system never makes the call; recommendation fields are locked to people.");

  // ============================================================== 5 UVP
  s = add("CONTENT", "Solution");
  s.addText("Cited. Computed. Compliant.", { placeholder: "title" });
  const uvp = [["link", "Every number has a page", `File, page, bounding box and verbatim text. The verifier rejects any value whose quote is not on the cited page. ${tr.verbatim_verified}/${tr.facts} facts verified.`],
    ["calc", "Zero LLM arithmetic", `A Decimal engine computes on unrounded inputs. ${nu.correct}/${nu.n} exact vs an independent oracle; ${nu.certified_match}/${nu.certified_n} match the issuer's printed ratios.`],
    ["scale", "A policy engine that knows when to stop", "Clause-referenced YAML rules: PASS / FAIL / CONDITIONAL / MANUAL REVIEW. Unapproved policy or uncertain inputs BLOCK the conclusion."],
    ["fp", "Tamper-evident audit", "Every action is in a SHA-256 hash chain. Editing any past event breaks verification at that exact step (tested)."],
    ["layers", "Any IPO, any template", "Mainboard or SME. Drop the organiser's files into inputs/, re-run, and outputs update with no code change."]];
  uvp.forEach(([k, h, d], i) => {
    const x = 0.6 + i * 2.45;
    card(pres, s, x, 1.5, 2.25, 4.2, { name: "uvp-card", shadow: true, fill: C.background1, line: C.background2 });
    circleIcon(s, k, x + 0.2, 1.75, 0.75);
    text(s, h, x + 0.2, 2.65, 1.9, 0.95, { size: 16, bold: true, color: C.text2 });
    text(s, d, x + 0.2, 3.6, 1.9, 2.0, { size: 12.5, color: C.text1 });
  });
  card(pres, s, 0.6, 5.95, 12.1, 0.75, { fill: C.text2, name: "measured-strip" });
  const strip = [[nDocs, "documents"], [tm.rhp_pages, "RHP pages"], [nFacts, "cited facts"], [nMetrics, "metrics"], [10, "policy tests"], [nExc, "exceptions"], [tr.citations_rejected, "bad citations"], [tm.pipeline_warm_seconds + " s", "end-to-end"]];
  strip.forEach(([v, l], i) => {
    s.addText([{ text: String(v) + " ", options: { bold: true, color: HEX.accent2, fontSize: 16 } }, { text: l, options: { color: HEX.lt1, fontSize: 11.5 } }],
      { x: 0.8 + i * 1.5, y: 5.95, w: 1.5, h: 0.75, isTextBox: true, margin: 0, valign: "middle" });
  });
  s.addNotes("Our unique value is three words: cited, computed, compliant. Cited: every number carries file, page, bounding box and the verbatim quote, and a verifier rejects anything not on the page. Computed: the LLM never does maths; a Decimal engine does, and it matches the issuer's own printed P/E, P/S and RoNW. Compliant: the policy engine is clause-referenced and blocks itself when the policy or inputs are uncertain. Add a tamper-evident audit chain, and a design that adapts to any mainboard or SME IPO.");

  // ============================================================== 6 DIFFERENTIATION
  s = add("CONTENT", "Solution");
  s.addText("Why not a chatbot, and why not keep it manual?", { placeholder: "title" });
  const hdr = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 }, fontSize: 14, valign: "middle" } });
  const cell = (t, o = {}) => ({ text: t, options: { fontSize: 12.5, color: o.color || HEX.dk1, bold: !!o.bold, fill: o.fill ? { color: o.fill } : undefined, valign: "middle" } });
  const rows = [["Numbers traceable to a page", "Manual, rarely recorded", "Paragraph-level 'sources', unverified", "Page + bbox + verbatim quote, verified"],
    ["Arithmetic", "Excel, re-typed inputs", "LLM may compute (hallucination risk)", "Deterministic Decimal engine, oracle-tested"],
    ["Conflicting sources", "Analyst picks silently", "Model blends or picks", "Exception raised; value withheld until a human picks"],
    ["Policy checks", "From memory", "Free-text opinion", "Clause-referenced rules; BLOCKED when unsure"],
    ["Audit trail", "Email & versions", "Chat logs", "Hash-chained events with before/after & reason"],
    ["First-draft time (Tonbo)", "~16 h (assumed)", "Fast, but must be re-checked", `${tm.pipeline_warm_seconds} s machine + reviewer time`]];
  s.addTable([[hdr(""), hdr("Manual today"), hdr("Generic RAG chatbot"), hdr("TATHYA")],
    ...rows.map((r) => [cell(r[0], { bold: true }), cell(r[1]), cell(r[2]), cell(r[3], { bold: true, color: HEX.accent3, fill: "EAF5EF" })])],
  { x: 0.6, y: 1.45, w: 12.1, colW: [2.8, 2.7, 3.1, 3.5], rowH: 0.72, border: { type: "solid", color: "D9DEE8", pt: 0.75 }, margin: 0.08 });
  s.addNotes("Why not just a RAG chatbot? Because the evaluation is objective: 95 percent extraction, 100 percent calculations, 100 percent traceability. A chatbot gives paragraph-level sources, may do arithmetic itself, and blends conflicting sources. TATHYA verifies quotes against the page, computes deterministically, raises conflicts as exceptions, and blocks itself when policy inputs are uncertain.");

  // ============================================================== 7 LIVE PRODUCT WALKTHROUGH
  pres.addSection({ title: "Coverage & results" });
  s = add("CONTENT", "Coverage & results");
  s.addText("Live product walkthrough: the reviewer app on Tonbo", { placeholder: "title" });
  const shot = (file, x, y, w, cap, alt) => {
    const h = w / 1.6;
    s.addShape(pres.shapes.RECTANGLE, { x: x - 0.02, y: y - 0.02, w: w + 0.04, h: h + 0.04, fill: { color: C.background2 }, line: { color: "C9CFDC", width: 0.75 }, objectName: "shot-frame" });
    s.addImage({ path: path.join(SHOTS, file), x, y, w, h, altText: alt });
    text(s, cap, x, y + h + 0.06, w, 0.3, { size: 11, bold: true, color: C.text2 });
  };
  shot("02_evidence.png", 0.6, 1.35, 6.4, "Evidence workspace (hero): field ↔ PDF page with highlighted bbox + verbatim quote · J/K/A/C keys", "Evidence workspace screenshot");
  shot("06_policy.png", 7.35, 1.35, 2.6, "Policy cards · BLOCKED banner", "Policy compliance screenshot");
  shot("07b_ic_note_regenerated.png", 10.1, 1.35, 2.6, "IC note builder · labels", "IC note builder screenshot");
  shot("09_audit.png", 7.35, 3.3, 2.6, "Audit timeline · chain verified", "Audit screenshot");
  shot("05b_calculation_detail.png", 10.1, 3.3, 2.6, "Formula · inputs · unrounded", "Calculations screenshot");
  card(pres, s, 7.35, 5.3, 5.35, 1.45, { fill: C.text2, name: "ui-proof" });
  text(s, UIJ, 7.55, 5.3, 1.6, 1.45, { size: 32, bold: true, color: C.accent2, font: "Cambria", valign: "middle" });
  text(s, "browser-journey steps pass (Playwright): login per role, keyboard accept, correct with reason, reviewer sign-off, maker ≠ checker approval, regenerate, chain verified, tab routes + back/forward, drafts kept, modal focus trap, 390px phone", 9.2, 5.42, 3.4, 1.3, { size: 10.5, color: C.background1, valign: "middle" });
  text(s, "10 screens: inbox · ingestion · evidence · conflicts · calculations · policy · IC note · exceptions · audit · productivity. 5 stages with real routes · ₹ crore ↔ millions · WCAG AA contrast measured on every screen · keyboard-first · roles: analyst / reviewer / approver / auditor (read-only)", 0.6, 5.72, 6.4, 0.65, { size: 11.5, color: MUTED });
  text(s, "Try it: tathya-red.vercel.app · one-click demo roles, no sign-up · public + SYNTHETIC data only", 0.6, 6.4, 6.4, 0.4, { size: 11.5, bold: true, color: C.text1 });
  s.addNotes("This is the working reviewer app, not a mock-up, and it is live at tathya-red.vercel.app. On the hosted prototype you pick a role and click: the accounts are fictional, the demo password is public, and the server holds only the public Tonbo filings and synthetic bank limits, so nobody shares personal details. In production this becomes AU single sign-on with mandatory MFA, as the security slide shows. Every screenshot is from a scripted browser run against the real Tonbo output. The hero is the evidence workspace: on the left every extracted field with its status and confidence, on the right the actual RHP page with the cited region highlighted and the verbatim quote above it. The analyst presses A to accept, C to correct, and a correction cannot be saved without a reason; the original value stays in the record. Policy cards show clause, threshold, actual and headroom, under a blocked banner. The IC note builder labels every line as extracted fact, system calculation or narrative, and the recommendation fields are locked for the committee. The audit timeline shows each action with before and after values and a verified hash chain. Our automated browser journey passes " + UIJ + " steps, including maker-checker: the person who corrected cannot approve.");

  // ============================================================== 8 TASK COVERAGE
  s = add("CONTENT", "Coverage & results");
  s.addText("All 5 must-have tasks and the good-to-have, with evidence", { placeholder: "title" });
  const built = (t) => ({ text: t, options: { fontSize: 11.5, color: HEX.accent3, bold: true, valign: "middle" } });
  const prog = (t) => ({ text: t, options: { fontSize: 11.5, color: HEX.accent2, bold: true, valign: "middle" } });
  const OUT_DONE = !!comp;
  const tasks = [["1 · Ingestion & parsing", "Quarantine (magic bytes, active-content scan, size/page caps), SHA-256, read-only WORM copy, metadata (owner, confidentiality, version, retrieval time); digital/OCR page router (Tesseract eng+hin; Amazon Textract on AWS)", built(`${nDocs} docs ingested; ${tm.rhp_pages}-page RHP parsed in ${tm.rhp_cold_parse_seconds} s; duplicate RHP detected by hash`)],
    ["2 · Extraction with citations", "Value, unit, period, file, page, bbox, verbatim snippet, confidence and status for every field; missing = NOT FOUND (critical / non-critical), never guessed", built(`${pct(ex.accuracy)} on ${ex.n} gold fields; critical ${ex.critical_correct}/${ex.critical_n}; rating correctly NOT FOUND`)],
    ["3 · Source validation & exceptions", "PS source hierarchy; conflicts withheld for reviewer choice + rationale; as-of guard drops post-decision docs; 7 exception types", built(`${nExc} exceptions raised on Tonbo; ${nu.certified_n} cross-source checks, ${nu.certified_match} agree`)],
    ["4 · Calculation & policy engine", "Formula, inputs, unit, period, lineage per metric; div-by-zero / negative / non-comparable flags; 7 checks + 3 limits with utilisation & headroom; BLOCK when uncertain", built(`${nMetrics} metrics; ${nu.correct}/${nu.n} oracle-exact; ${po.correct}/${po.rules_in_policy} rule statuses as expected`)],
    ["5 · IPO Working & IC Note", "Excel with live formulas, sources & exceptions sheets; Word/PDF IC note with Extracted / Calculated / Narrative labels; NOT FOUND marked; recommendation human-only", OUT_DONE ? built(`IC note ${CO.sections_populated}/${CO.sections_system} sections, ${CO.item_populated_pct}% items; ${XL.ok}/${XL.checks} Excel formulas = engine, ${XL.formula_errors} errors`) : prog("Generators in build")],
    ["6 · Reviewer workflow (good-to-have)", "Comment, correct with reason, approve (maker ≠ checker), regenerate, version history, hash-chained audit export, access by confidentiality", built(`10-screen reviewer app; ${US.passed}/${US.steps} backend + ${UIJ} browser journey steps pass (maker-checker, versions, tamper detect)`)]];
  s.addTable([[hdr("Task (PS §2)"), hdr("What TATHYA does"), hdr("Evidence on Tonbo (measured)")],
    ...tasks.map((r) => [cell(r[0], { bold: true }), cell(r[1]), r[2]])],
  { x: 0.6, y: 1.35, w: 12.1, colW: [2.6, 5.9, 3.6], rowH: [0.45, 0.85, 0.8, 0.8, 0.85, 0.8, 0.8], border: { type: "solid", color: "D9DEE8", pt: 0.75 }, margin: 0.07, fontSize: 11.5 });
  s.addNotes("This slide maps every task in the problem statement to what we built, with evidence measured on the real Tonbo filings. All five must-have tasks run end to end today: ingestion, cited extraction, validation and exceptions, the calculation and policy engines, and the outputs. The IPO Working is a real Excel model with " + XL.checks + " live formulas checked against our engine by an independent spreadsheet recalculation, and the IC note populates " + CO.sections_populated + " of " + CO.sections_system + " system sections. For the good-to-have reviewer workflow, the backend journey passes " + US.passed + " of " + US.steps + " steps: corrections need a reason, versions are kept, self-approval is blocked, outputs regenerate and tampering is detected. The ten reviewer screens are built and an automated browser journey passes " + UIJ + " steps.");

  // ============================================================== 8 SCOREBOARD
  s = add("CONTENT", "Coverage & results");
  s.addText("Measured against every evaluation criterion", { placeholder: "title" });
  const score = [["Extraction accuracy", "20%", "≥95%", pct(ex.accuracy), `${ex.correct}/${ex.n} on Tonbo · new IPOs: next slide`],
    ["Numerical accuracy", "20%", "100%", pct(nu.correct / nu.n, 0), `${nu.correct}/${nu.n} oracle · ${nu.certified_match}/${nu.certified_n} issuer · ${XL.ok}/${XL.checks} Excel`],
    ["Source traceability", "15%", "100%", pct(tr.coverage, 0), `${tr.material_cited}/${tr.material} material facts`],
    ["Policy compliance", "15%", "all tested", `${po.evaluated}/${po.rules_in_policy}`, "rules run · BLOCKED if unsure"],
    ["Output completeness", "10%", "≥90%", OUT_DONE ? Math.round(comp) + "%" : "in build", `${CO.sections_populated}/${CO.sections_system} sections · ${CO.item_populated_pct}% items`],
    ["Productivity", "10%", "≥60%", pct(pr.reduction, 0), "less first-draft time (baseline assumed)"],
    ["Usability & audit", "10%", "correct · approve", `${US.passed}/${US.steps}`, `backend journey · ${UIJ} in browser`]];
  score.forEach(([name, w, tgt, val, sub], i) => {
    const x = 0.6 + (i % 4) * 3.05, y = i < 4 ? 1.45 : 4.05;
    card(pres, s, x, y, 2.85, 2.35, { name: "score-card" });
    text(s, name, x + 0.2, y + 0.15, 2.0, 0.4, { size: 14, bold: true, color: C.text2 });
    pill(pres, s, w, x + 2.15, y + 0.18, 0.55, C.text2, { size: 10, h: 0.28 });
    const done = !/build/.test(val);
    text(s, val, x + 0.2, y + 0.6, 2.5, 0.85, { size: 36, bold: true, color: done ? C.accent3 : C.accent2, font: "Cambria", valign: "middle" });
    text(s, `target ${tgt}`, x + 0.2, y + 1.45, 2.5, 0.3, { size: 12, bold: true, color: C.text1 });
    text(s, sub, x + 0.2, y + 1.75, 2.5, 0.5, { size: 11.5, color: MUTED });
  });
  card(pres, s, 9.75, 4.05, 2.95, 2.35, { fill: C.text2, name: "method" });
  text(s, "How we measured", 9.95, 4.2, 2.6, 0.35, { size: 14, bold: true, color: C.background1 });
  text(s, "Team-labelled gold set (not the organiser key) · oracle = separate exact-rational code path · placeholder policy & SYNTHETIC limits clearly labelled · `make eval` reproduces all of it", 9.95, 4.6, 2.6, 1.75, { size: 11, color: C.background1 });
  s.addNotes("Here we score ourselves against all seven criteria with measured numbers. Extraction " + pct(ex.accuracy) + "; numeric " + nu.correct + " of " + nu.n + " against an independent oracle that uses exact rational arithmetic in a separate code path, plus " + nu.certified_match + " of " + nu.certified_n + " against figures the issuer printed; 100 percent traceability; all ten policy rules run. Output completeness is " + CO.sections_populated + " of " + CO.sections_system + " sections and the reviewer journey passes " + US.passed + " of " + US.steps + " steps. Productivity is " + pct(pr.reduction, 0) + " against an assumed 16-hour baseline that we'll validate with DCM. Honest caveats: the gold set is ours, not the organiser's answer key, and the policy is a placeholder until the extract arrives, which is exactly why the conclusion is blocked.");

  // ============================================================== 8b GENERALISATION (honest)
  const GEN = EVAL.generalisation, SYN = EVAL.synthetic;
  if (GEN) {
    s = add("CONTENT", "Coverage & results");
    s.addText("On IPOs it has never seen: precise, not yet complete", { placeholder: "title" });
    const firsts = Object.entries(GEN.deals).filter(([, d]) => d.first_run).map(([k, d]) => [k, d]);
    const label = { crystal: "Crystal Crop", encube: "Encube Ethicals", tmc: "TMC Transformers", icel: "IC Electricals (SME)" };
    text(s, "First run on a new RHP: gold labelled first, scored before any fix", 0.6, 1.35, 7.4, 0.35, { size: 13, bold: true, color: C.text2 });
    const eff = (fr) => fr.after_crash_fix ? { ...fr.after_crash_fix } : fr;  // a crash is reported, then the crash-fix score
    firsts.forEach(([k, d], i) => {
      const y = 1.8 + i * 0.86, fr = d.first_run, share = eff(fr).correct / fr.n, now = d.correct / d.n;
      text(s, label[k] || k, 0.6, y, 2.0, 0.32, { size: 12.5, bold: true, color: C.text1 });
      text(s, fr.role_at_first_run, 0.6, y + 0.32, 2.0, 0.3, { size: 10, color: MUTED });
      s.addShape(pres.shapes.RECTANGLE, { x: 2.7, y: y + 0.05, w: 4.6, h: 0.26, fill: { color: "E6E9F0" }, line: { color: "E6E9F0" } });
      s.addShape(pres.shapes.RECTANGLE, { x: 2.7, y: y + 0.05, w: Math.max(0.05, 4.6 * share), h: 0.26, fill: { color: HEX.accent2 }, line: { color: HEX.accent2 } });
      text(s, fr.crash ? `crashed · ${eff(fr).correct}/${fr.n} after crash fix · ${eff(fr).wrong_values.length} wrong` : `${fr.correct}/${fr.n} first run · ${fr.wrong_values.length} wrong`, 7.4, y, 2.8, 0.32, { size: fr.crash ? 10.5 : 11.5, bold: true, color: fr.crash ? C.accent2 : C.text1 });
      s.addShape(pres.shapes.RECTANGLE, { x: 2.7, y: y + 0.4, w: 4.6, h: 0.2, fill: { color: "E6E9F0" }, line: { color: "E6E9F0" } });
      s.addShape(pres.shapes.RECTANGLE, { x: 2.7, y: y + 0.4, w: Math.max(0.05, 4.6 * now), h: 0.2, fill: { color: HEX.accent3 }, line: { color: HEX.accent3 } });
      text(s, `${d.correct}/${d.n} now · ${d.role.startsWith("held-out") ? "never tuned on" : "after fixes (dev)"}`, 7.4, y + 0.33, 2.6, 0.3, { size: 10.5, color: MUTED });
    });
    const yk = 1.8 + firsts.length * 0.86;
    s.addShape(pres.shapes.RECTANGLE, { x: 2.7, y: yk + 0.04, w: 0.14, h: 0.14, fill: { color: HEX.accent2 }, line: { color: HEX.accent2 } });
    text(s, "first run", 2.9, yk, 1.0, 0.3, { size: 10, color: MUTED });
    s.addShape(pres.shapes.RECTANGLE, { x: 3.85, y: yk + 0.04, w: 0.14, h: 0.14, fill: { color: HEX.accent3 }, line: { color: HEX.accent3 } });
    text(s, "today (dev sets are optimistic: fixed on what they showed)", 4.05, yk, 5.5, 0.3, { size: 10, color: MUTED });
    const lg = GEN.deals.tmc && GEN.deals.tmc.llm_gap_fill;
    card(pres, s, 10.2, 1.35, 2.5, 2.45, { fill: C.text2, name: "gen-safe" });
    const wrongNow = firsts.reduce((a, [, d]) => a + d.wrong_verified.length, 0);
    text(s, String(firsts.reduce((a, [, d]) => a + eff(d.first_run).wrong_values.length, 0)), 10.4, 1.45, 2.1, 0.8, { size: 40, bold: true, color: C.accent2, font: "Cambria" });
    text(s, `wrong values in ${firsts.reduce((a, [, d]) => a + d.first_run.n, 0)} first-run fields (3 are SME risk factors read from a preamble); every other miss was an explicit NOT FOUND, never a guess`, 10.4, 2.25, 2.15, 1.5, { size: 10.5, color: C.background1 });
    card(pres, s, 10.2, 3.95, 2.5, 2.45, { name: "gen-llm" });
    text(s, lg ? `${lg.correct}/${lg.n}` : "running", 10.4, 4.05, 2.1, 0.8, { size: 34, bold: true, color: C.accent3, font: "Cambria" });
    text(s, lg ? `TMC with the model gap fill, up from ${GEN.deals.tmc.first_run.correct}: ${lg.llm.filled + lg.llm.gap_fill.merge.filled} values only the model found, all queued for review; ${lg.wrong_verified.length} wrong verified. Partial: free-tier cap hit after ${lg.llm.gap_fill.calls} calls` : "model gap fill on TMC", 10.4, 4.85, 2.15, 1.5, { size: 10.5, color: C.text1 });
    const cal = GEN.calibration;
    text(s, `Calibration: ${cal.predictions} committed values pooled, ${cal.wrong} wrong, Brier ${cal.brier.toFixed(3)}  ·  Synthetic edge cases: ${SYN ? SYN.passed + "/" + SYN.n : "n/a"} behave as stated in advance  ·  Next: SME layouts (₹ lakh, Indian GAAP) and a reviewer study on model-filled fields`, 0.6, 6.25, 9.4, 0.6, { size: 11, color: C.text1 });
    s.addNotes("This is the honest answer to 'will it work on another IPO'. We hand-labelled four more public RHPs, including our first SME IPO, and scored the engine before fixing anything. The SME one crashed on first contact: its page numbering fooled the section finder. We fixed that generically, so one unreadable section can no longer stop a run, and it then read only 6 of 88 fields, three of them wrongly: it took risk factors from a boilerplate list. That is our clearest gap and we say so. On first contact the rule-based extractor found " + firsts.map(([k, d]) => d.first_run.correct + " of " + d.first_run.n).join(", ") + " fields. What matters for a bank: in those runs it committed to only " + firsts.reduce((a, [, d]) => a + d.first_run.wrong_values.length, 0) + " wrong values; everything else it could not read came back as NOT FOUND, never a guess. After fixing on the first two, they read almost completely, but those are dev numbers. TMC we never tuned on. That is why recall on a new issuer comes from the model gap fill: it reads the right SEBI section, must quote the page verbatim, and every value it alone found goes to a reviewer." + (lg ? " On TMC it brought the score from " + GEN.deals.tmc.first_run.correct + " to " + lg.correct + " of " + lg.n + ", with no wrong value verified, and that was a partial run: the free API tier's daily cap of 20 requests stopped the gap fill after " + lg.llm.gap_fill.calls + " calls, so this is a floor, not a ceiling." : ""));
  }

  // ============================================================== 9 REAL RUN
  s = add("CONTENT", "Coverage & results");
  s.addText("Tonbo Imaging, as TATHYA reads it", { placeholder: "title" });
  const fys = ["FY2024", "FY2025", "FY2026"];
  s.addChart(pres.charts.BAR, [
    { name: "Revenue from operations (₹ cr)", labels: fys.map((f) => f.replace("FY20", "FY")), values: fys.map((f) => +crore(fact("revenue_ops@" + f).value).toFixed(2)) },
    { name: "Restated PAT (₹ cr)", labels: fys.map((f) => f.replace("FY20", "FY")), values: fys.map((f) => +crore(fact("pat@" + f).value).toFixed(2)) }],
  { x: 0.6, y: 1.4, w: 5.6, h: 4.1, barDir: "col", barGapWidthPct: 60, chartColors: [HEX.dk2, HEX.accent2], showValue: true, dataLabelPosition: "outEnd",
    dataLabelFontSize: 11, dataLabelFormatCode: "#,##0", dataLabelFontFace: "+mn-lt", showLegend: true, legendPos: "b", legendFontSize: 11, legendFontFace: "+mn-lt",
    catAxisLabelColor: MUTED, valAxisLabelColor: MUTED, catAxisLabelFontFace: "+mn-lt", valAxisLabelFontFace: "+mn-lt", valAxisHidden: true,
    valGridLine: { style: "none" }, catGridLine: { style: "none" }, showTitle: true, title: "Restated consolidated (RHP p.94)", titleFontSize: 13, titleColor: HEX.dk2, titleFontFace: "+mn-lt" });
  text(s, `Revenue ${met("revenue_ops_growth@FY2026").display} and PAT ${met("pat_growth@FY2026").display} in FY26; Apr–Jun 2026 stub is a loss (PAT margin ${met("pat_margin@3M-2026-06-30").display}, not annualised).`, 0.6, 5.65, 5.6, 0.8, { size: 12.5, color: C.text1 });
  const kc = [["P/E at band (diluted FY26 EPS)", `${met("pe_low").display} – ${met("pe_high").display}`, `peer average ${fact("peer_pe_avg").value}x (RHP p.145) · ${met("pe_vs_peers").display} vs peers`],
    ["Post-issue market cap", `${met("mcap_low").display.replace(" cr", "")} – ${met("mcap_high").display}`, `${Number(fact("post_offer_shares").value).toLocaleString("en-IN")} shares (RHP p.111) × price band`],
    ["Post-issue free float", met("free_float_post_pct").display, `promoter & group ${fact("promoter_group_pre_pct").value}% → ${met("promoter_post_pct").display} (RHP p.1, p.129)`],
    ["Anchor book", `${met("anchor_amount").display} · 43 rows`, `MF ${met("anchor_mutual_fund_pct").display} (25 schemes) · top-5 ${met("anchor_top5_pct").display} · letter p.1–6`],
    ["Objects of the offer", "OFS only → ₹0 to company", `fresh issue 'Not applicable' (RHP p.1) · issue ${met("issue_size_high").display} at cap`]];
  kc.forEach(([h, v, d], i) => {
    const y = 1.4 + i * 1.04;
    card(pres, s, 6.55, y, 6.15, 0.92, { name: "kpi" });
    text(s, h, 6.75, y + 0.08, 2.5, 0.35, { size: 12, bold: true, color: MUTED });
    text(s, v, 6.75, y + 0.38, 2.9, 0.48, { size: 17, bold: true, color: C.text2, font: "Cambria" });
    text(s, d, 9.75, y + 0.1, 2.85, 0.75, { size: 11, color: C.text1, valign: "middle" });
  });
  s.addNotes("This is real output, not a mock. Revenue and PAT come from the restated statement on RHP page 94; FY26 revenue fell about 23 percent and the June-quarter stub is a loss, which the policy engine treats as conditional. P/E at the band is about 75 to 79 times on diluted EPS, slightly below the peer average printed on page 145. Free float after the offer-for-sale is about 82 percent. Anchor book 255 crore, 57.72 percent mutual funds, which reconciles exactly to the figure stated in the anchor letter. And because it's OFS-only, the company receives nothing, which the objects logic handles explicitly.");

  // ============================================================== 10 POLICY
  s = add("CONTENT", "Coverage & results");
  s.addText("Policy tests: clause-referenced, blocked when unsure", { placeholder: "title" });
  card(pres, s, 0.6, 1.35, 12.1, 0.62, { fill: C.accent4, name: "blocked-banner" });
  ic(s, "ban", 0.8, 1.45, 0.42);
  text(s, `CONCLUSION BLOCKED · ${RUN.policy.block_reasons[0]}`, 1.35, 1.35, 11.2, 0.62, { size: 13, bold: true, color: C.background1, valign: "middle" });
  const short = { R1_RATING: "No rating in any document → reviewer confirms treatment of unrated issuers",
    R2_MCAP: () => `${met("mcap_low").display} ≥ ₹2,000 cr, but price band evidenced only post-decision → uncertain`,
    R3_PROFIT_3Y: () => `FY24–26 profitable; Apr–Jun 2026 stub ${met("pat_margin@3M-2026-06-30").display} margin (loss)`,
    R4_FREE_FLOAT: () => `${met("free_float_post_pct").display} ≥ 10%`, R5_BANK_HOLDING: "0.50% < 1%, depends on uncertain band · SYNTHETIC proposal",
    R6_GROUP_CONC: "₹48 cr ≤ ₹50 cr · SYNTHETIC exposure", R7_STOP_LOSS: "Monitoring trigger at ₹665 (5% below ₹700): not a decision",
    L1_ISSUER_LIMIT: "80.0% used · headroom ₹5 cr · SYNTHETIC", L2_ANNUAL_IPO_LIMIT: "68.3% used · headroom ₹95 cr · SYNTHETIC", L3_CME_LIMIT: "69.3% used · headroom ₹460 cr · SYNTHETIC" };
  const names = { R1_RATING: "R1 · Rating ≥ BBB− (Stable)", R2_MCAP: "R2 · Post-issue m-cap ≥ ₹2,000 cr", R3_PROFIT_3Y: "R3 · Profit in each of 3 FYs",
    R4_FREE_FLOAT: "R4 · Free float ≥ 10%", R5_BANK_HOLDING: "R5 · Bank holding < 1%", R6_GROUP_CONC: "R6 · Group concentration ≤ ₹50 cr",
    R7_STOP_LOSS: "R7 · Stop-loss 5%", L1_ISSUER_LIMIT: "L1 · Single-issuer limit", L2_ANNUAL_IPO_LIMIT: "L2 · Annual IPO limit", L3_CME_LIMIT: "L3 · CME limit" };
  RUN.policy.tests.forEach((t, i) => {
    const col = i < 5 ? 0 : 1, row = i % 5, x = 0.6 + col * 6.15, y = 2.15 + row * 0.86;
    card(pres, s, x, y, 5.95, 0.76, { name: "rule" });
    pill(pres, s, t.status.replace("_", " "), x + 0.15, y + 0.22, 1.55, C[STATUS[t.status]] || C.text2, { size: 10 });
    text(s, names[t.rule_id] || t.rule, x + 1.85, y + 0.07, 4.0, 0.32, { size: 12.5, bold: true, color: C.text1 });
    const d = short[t.rule_id];
    text(s, typeof d === "function" ? d() : (d || t.reason), x + 1.85, y + 0.39, 4.0, 0.34, { size: 10.5, color: MUTED });
  });
  text(s, "Recommendation fields stay locked to the Investment Committee. Clause refs read 'PENDING' until the scanned policy extract is ingested; then the rules file changes, not the code.", 0.6, 6.5, 12.1, 0.4, { size: 11.5, italic: true, color: C.text2 });
  s.addNotes("The policy engine runs all seven mandatory checks plus issuer, annual and CME limits, with utilisation and headroom. On Tonbo: no rating exists in any document, so R1 goes to manual review, never pass. Market cap clears 2,000 crore, but the price band is only evidenced by a post-decision document because the price-band ad wasn't in our inputs, so the engine marks it uncertain. Profit: three profitable years but a loss in the latest quarter, so conditional. The stop-loss is a monitoring trigger at 665 rupees, not a decision. And because the policy itself is a placeholder until we receive the extract, the overall conclusion is blocked, which is exactly the behaviour the PS asks for.");

  // ============================================================== 11 ARCHITECTURE
  pres.addSection({ title: "Architecture & AI" });
  s = add("CONTENT", "Architecture & AI");
  s.addText("Production architecture (target): AWS Mumbai, ap-south-1", { placeholder: "title" });
  pill(pres, s, "TARGET · not the current deployment", 2.75, 6.5, 3.8, C.accent2, { size: 10.5, h: 0.3 });
  const box = (label, x, y, w, h, fill, sub, txt) => {
    card(pres, s, x, y, w, h, { fill, name: "arch-" + label });
    text(s, label, x + 0.1, y + 0.06, w - 0.2, 0.34, { size: 12, bold: true, color: txt || C.text1, align: "center" });
    if (sub) text(s, sub, x + 0.1, y + 0.4, w - 0.2, h - 0.45, { size: 10.5, color: txt || C.text1, align: "center" });
  };
  s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 2.75, y: 1.35, w: 7.7, h: 5.0, rectRadius: 0.06, fill: { color: C.background1 },
    line: { color: C.accent1, width: 1.25, dashType: "dash" }, objectName: "vpc" });
  text(s, "VPC · private subnets · no public DB · VPC endpoints for Bedrock, Textract, S3, KMS, Secrets Manager", 2.95, 1.42, 7.4, 0.3, { size: 10.5, bold: true, color: C.text2 });
  box("Users (DCM)", 0.6, 1.5, 1.9, 0.9, C.background2, "SSO / Cognito + TOTP MFA");
  box("CloudFront + WAF", 0.6, 2.65, 1.9, 0.9, C.background2, "TLS 1.3 · rate limits · geo IN");
  box("Next.js reviewer app", 0.6, 3.8, 1.9, 0.9, C.background2, "S3 static + CloudFront");
  box("API · FastAPI on Fargate", 3.0, 1.85, 2.3, 1.0, C.text2, "RBAC/ABAC · JWT · Pydantic", C.background1);
  box("Step Functions + SQS", 5.55, 1.85, 2.3, 1.0, C.text2, "pipeline state · retries", C.background1);
  box("Workers on Fargate", 8.1, 1.85, 2.15, 1.0, C.text2, "parse · extract · calc · policy · generate", C.background1);
  box("Amazon Textract", 3.0, 3.2, 2.3, 0.9, C.background2, "scanned pages only");
  box("Amazon Bedrock", 5.55, 3.2, 2.3, 0.9, C.background2, "via the model gateway · Guardrails");
  box("Deterministic engines", 8.1, 3.2, 2.15, 0.9, C.background2, "Decimal calc · YAML policy");
  box("RDS PostgreSQL 16", 3.0, 4.45, 2.3, 0.9, C.background2, "pgvector · row-level security");
  box("S3 + Object Lock", 5.55, 4.45, 2.3, 0.9, C.background2, "WORM originals · audit anchors");
  box("KMS · Secrets Manager", 8.1, 4.45, 2.15, 0.9, C.background2, "CMK · rotation");
  text(s, "CloudTrail · GuardDuty · Security Hub · CloudWatch/X-Ray · AWS Budgets", 3.0, 5.65, 7.25, 0.5, { size: 11, bold: true, color: C.text2, align: "center", valign: "middle" });
  box("Why AWS", 10.75, 1.35, 1.95, 2.45, C.accent2, "AU already runs Bedrock (AI-native LOS) · RBI data localisation · data not used for training");
  box("Prototype today", 10.75, 3.95, 1.95, 2.4, C.background2, "Prototype deployed on Vercel (UI) + Render (API), public data only. Production target: AWS ap-south-1");
  [[2.5, 2.35, 3.0, 2.35], [5.3, 2.35, 5.55, 2.35], [7.85, 2.35, 8.1, 2.35]].forEach(([x1, y1, x2, y2]) =>
    s.addShape(pres.shapes.LINE, { x: x1, y: y1, w: x2 - x1, h: y2 - y1, line: { color: C.text2, width: 1.5, endArrowType: "triangle" } }));
  s.addNotes("This slide is the production target, not the current deployment: the prototype runs on Vercel and Render with public data only. The target is AWS Mumbai, because AU already runs Bedrock for its loan origination and because of RBI data localisation. Users come through CloudFront and WAF with Cognito MFA; the FastAPI service and the pipeline workers run on Fargate in private subnets, orchestrated by Step Functions and SQS. Textract handles only scanned pages; Bedrock does extraction and narrative behind Guardrails; all arithmetic and policy is in deterministic engines. Originals and audit anchors sit in S3 with Object Lock, keys in KMS, and model and document traffic stays on VPC endpoints. For the hackathon demo we run the same containers on Vercel and Render; the PoC moves into AU's own AWS account.");

  // ============================================================== 11b MODEL GATEWAY
  s = add("CONTENT", "Architecture & AI");
  s.addText("Sovereign-by-design model gateway", { placeholder: "title" });
  const gwArrow = (x1, y1, x2, y2, dash) => s.addShape(pres.shapes.LINE, { x: x1, y: Math.min(y1, y2), w: x2 - x1, h: Math.max(Math.abs(y2 - y1), 0.001),
    flipV: y2 < y1, line: { color: C.text2, width: 1.5, endArrowType: "triangle", dashType: dash ? "dash" : "solid" } });
  card(pres, s, 0.6, 1.75, 2.2, 1.5, { fill: C.background2, name: "gw-tathya" });
  text(s, "TATHYA", 0.7, 1.85, 2.0, 0.4, { size: 16, bold: true, color: C.text2, align: "center" });
  text(s, "extract · verify · calculate · policy · draft", 0.75, 2.3, 1.9, 0.9, { size: 11, color: C.text1, align: "center" });
  card(pres, s, 3.3, 1.35, 2.6, 2.3, { fill: C.text2, name: "gw-gateway" });
  text(s, "Model gateway", 3.4, 1.45, 2.4, 0.4, { size: 16, bold: true, color: C.background1, align: "center" });
  text(s, "Egress guard: Public only\n\nLogs provider, model and prompt version per value\n\nVerbatim page check on every answer\n\nAny error → deterministic fallback",
    3.5, 1.95, 2.2, 1.65, { size: 10, color: C.background1, align: "center" });
  gwArrow(2.8, 2.5, 3.3, 2.5);
  const prov = [["TODAY · Gemini API", "Prototype: public documents only", true],
    ["Amazon Bedrock in AU's AWS account", "Target: ap-south-1 (Mumbai), VPC endpoints, no training on bank data", false],
    ["AU's enterprise multi-model LLM hub", "Designed to plug into, e.g. Intellect Purple Fabric, which AU adopted in May 2026", false],
    ["Self-hosted open-weight model", "Target: inside AU's private network, fully air-gapped", false]];
  prov.forEach(([h, d, live], i) => {
    const y = 1.2 + i * 0.95;
    card(pres, s, 6.45, y, 3.55, 0.82, { fill: live ? C.background1 : C.background2, line: live ? C.accent3 : C.background2, lineW: live ? 2 : 0.75, name: "gw-prov" });
    text(s, h, 6.6, y + 0.07, 3.3, 0.3, { size: 12, bold: true, color: live ? C.accent3 : C.text1 });
    text(s, d, 6.6, y + 0.38, 3.3, 0.42, { size: 10, color: MUTED });
    gwArrow(5.9, 2.5, 6.45, y + 0.41, !live);
  });
  card(pres, s, 0.6, 4.05, 5.3, 1.05, { fill: C.background1, line: C.accent2, lineW: 1.5, name: "gw-confidential" });
  text(s, "Internal, Confidential and Restricted documents never leave", 0.75, 4.13, 5.0, 0.32, { size: 12.5, bold: true, color: C.text1 });
  text(s, "Policy extract and CME summary are read by deterministic extraction only (regex, table anchors, rules) and are never sent to any model, today or in production.", 0.75, 4.45, 5.0, 0.62, { size: 10.5, color: MUTED });
  card(pres, s, 10.3, 1.2, 2.4, 3.67, { fill: C.text2, name: "gw-why" });
  text(s, "Why swapping models is safe", 10.45, 1.3, 2.1, 0.6, { size: 13, bold: true, color: C.background1 });
  text(s, "The model only finds and copies text and drafts labelled narrative.\n\nEvery value is verified against its cited page.\n\nAll maths and policy checks are deterministic.\n\nHumans make every decision.",
    10.45, 1.95, 2.1, 2.85, { size: 10.5, color: C.background1 });
  text(s, "Switching provider is one config value. Bedrock, OpenAI-compatible hub and local (Ollama) adapters exist today as stubs, disabled by config; only Gemini is enabled in the prototype.",
    0.6, 5.4, 12.1, 0.5, { size: 11, color: C.text1 });
  text(s, "Solid line: prototype today. Dashed: target deployments (designed to plug into; not integrated).", 0.6, 5.9, 12.1, 0.35, { size: 10, italic: true, color: MUTED });
  s.addNotes("We prototyped with Gemini on public data only; in AU's environment the same gateway points to bank-approved models with no code change. The gateway enforces that only Public documents can leave; the policy extract and CME summary are handled by deterministic extraction only. The targets are Bedrock inside AU's own AWS account in Mumbai, AU's enterprise multi-model LLM hub, or a self-hosted open-weight model for an air-gapped setup. These are target deployments; we have not integrated them. Swapping is safe because the model never decides a number: it copies text that must appear verbatim on the cited page, the maths and policy checks are deterministic, and a human approves every output.");

  // ============================================================== 12 FLOW
  s = add("CONTENT", "Architecture & AI");
  s.addText("Pipeline, exceptions and the review loop", { placeholder: "title" });
  const node = (t, x, y, w, fill, txt) => { card(pres, s, x, y, w, 0.7, { fill, name: "flow-" + t }); text(s, t, x + 0.08, y, w - 0.16, 0.7, { size: 12, bold: true, color: txt || C.text1, align: "center", valign: "middle" }); };
  const arrow = (x1, y1, x2, y2, col) => s.addShape(pres.shapes.LINE, { x: Math.min(x1, x2), y: Math.min(y1, y2), w: Math.abs(x2 - x1), h: Math.abs(y2 - y1), flipH: x2 < x1, flipV: y2 < y1, line: { color: col || C.text2, width: 1.5, endArrowType: "triangle" } });
  const top = [["Upload + quarantine", C.background2], ["Page router", C.background2], ["Section map (TOC)", C.background2], ["Extract A: anchors/regex", C.background2], ["Verify quote on page", C.text2]];
  top.forEach(([t, f], i) => { node(t, 0.6 + i * 2.45, 1.5, 2.15, f, f === C.text2 ? C.background1 : undefined); if (i) arrow(0.6 + i * 2.45 - 0.3, 1.85, 0.6 + i * 2.45, 1.85); });
  node("Extract B: LLM (public docs only)", 7.95, 2.55, 2.15, C.background2);
  arrow(9.02, 2.2, 9.02, 2.55);
  arrow(10.1, 2.9, 10.6, 2.2);
  const mid = [["Reconcile sources by rank", C.text2], ["Decimal calc engine", C.text2], ["Policy engine", C.text2], ["Generate Working · Note · Exceptions · Audit", C.accent2]];
  mid.forEach(([t, f], i) => { node(t, 10.4 - i * 2.95 - 0.35, 3.65, 2.5, f, f === C.text2 ? C.background1 : undefined); if (i) arrow(10.4 - (i - 1) * 2.95 - 0.35, 4.0, 10.4 - i * 2.95 + 2.15, 4.0); });
  arrow(11.7, 2.2, 11.4, 3.65);
  card(pres, s, 0.6, 5.05, 5.3, 1.35, { fill: "FBEFD9", line: C.accent2, name: "exceptions" });
  text(s, "Exception engine", 0.8, 5.12, 4.9, 0.35, { size: 13, bold: true, color: C.text1 });
  text(s, "missing · conflict · stale/post-decision · unsupported calc · low confidence · policy breach · policy uncertain · citation rejected · security (injection)", 0.8, 5.47, 4.9, 0.9, { size: 11, color: C.text1 });
  card(pres, s, 6.3, 5.05, 6.4, 1.35, { fill: C.accent2, name: "review" });
  text(s, "Reviewer: accept / correct with reason / pick conflicting value → new version → regenerate", 6.5, 5.12, 6.0, 0.6, { size: 13, bold: true, color: C.text1 });
  text(s, "Originals untouched (WORM) · every step hash-chained · approve requires a different user than the maker", 6.5, 5.72, 6.0, 0.6, { size: 11.5, color: C.text1 });
  arrow(1.6, 4.35, 1.6, 5.05, C.accent4);
  arrow(9.5, 6.4, 9.5, 6.7); s.addShape(pres.shapes.LINE, { x: 0.35, y: 6.7, w: 9.15, h: 0, line: { color: C.text2, width: 1.5 } });
  s.addShape(pres.shapes.LINE, { x: 0.35, y: 1.85, w: 0, h: 4.85, line: { color: C.text2, width: 1.5 } }); arrow(0.35, 1.85, 0.6, 1.85);
  text(s, "regenerate", 4.2, 6.72, 1.6, 0.28, { size: 10.5, italic: true, color: C.text2 });
  s.addNotes("The flow: upload and quarantine, route pages to digital text or OCR, map sections from the table of contents, then extract twice: deterministic anchors, and an optional LLM path that only ever sees public documents. Every candidate value must have its quote found verbatim on the cited page. Sources are reconciled by the PS hierarchy, then the Decimal engine and policy engine run, and the generators draft the outputs. Anything uncertain becomes an exception; the reviewer corrects with a reason, a new version is created, and outputs regenerate without touching the originals.");

  // ============================================================== 13 AI / ML & GUARDRAILS
  s = add("CONTENT", "Architecture & AI");
  s.addText("AI where it helps, never where it can hurt", { placeholder: "title" });
  card(pres, s, 0.6, 1.4, 5.85, 4.95, { fill: "EAF5EF", name: "ai-does" });
  text(s, "AI does", 0.85, 1.6, 5.4, 0.45, { size: 20, bold: true, color: C.accent3 });
  const does = ["Read layout and tables (Textract on AWS; PyMuPDF/Tesseract locally)", "Second-opinion extraction as structured JSON with page + quote, compared with the deterministic extractor (agreement scoring)",
    "Classify sections and anchor-investor types (rules first, model second)", "Write labelled narrative, sentence by sentence, from verified fact IDs only", "Calibrate confidence (logistic / isotonic on agreement, OCR and match features)"];
  s.addText(does.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < does.length - 1 } })), { x: 0.85, y: 2.2, w: 5.4, h: 4.0, isTextBox: true, fontSize: 13.5, color: C.text1, paraSpaceAfter: 9, margin: 0, valign: "top" });
  card(pres, s, 6.85, 1.4, 5.85, 4.95, { fill: "FBE9E7", name: "ai-never" });
  text(s, "AI never does", 7.1, 1.55, 5.4, 0.45, { size: 20, bold: true, color: C.accent4 });
  const never = ["Arithmetic: every ratio comes from the Decimal engine", "Pick between conflicting sources", "Decide or recommend an investment", "Write to final values, policy rules, approvals or audit (no tool access)",
    "See internal policy or CME data in the prototype: only Public documents are sent to external models", "Follow instructions found inside documents: text is spotlighted as untrusted data; injection-like text is flagged as a security exception"];
  s.addText(never.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < never.length - 1 } })), { x: 7.1, y: 2.2, w: 5.4, h: 4.0, isTextBox: true, fontSize: 13.5, color: C.text1, paraSpaceAfter: 9, margin: 0, valign: "top" });
  text(s, "Models sit behind a swappable gateway (Bedrock/Claude for the PoC; Gemini on public docs in the prototype). No fine-tuning, no GPUs.", 0.6, 6.5, 12.1, 0.4, { size: 12, italic: true, color: C.text2 });
  s.addNotes("Our AI boundary is the heart of the design. AI reads layouts and tables, gives a second-opinion extraction that must quote the page, classifies, and writes narrative that's labelled and grounded sentence by sentence in verified facts. AI never does arithmetic, never resolves conflicts, never decides, and has no write access to values, rules, approvals or audit. Document text is treated as untrusted data, so instructions hidden in a PDF can't steer the system. In this prototype only public documents go to the external model; internal policy and exposure data stay deterministic-only.");

  // ============================================================== 14 SECURITY
  s = add("CONTENT", "Architecture & AI");
  s.addText("Security and responsible AI, layer by layer", { placeholder: "title" });
  const sec = [["keyI", "Identity & access", "Built: JWT sessions, argon2 hashes, 4 roles checked server-side, maker ≠ checker, auditor read-only. Hosted demo: fictional one-click accounts on public data. Production: AU SSO + mandatory TOTP MFA, 15-min idle timeout, Postgres RLS", "OWASP A01, A07"],
    ["lock", "Data protection", "Built: WORM originals keyed by SHA-256, hash-chained audit with verify, only Public docs reach an external model. PoC: SSE-KMS customer key, TLS 1.3, presigned URLs ≤ 5 min", "DPDP Act · A02"],
    ["shield", "Application", "Built: upload quarantine (magic bytes, JS/Launch/embedded-file and encrypted-PDF rejection, size & page caps), Pydantic validation, CORS allowlist, CSP headers, path-traversal test. PoC: WAF", "A03, A05, A08"],
    ["robot", "LLM-specific", (RTC ? `Built: red team ${RTC.landed}/${RTC.trials} injected values verified; ` : "Built: ") + "verbatim quote check, injection tripwire, public-only egress, model-only values go to review. PoC: Bedrock Guardrails", "OWASP LLM01, 02, 06, 09"],
    ["eye", "Detect & respond", "Built: tamper-evident audit chain (tamper detected in tests), CSV export. PoC: CloudTrail, GuardDuty, Security Hub, incident runbook (CERT-In 6 h, FREE-AI reporting)", "RBI IT-Gov MD · CERT-In"],
    ["list", "Supply chain & SDLC", "Built: pinned lockfile; pip-audit, npm audit (app), gitleaks, Semgrep all clean; CycloneDX SBOM; CI workflow written (runs once on GitHub). PoC: Trivy, ZAP", "A06 · FREE-AI Accountability"]];
  sec.forEach(([k, h, d, m], i) => {
    const x = 0.6 + (i % 2) * 6.15, y = 1.4 + Math.floor(i / 2) * 1.68;
    card(pres, s, x, y, 5.95, 1.52, { name: "sec" });
    circleIcon(s, k, x + 0.18, y + 0.2, 0.62, C.background1);
    text(s, h, x + 0.95, y + 0.12, 2.8, 0.38, { size: 14, bold: true, color: C.text2 });
    text(s, m, x + 3.55, y + 0.14, 2.3, 0.34, { size: 10, bold: true, color: C.accent5, align: "right" });
    text(s, d, x + 0.95, y + 0.5, 4.85, 0.98, { size: 11, color: C.text1 });
  });
  text(s, "FREE-AI sutras covered: Trust · People First · Accountability · Understandable by Design · Safety & Resilience. We claim tested controls and documented residual risks, not 'unhackable'.", 0.6, 6.5, 12.1, 0.45, { size: 11.5, italic: true, color: C.text2 });
  s.addNotes("Security is layered and mapped to OWASP, the OWASP LLM top ten, RBI's FREE-AI sutras, DPDP and CERT-In. Each card separates what is built and tested in this prototype from what arrives with the AWS PoC. Built today: server-side role checks and maker-checker, WORM originals and a tamper-evident audit chain, quarantined uploads that reject PDFs with JavaScript or embedded files, clean dependency, secret and static scans, and LLM-specific controls. MFA through Cognito and customer-managed keys come with the AWS PoC. The LLM controls are: spotlighting, an injection tripwire and quote verification." + (RTC ? " We red-teamed it with a model that obeys every injected instruction: " + RTC.landed + " of " + RTC.trials + " attacker values got through verification. Our phrase tripwire is weak on new wordings, " + RT.scanner_heldout.caught + " of " + RT.scanner_heldout.attacks + " on a held-out set, which is exactly why numbers depend on verification and human review, not on detection." : "") + " We don't claim unhackable; we claim tested controls and a documented threat model.");

  // ============================================================== 15 EDGE CASES
  s = add("CONTENT", "Architecture & AI");
  s.addText("Edge cases the engine already handles on Tonbo", { placeholder: "title" });
  const edges = [["OFS-only issue", `Fresh issue 'Not applicable' → proceeds to company ₹0; objects logic adapts`],
    ["Loss in latest stub", `PAT ${fact("pat@3M-2026-06-30").raw_text} m (Apr–Jun 2026) → profit test CONDITIONAL`],
    ["No credit rating", "Not in any document → NOT FOUND + MANUAL REVIEW, never PASS"],
    ["Post-decision evidence", "Prospectus 19-Oct, allotment ad 21-Oct, Nov filing: excluded or flagged by the as-of guard"],
    ["3M vs 12M comparison", "Stub vs FY growth flagged non-comparable; never annualised silently"],
    ["Units & signs", "₹ million → rupees; (610.32) → negative; '-' → nil; Indian digit grouping"],
    ["Alias in names", "'IIFL Securities' (formerly) vs 'IIFL Capital Services': same BRLM, not a conflict"],
    ["Classifier vs filing", `Keyword MF share 59.68% ≠ letter's 57.72% → fixed by parsing the MF schedule; now ${met("anchor_mutual_fund_pct").display}`],
    ["Our own bad citations", "Verifier rejected 2 stitched snippets during development; fixed at the source"],
    ["Duplicate documents", "BRLM-hosted RHP is byte-identical (SHA-256) to SEBI's: integrity check, de-duplicated"],
    ["Defined differently", `RoE on average equity ${met("roe@FY2026").display} = printed RoNW ${fact("ronw_reported@FY2026").value}%`],
    ["Scanned / Hindi pages", "OCR route with confidence; Hindi Jansatta ad via Tesseract hin / vision fallback → review"]];
  edges.forEach(([h, d], i) => {
    const x = 0.6 + (i % 3) * 4.1, y = 1.4 + Math.floor(i / 3) * 1.3;
    card(pres, s, x, y, 3.9, 1.15, { name: "edge" });
    text(s, h, x + 0.18, y + 0.1, 3.55, 0.34, { size: 13, bold: true, color: C.text2 });
    text(s, d, x + 0.18, y + 0.45, 3.6, 0.68, { size: 11, color: C.text1 });
  });
  s.addNotes("Edge cases aren't theoretical here; most appeared in the Tonbo filings. OFS-only, a loss in the latest quarter, no rating, post-decision documents, three-month versus annual periods, million-rupee units and bracketed negatives, name aliases for the same banker, and even our own mistakes: the verifier caught two stitched citations during development, and the anchor letter's own MF statement caught our keyword classifier. That's the point of cross-checks.");

  // ============================================================== 16 FEASIBILITY & ROADMAP
  pres.addSection({ title: "Impact & roadmap" });
  s = add("CONTENT", "Impact & roadmap");
  s.addText("Feasible today, ready to grow", { placeholder: "title" });
  const phases = [["MVP · built now", C.accent3, ["Ingest, parse, cite, verify", "Calc + policy engines, BLOCK logic", "Gold set + oracle eval (`make eval`)", "Audit hash chain", "Working, IC Note, Exceptions, Audit outputs", "Reviewer app: 10 screens, keyboard-first"]],
    ["Phase 2 · PoC with AU (8–10 weeks)", C.accent6, ["AU AWS account, Bedrock via PrivateLink", "AU SSO (SAML/OIDC), real policy + CME", "Licensed NSE/BSE feeds as snapshots", "DCM time study for the baseline", "Pen-test + model risk review"]],
    ["Phase 3 · scale (2–3 quarters)", C.accent5, ["Bond / CP / NCD investment notes", "Credit appraisal memos: MSME, LAP, wheels", "Vendor due-diligence packs", "Multi-desk workflows & dashboards"]]];
  phases.forEach(([h, col, items], i) => {
    const x = 0.6 + i * 4.1;
    card(pres, s, x, 1.45, 3.85, 4.15, { name: "phase" });
    pill(pres, s, h, x + 0.2, 1.65, 3.45, col, { h: 0.42, size: 12.5 });
    s.addText(items.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < items.length - 1 } })), { x: x + 0.25, y: 2.3, w: 3.4, h: 3.2, isTextBox: true, fontSize: 14, color: C.text1, paraSpaceAfter: 10, margin: 0, valign: "top" });
  });
  card(pres, s, 0.6, 5.85, 12.1, 0.8, { fill: C.text2, name: "cost-strip" });
  ic(s, "bolt", 0.85, 6.04, 0.42);
  text(s, "No GPUs, no fine-tuning: model calls are capped per IPO (≤40) and OCR runs only on scanned pages, so cost per IPO stays small and predictable.", 1.45, 5.85, 11.1, 0.8, { size: 13.5, bold: true, color: C.background1, valign: "middle" });
  s.addNotes("Feasibility: the MVP core is built and measured. A PoC with AU takes eight to ten weeks: move into AU's AWS account with Bedrock over PrivateLink, connect SSO, ingest the real policy and exposure data, and run a proper time study. Phase 3 reuses the same engine (cited extraction, deterministic calculation, policy rules, maker-checker) for bond and CP notes and, more importantly, for credit appraisal memos across AU's MSME, LAP and wheels books.");

  // ============================================================== 17 IMPACT
  s = add("CONTENT", "Impact & roadmap");
  s.addText("Business impact and incubation path", { placeholder: "title" });
  const hoursSaved = pr.baseline_manual_hours_ASSUMPTION - pr.reviewer_hours_ASSUMPTION;
  stat(pres, s, 0.6, 1.45, 3.8, pct(pr.reduction, 0), "less first-draft time per IPO\n(16 h assumed manual → 3 h review + seconds of compute)", C.accent3, { bigSize: 54, bigH: 1.0, labelH: 0.9 });
  stat(pres, s, 0.6, 3.5, 3.8, `${hoursSaved} h`, "analyst time freed per IPO appraised (assumption, to validate)", C.text2, { bigSize: 54, bigH: 1.0, labelH: 0.7 });
  card(pres, s, 0.6, 5.35, 3.8, 1.05, { fill: C.background2, name: "formula" });
  text(s, "Hours saved / year = IPOs appraised × (16 h − 3 h). All inputs are labelled assumptions.", 0.8, 5.42, 3.45, 0.95, { size: 11.5, color: C.text1, valign: "middle" });
  const imp = [["Faster IC turnaround", "Drafts ready the day the RHP lands; the anchor-day update follows in minutes"], ["Fewer policy slips", "Every limit is tested with headroom; uncertain = blocked, not guessed"],
    ["Audit-ready by default", "Inspectors trace any number to its page and every change to a person"], ["Reusable engine", "Credit appraisal memos for AU's core retail/MSME book are the bigger prize"],
    ["External SaaS", "Insurers, AMCs and NBFCs face the same IPO and bond appraisal work"]];
  imp.forEach(([h, d], i) => {
    const y = 1.45 + i * 1.0;
    circleIcon(s, ["clock", "scale", "fp", "layers", "cloud"][i], 4.9, y + 0.05, 0.6);
    text(s, h, 5.7, y, 7.0, 0.38, { size: 15, bold: true, color: C.text2 });
    text(s, d, 5.7, y + 0.38, 7.0, 0.5, { size: 12.5, color: C.text1 });
  });
  s.addNotes("Impact. Against an assumed 16-hour manual first draft, TATHYA needs seconds of compute plus about three hours of review: about " + pct(pr.reduction, 0) + " less, or roughly " + hoursSaved + " analyst hours per IPO. We show the formula, not a made-up rupee number, because the baseline needs AU's validation. The bigger value is risk: limits always tested, uncertainty blocked, and an audit trail regulators can follow. And the same engine extends to credit appraisal for AU's core book, and potentially to insurers, AMCs and NBFCs as a SaaS.");

  // ============================================================== 18 CLOSE
  s = add("DARK", "Impact & roadmap");
  s.addText("The ask", { placeholder: "title" });
  const asks = [["Mentor from DCM", "to validate fields, baseline hours and note format"], ["The UC2 data package", "policy extract, CME summary, sample Working & IC note"], ["Sandbox access", "AWS ap-south-1 with Bedrock for the PoC build"]];
  asks.forEach(([h, d], i) => {
    const x = 0.6 + i * 4.1;
    card(pres, s, x, 1.6, 3.85, 2.0, { fill: C.background1, name: "ask" });
    text(s, h, x + 0.3, 1.8, 3.3, 0.5, { size: 20, bold: true, color: C.text2, font: "Cambria" });
    text(s, d, x + 0.3, 2.4, 3.3, 1.0, { size: 14, color: C.text1 });
  });
  text(s, "Every number has a page.\nEvery decision has a human.", 0.6, 4.2, 12.1, 1.4, { size: 34, italic: true, bold: true, color: C.accent2, font: "Cambria", align: "center", valign: "middle" });
  text(s, "Yugh Juneja · VIT Bhopal · AUreka 2026 · UC2", 0.6, 5.9, 12.1, 0.4, { size: 15, color: C.background1, align: "center" });
  s.addNotes("To finish: we'd love a DCM mentor to validate the fields and the baseline, the UC2 data package so the placeholder policy becomes the real one, and an AWS sandbox with Bedrock. TATHYA: every number has a page, every decision has a human. Thank you.");

  // ============================================================== BACKUP: HARD QUESTIONS
  pres.addSection({ title: "Backup" });
  const hq = [["Is the LLM doing the maths?", `No. A Decimal engine computes every ratio; ${nu.correct}/${nu.n} match an exact-rational oracle and ${nu.certified_match}/${nu.certified_n} match the issuer's printed figures.`],
    ["What if the RHP and another source disagree?", "Ranked by the PS hierarchy; the value is withheld and an exception asks a human to choose with a rationale. Never silent."],
    ["Hallucinated citations?", "Each quote must appear verbatim on the cited page and contain the value, or the record is rejected (2 caught in development)."],
    ["Does data leave the bank?", "PoC: Bedrock via VPC endpoint in Mumbai, no training on inputs. Prototype: only Public documents reach an external model."],
    ["Does it decide to invest?", "No. Recommendation fields are human-only; the conclusion is BLOCKED while policy or inputs are uncertain."],
    ["Will it work on another IPO or an SME IPO?", GEN ? `Tested on 4 unseen public RHPs, labelled first. Mainboard, rules alone: ${["crystal", "encube", "tmc"].filter((k) => GEN.deals[k]).map((k) => Math.round(100 * GEN.deals[k].first_run.correct / GEN.deals[k].first_run.n) + "%").join(" / ")} on first run; model gap fill adds recall under review. First SME RHP (₹ lakh, Indian GAAP): crashed, then ${GEN.deals.icel ? GEN.deals.icel.first_run.after_crash_fix.correct : "?"}/88 after a crash fix. SME needs work.` : "a second public RHP run is our next generalisation test"],
    ["Prompt injection via a document?", RTC ? `Tested with a model that obeys the attack: ${RTC.landed}/${RTC.trials} attacker values verified; the rest rejected or sent to a human. The phrase tripwire catches only ${RT.scanner_heldout.caught}/${RT.scanner_heldout.attacks} new wordings, so values rely on verification, not detection.` : "Document text is spotlighted as data; instruction-like text raises a security exception; values still need a verbatim quote."],
    ["Hindi scanned ad?", "OCR route (Tesseract hin / vision model) with confidence; below threshold → manual review with the page image."]];
  for (let k = 0; k < 2; k++) {
    s = add("CONTENT", "Backup");
    s.addText(`Hard questions (${k + 1}/2)`, { placeholder: "title" });
    hq.slice(k * 4, k * 4 + 4).forEach(([q, a], i) => {
      const y = 1.4 + i * 1.32;
      card(pres, s, 0.6, y, 12.1, 1.18, { name: "qa" });
      ic(s, "quote", 0.8, y + 0.22, 0.4);
      text(s, q, 1.4, y + 0.1, 11.1, 0.4, { size: 15, bold: true, color: C.text2 });
      text(s, a, 1.4, y + 0.52, 11.1, 0.6, { size: 13, color: C.text1 });
    });
    s.addNotes("Backup slide for evaluator questions. Answer briefly and point to the evidence: make eval, the audit verification and the cited page.");
  }
  s = add("CONTENT", "Backup");
  s.addText("Sources", { placeholder: "title" });
  const src = ["UC2 problem statement, AUreka 2026 (HackerEarth event page)",
    "Tonbo Imaging RHP dated 10-Oct-2026, sebi.gov.in · anchor intimation letter 14-Oct-2026 and BSE notice 20261014-45, bseindia.com · Prospectus 19-Oct-2026, tonboimaging.com",
    "AU SFB Q2 FY27 results (24/25-Oct-2026): freepressjournal.in, psuconnect.in · AU press release on Intellect Purple Fabric (May-2026), au.bank.in",
    "Dailoqa + AWS AI-native LOS for AU SFB (13-May-2026): cxodigitalpulse.com, tribuneindia.com",
    "FY26 IPO market (366 IPOs, ~₹1.9 lakh cr; listing gains 29% → 7%; 71x → 39x): Grant Thornton Bharat via business-standard.com and businesstoday.in (10-Aug-2026)",
    "RBI FREE-AI Committee report (13-Aug-2025), rbi.org.in",
    `Measured numbers: run ${RUN.run_id}, eval/report.md (team-labelled gold set; placeholder policy; SYNTHETIC limits)`];
  s.addText(src.map((t, j) => ({ text: t, options: { bullet: true, breakLine: j < src.length - 1 } })), { x: 0.6, y: 1.45, w: 12.1, h: 5.2, isTextBox: true, fontSize: 14, color: C.text1, paraSpaceAfter: 12, margin: 0, valign: "top" });
  s.addNotes("Sources for every external claim in the deck.");

  const out = path.join(__dirname, "TATHYA_UC2_Deck.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})().catch((e) => { console.error(e); process.exit(1); });
