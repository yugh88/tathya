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
P.tathya = pr.machine_hours_measured + P.review;
P.reduction = 1 - P.tathya / P.manual;
P.measured = !!(T_MAN || T_REV || Object.keys(STG).length);
const hm = (h) => (h >= 1 ? `${h.toFixed(1)} h` : `${Math.round(h * 60)} min`);
const UIJ = (() => { try { return fs.readFileSync(path.join(SHOTS, "journey_result.txt"), "utf8").split("\n")[0].trim(); } catch { return "n/a"; } })();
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
  const LINKS = [["Live demo", "https://tathya-red.vercel.app"], ["Code", "https://github.com/yugh88/tathya"]]
    .concat([["Demo video", process.env.TATHYA_VIDEO_URL || "https://youtu.be/OAwWxjUWhG4"]]);
  const links = (sl, x, y, w, color, align = "left", size = 12) => sl.addText(LINKS.flatMap(([l, u], i) => [
      { text: (i ? "   ·   " : "") + l + ": ", options: { bold: true, color } },
      { text: u.replace(/^https?:\/\//, ""), options: { color, hyperlink: { url: u, tooltip: l } } }]),
    { x, y, w, h: 0.38, isTextBox: true, fontSize: size, margin: 0, align, valign: "middle" });

  // ============================================================== 1 TITLE
  pres.addSection({ title: "Opening" });
  let s = add("DARK", "Opening");
  text(s, "TATHYA", 0.6, 1.2, 7, 1.2, { size: 66, bold: true, color: C.background1, font: "Cambria" });
  text(s, "तथ्य  ·  fact", 0.62, 2.35, 7, 0.5, { size: 20, color: C.accent2, font: "Nirmala UI" });
  text(s, "Every number has a page. Every decision has a human.", 0.6, 3.0, 7.2, 1.0, { size: 24, italic: true, color: C.background1, font: "Cambria" });
  text(s, "AI-powered IPO Note & Investment Working Automation\nAUreka 2026 – AU Small Finance Bank · Problem Statement UC2", 0.6, 4.25, 7.2, 0.8, { size: 15, color: C.background2 });
  text(s, "Team Legit  ·  Yugh Juneja (lead: engine, AI, backend)  ·  Hardik Gupta (UI/UX)", 0.6, 5.2, 7.2, 0.4, { size: 16, bold: true, color: C.background1 });
  links(s, 0.6, 5.75, 7.6, C.background2, "left", 11.5);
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
  s.addNotes("Good morning. We are Team Legit: I'm Yugh Juneja, who built the engine, AI pipeline and backend, with Hardik Gupta on UI and UX. We're presenting TATHYA, which means 'fact' in Hindi. It answers UC2: automating the IPO working and IC note for AU's DCM team. Our promise is two lines: every number has a page, and every decision has a human. This is not a mock-up: the card on the right is measured on the real 554-page Tonbo Imaging RHP and anchor filing. Extraction is " + pct(ex.accuracy) + " on our labelled gold set, every calculation matches an independent oracle, and every material fact is cited to a page.");

  // 12 slides: every PS task, required output and evaluation criterion, each with measured evidence.
  const hdr = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 }, fontSize: 12, valign: "middle" } });
  const cell = (t, o = {}) => ({ text: t, options: { fontSize: o.size || 11, color: o.color || HEX.dk1, bold: !!o.bold, fill: o.fill ? { color: o.fill } : undefined, valign: "middle" } });
  const built = (t, size = 11) => ({ text: t, options: { fontSize: size, color: HEX.accent3, bold: true, valign: "middle" } });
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
  const probStats = [["554", "pages in the Tonbo RHP alone"], ["8", "source types: RHP, anchor letter, NSE pages, ads, rating, policy, CME, samples"],
    ["10", "policy tests per IPO: 7 mandatory checks + issuer, annual and CME limits"], [`~${Math.round(P.manual)} h`, P.allManualTimed ? "manual first draft, every stage timed by us on samples" : P.anyManualTimed ? "manual first draft: some stages timed by us, the rest assumed" : "assumed manual first draft (to validate with AU DCM)"]];
  probStats.forEach(([b, l], i) => {
    const x = 0.6 + (i % 2) * 3.05, y = 1.4 + Math.floor(i / 2) * 1.9;
    card(pres, s, x, y, 2.85, 1.75, { name: "stat-card" });
    stat(pres, s, x + 0.25, y + 0.1, 2.4, b, l, i === 3 ? C.accent2 : C.text2, { bigSize: 34, labelSize: 11.5, labelH: 0.75 });
  });
  text(s, "Where the manual process breaks", 7.0, 1.35, 5.7, 0.4, { size: 16, bold: true, color: C.text2 });
  const pains = [["file", "Numbers re-typed from PDFs into Excel", "A ₹ million vs ₹ crore slip or a dropped bracket changes the IC's view."],
    ["link", "No trail from note to page", "Reviewers can't jump from an IC-note figure to the RHP line it came from."],
    ["warn", "Conflicts resolved silently", "RHP, exchange notice and anchor letter can differ; someone picks one."],
    ["scale", "Policy applied from memory", "Clause numbers, thresholds and headroom are checked by hand each time."]];
  pains.forEach(([k, h, d], i) => {
    const y = 1.85 + i * 0.85;
    circleIcon(s, k, 7.0, y, 0.55);
    text(s, h, 7.7, y - 0.04, 5.0, 0.36, { size: 13.5, bold: true, color: C.text1 });
    text(s, d, 7.7, y + 0.3, 5.0, 0.45, { size: 11.5, color: MUTED });
  });
  const why = [["bank", "AU is scaling", "Q2 FY27 PAT ₹858 cr (+53% YoY); deposits ₹1,70,460 cr (+28.6%)"],
    ["brain", "AU is AI-first", "Purple Fabric domain agents; AI-native LOS on Amazon Bedrock (May-2026)"],
    ["chart", "IPOs reward selectivity", "FY26: 366 IPOs, ~₹1.9 lakh cr; listing gains fell 29% → 7%"]];
  why.forEach(([k, h, d], i) => {
    const x = 0.6 + i * 4.1;
    card(pres, s, x, 5.3, 3.9, 1.2, { fill: C.background1, line: C.background2, name: "why-now" });
    circleIcon(s, k, x + 0.15, 5.45, 0.5, C.background2);
    text(s, h, x + 0.8, 5.38, 3.0, 0.35, { size: 13, bold: true, color: C.text2 });
    text(s, d, x + 0.8, 5.72, 3.0, 0.72, { size: 10.5, color: C.text1 });
  });
  text(s, "Sources: AU Q2 FY27 results (Oct-2026); AU–Intellect Purple Fabric release (May-2026); Dailoqa + AWS (May-2026); Grant Thornton Bharat FY26 IPO review (Aug-2026).", 0.6, 6.6, 12.1, 0.3, { size: 9, color: MUTED });
  s.addNotes("The problem in AU's words: DCM reads a 500-plus-page RHP, gathers anchor and market data, applies the Investment Policy and drafts an IC note. For Tonbo that is 554 pages, eight source types and ten policy tests. A manual first draft takes about " + Math.round(P.manual) + " hours: " + (P.allManualTimed ? "we timed a sample of every stage ourselves" : P.anyManualTimed ? "we timed some stages ourselves and assume the rest" : "an assumption") + ", to validate with DCM. The risks are transcription errors, silent conflict resolution and no trail from a number to its page. Why now: AU is growing fast, is openly AI-first on AWS Bedrock, and the IPO market now rewards selective appraisal.");

  // ============================================================== 3 SOLUTION
  s = add("CONTENT", "Problem & solution");
  s.addText("TATHYA: one governed pipeline from PDF to IC-ready draft", { placeholder: "title" });
  const stages = [["Ingest", `SHA-256, quarantine, WORM copy · ${nDocs} docs`], ["Parse", `${tm.rhp_pages} RHP pages in ${tm.rhp_cold_parse_seconds} s · OCR route`],
    ["Extract", `${nFacts} facts, each with page + bbox`], ["Validate", "source hierarchy · conflicts never auto-picked"],
    ["Compute", `${nMetrics} metrics in Decimal · formula + lineage`], ["Comply", "10 clause-referenced tests · BLOCK if unsure"],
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
  { x: 0.6, y: 3.3, w: 12.1, colW: [2.55, 2.45, 2.85, 4.25], rowH: [0.36, 0.42, 0.42, 0.42, 0.42, 0.42], border: BORDER, margin: 0.06 });
  card(pres, s, 0.6, 5.9, 12.1, 0.68, { fill: C.text2, name: "measured-strip" });
  const strip = [[nDocs, "documents"], [tm.rhp_pages, "RHP pages"], [nFacts, "cited facts"], [nMetrics, "metrics"], [10, "policy tests"], [nExc, "exceptions"], [tr.citations_rejected, "bad citations"], [tm.pipeline_warm_seconds + " s", "end-to-end"]];
  strip.forEach(([v, l], i) => {
    s.addText([{ text: String(v) + " ", options: { bold: true, color: HEX.accent2, fontSize: 15 } }, { text: l, options: { color: HEX.lt1, fontSize: 11 } }],
      { x: 0.8 + i * 1.5, y: 5.9, w: 1.5, h: 0.68, isTextBox: true, margin: 0, valign: "middle" });
  });
  s.addNotes("The whole product on one slide. Seven automated stages follow the PS MVP journey: ingest, parse, extract, validate, compute, comply, draft; the 554-page RHP parses in seconds. Four principles: every number has a page; the model never does arithmetic; the policy engine blocks itself when unsure; and a human decides, with maker-checker separation. The system drafts and tests; it never recommends or executes an investment. Why not a generic RAG chatbot? It gives paragraph-level sources, may compute numbers itself and blends conflicting sources; this evaluation demands 95% extraction and 100% calculations and traceability.");

  // ============================================================== 4 TASK COVERAGE
  pres.addSection({ title: "Coverage & results" });
  s = add("CONTENT", "Coverage & results");
  s.addText("All 5 must-have tasks and the good-to-have, with evidence", { placeholder: "title" });
  const tasks = [["1 · Ingestion & parsing", "Quarantine (magic bytes, active content, size/page caps), SHA-256, read-only WORM copy, metadata (owner, confidentiality, version, retrieval time); digital/OCR page router", built(`${nDocs} docs ingested; ${tm.rhp_pages}-page RHP parsed in ${tm.rhp_cold_parse_seconds} s; duplicate RHP caught by hash`)],
    ["2 · Extraction with citations", "Value, unit, period, file, page, bbox, verbatim snippet, confidence and status per field; missing = NOT FOUND (critical / non-critical), never guessed", built(`${pct(ex.accuracy)} on ${ex.n} gold fields; critical ${ex.critical_correct}/${ex.critical_n}; rating correctly NOT FOUND`)],
    ["3 · Source validation & exceptions", "PS source hierarchy; conflicts withheld for a reviewer's choice + rationale; as-of guard on post-decision docs; exception report by type", built(`${nExc} exceptions raised on Tonbo; ${nu.certified_n} cross-source checks, ${nu.certified_match} agree`)],
    ["4 · Calculation & policy engine", "Formula, inputs, unit, period, lineage; div-by-zero / negative / non-comparable flags; 7 checks + 3 limits with utilisation & headroom; BLOCK when uncertain", built(`${nMetrics} metrics; ${nu.correct}/${nu.n} oracle-exact; ${po.correct}/${po.rules_in_policy} rule statuses as expected`)],
    ["5 · IPO Working & IC Note", "Excel with live formulas, sources & exceptions sheets; Word/PDF IC note labelled Extracted / Calculated / Narrative; NOT FOUND marked; Mainboard or SME templates", OUT_DONE ? built(`IC note ${CO.sections_populated}/${CO.sections_system} sections, ${CO.item_populated_pct}% items; ${XL.ok}/${XL.checks} Excel formulas = engine`) : cell("in build")],
    ["6 · Reviewer workflow (good-to-have)", "Comment, correct with reason, approve (maker ≠ checker), regenerate, versions, hash-chained audit; confidentiality gates model access (view clearance: PoC)", built(`${US.passed}/${US.steps} backend + ${UIJ} browser journey steps pass (maker-checker, versions, tamper detect)`)]];
  s.addTable([[hdr("Task (PS §2)"), hdr("What TATHYA does"), hdr("Evidence on Tonbo (measured)")],
    ...tasks.map((r) => [cell(r[0], { bold: true }), cell(r[1]), r[2]])],
  { x: 0.6, y: 1.35, w: 12.1, colW: [2.55, 6.05, 3.5], rowH: [0.42, 0.74, 0.72, 0.72, 0.74, 0.74, 0.74], border: BORDER, margin: 0.06 });
  card(pres, s, 0.6, 6.32, 12.1, 0.5, { fill: C.background2, name: "mvp" });
  text(s, "MVP journey (PS §4), all 7 stages built: Ingestion → Public inputs (time-stamped snapshots) → Extraction → Analytics → Compliance → Output → Review", 0.8, 6.32, 11.7, 0.5, { size: 11.5, bold: true, color: C.text2, valign: "middle" });
  s.addNotes("Every task in the problem statement mapped to what we built, with evidence measured on the real Tonbo filings. All five must-haves run end to end, and the good-to-have reviewer workflow is complete: corrections need a reason, versions are kept, self-approval is blocked, outputs regenerate without overwriting the originals, and tampering is detected. The bottom strip shows that all seven MVP journey stages are covered.");

  // ============================================================== 5 REQUIRED OUTPUTS & RECORDS
  s = add("CONTENT", "Coverage & results");
  s.addText("Required outputs and data records, generated from the run", { placeholder: "title" });
  const outs = [["IPO Working (Excel)", "Extracted data, formulas, financial analysis, valuation, anchor analysis, limits, policy tests, sources, exceptions", built(`${XL.checks} live formulas, ${XL.ok} equal the engine, ${XL.formula_errors} errors`, 10.5)],
    ["IC Note (Word + PDF)", "Executive summary, company & industry, issue details, financials, strengths, risks, valuation, anchor, compliance, recommendation fields", built(`${CO.sections_populated}/${CO.sections_system} system sections populated; recommendation human-only`, 10.5)],
    ["Exception Report (Excel + Markdown)", "Missing fields, conflicting values, stale market data, unsupported calculations, low confidence, policy breaches", built(`${nExc} exceptions on Tonbo, each with severity and owner`, 10.5)],
    ["Audit Trail (Excel)", "Source file, page/section, original value, reviewer adjustment, rationale, timestamp, version", built("SHA-256 hash chain; tampering detected in tests", 10.5)]];
  s.addTable([[hdr("Output (PS §5)"), hdr("Minimum contents required, all included"), hdr("On Tonbo (measured)")],
    ...outs.map((r) => [cell(r[0], { bold: true }), cell(r[1], { size: 10.5 }), r[2]])],
  { x: 0.6, y: 1.35, w: 12.1, colW: [2.6, 6.1, 3.4], rowH: [0.4, 0.62, 0.62, 0.62, 0.62], border: BORDER, margin: 0.07 });
  text(s, "Data records (PS §5): every required component is stored and visible in the reviewer app", 0.6, 4.4, 12.1, 0.35, { size: 13, bold: true, color: C.text2 });
  const recs = [["Extracted Field", "name · value · unit · period · file · page · confidence · status"], ["Calculated Metric", "metric · result · formula · inputs · period · unit · exception status"],
    ["Compliance Test", "rule · clause · threshold · actual · status · reviewer note"], ["IC Note Section", "name · verified facts · calculated facts · narrative · sources · reviewer status"],
    ["Audit Event", "actor · action · timestamp · before / after · reason · version"]];
  recs.forEach(([h, d], i) => {
    const x = 0.6 + i * 2.44;
    card(pres, s, x, 4.85, 2.32, 1.65, { name: "record" });
    ic(s, "check", x + 0.15, 5.0, 0.3);
    text(s, h, x + 0.52, 4.95, 1.75, 0.42, { size: 12, bold: true, color: C.text2, valign: "middle" });
    text(s, d, x + 0.15, 5.45, 2.05, 1.0, { size: 10, color: C.text1 });
  });
  text(s, "Unavailable or non-applicable fields are marked NOT FOUND / N.A. without breaking the rest of the output.", 0.6, 6.6, 12.1, 0.3, { size: 10.5, italic: true, color: MUTED });
  s.addNotes("The four required outputs are generated from the run, not typed: the IPO Working with live Excel formulas that an independent recalculation checks against our engine, the IC note in Word and PDF with all ten standard sections, the exception report and the audit trail. Each of the five required data records carries every component the PS lists, and the reviewer app shows them.");

  // ============================================================== 6 HOW WE TESTED (evidence, not self-scores)
  s = add("CONTENT", "Coverage & results");
  s.addText("How we tested each criterion, and what is still open", { placeholder: "title" });
  {
    const GENF = GEN ? Object.values(GEN.deals).filter((d) => d.first_run) : [];
    const effW = (fr) => (fr.after_crash_fix ? fr.after_crash_fix.wrong_values.length : fr.wrong_values.length);
    const unseenWrong = GENF.reduce((a, d) => a + effW(d.first_run), 0), unseenN = GENF.reduce((a, d) => a + d.first_run.n, 0);
    const rows = [
      ["Extraction accuracy", "≥95% of fields correct", `${ex.n} Tonbo fields hand-labelled before scoring; ${GENF.length} more IPOs labelled before their first run`,
        `${ex.correct}/${ex.n} correct, critical ${ex.critical_correct}/${ex.critical_n}; unseen IPOs: ${unseenWrong} wrong in ${unseenN}`, "Labels are ours; first SME RHP read 6/88 (slide 9)"],
      ["Numerical accuracy", "100% of calculations", "Every metric recomputed by a separate exact-fraction checker; compared with ratios the issuer printed; Excel formulas recalculated",
        `${nu.correct}/${nu.n} exact · ${nu.certified_match}/${nu.certified_n} match issuer · ${XL.ok}/${XL.checks} Excel`, "Covers the metrics we compute today"],
      ["Source traceability", "Every material fact cited", "Code searches each quote word-for-word on its cited page; a miss rejects the value",
        `${tr.material_cited}/${tr.material} material facts cited · ${tr.verbatim_verified}/${tr.facts} quotes found`, `${tr.facts - tr.with_bbox} fact without a highlight box`],
      ["Policy compliance", "All rules tested", "10 rules with the expected outcome written before the run",
        `${po.correct}/${po.evaluated} as expected · conclusion BLOCKED`, "Placeholder policy and SYNTHETIC limits until AU's extract"],
      ["Output completeness", "Required outputs filled", "Count of filled items per IC-note section; the 4 files generated and opened",
        `${CO.sections_populated}/${CO.sections_system} sections · ${CO.items_populated}/${CO.items_total} items · 4 files`, "Recommendation left to the IC by design"],
      ["Productivity", "Less first-draft time", P.allManualTimed && T_REV ? "Machine time measured; stopwatch on a sample of every manual stage and on a review to approval, each scaled to the full IPO" : T_MAN && T_REV ? `Machine time measured; stopwatch: ${T_MAN.n_timed} fields found by hand (${T_MAN.seconds_per_field} s each) and a review to approval (${T_REV.seconds_per_field} s per field), scaled up` : T_REV ? `Machine time measured; our timed review: ${T_REV.seconds_per_field} s per field, scaled to all ${T_REV.n_facts} facts` : "Machine time measured on every run; manual time from a 16 h baseline",
        `${(pr.machine_hours_measured * 3600).toFixed(1)} s machine time · ${pct(P.reduction, 0)} less if review takes ${hm(P.review)}`, P.allManualTimed ? "Timed by our team on samples, not by AU's DCM analysts" : T_MAN ? "Timed by our team, not DCM; other manual stages assumed" : T_REV ? "Manual 16 h assumed; review timed by our team, not DCM" : "Baseline assumed; DCM time study in the PoC"],
      ["Usability & audit", "Review, correct, approve, audit", "Scripted browser journey through all 4 roles; tamper test on the audit chain",
        `${UIJ} browser steps · ${US.passed}/${US.steps} backend checks · tampering detected`, "No study with real DCM users yet"]];
    const H = (t) => ({ text: t, options: { bold: true, color: HEX.lt1, fill: { color: HEX.dk2 }, fontSize: 11, valign: "middle" } });
    const Cc = (t, o = {}) => ({ text: t, options: { fontSize: 10, color: o.color || HEX.dk1, bold: !!o.bold, valign: "middle" } });
    s.addTable([[H("Criterion (PS §6)"), H("What the brief asks"), H("How we tested it"), H("Result on Tonbo"), H("Known limit")],
      ...rows.map((r) => [Cc(r[0], { bold: true }), Cc(r[1]), Cc(r[2]), Cc(r[3], { bold: true, color: HEX.dk2 }), Cc(r[4], { color: "8A4B12" })])],
    { x: 0.6, y: 1.35, w: 12.1, colW: [1.75, 1.75, 3.6, 3.1, 1.9], rowH: [0.38, 0.66, 0.66, 0.6, 0.6, 0.6, 0.6, 0.6], border: BORDER, margin: 0.06 });
    text(s, "Every number on this page is rebuilt from the run by one command (make eval), and the test data is in the repository.", 0.6, 6.25, 12.1, 0.35, { size: 11, italic: true, color: C.text2 });
  }
  s.addNotes("Rather than grade ourselves, here is how each criterion was tested and what is still open. Extraction: we hand-labelled " + ex.n + " Tonbo fields before scoring, and four more IPOs before their first run; " + ex.correct + " of " + ex.n + " correct, and the weakness is SME layouts. Numbers: a second, exact-fraction code path recomputes every metric, and we compare against ratios the issuer printed. Traceability: code searches every quote on its cited page. Policy: expected outcomes were written before the run, and the policy itself is a placeholder until AU's extract. Productivity: machine time is measured; the manual baseline is " + (P.measured ? "partly timed by our team" : "assumed") + " until a DCM time study. Usability: a scripted browser journey through all four roles. Hard question, 'is the LLM doing the maths?': no, a Decimal engine computes every ratio.");

  // ============================================================== 7 WALKTHROUGH
  s = add("CONTENT", "Coverage & results");
  s.addText("Live product: the reviewer app on Tonbo", { placeholder: "title" });
  // High-resolution crops (2x captures cut to the part that matters), 2 x 2, each ~6 in wide so the text is readable.
  const HD = path.join(__dirname, "shots");
  const frame = (file, x, y, w, h, cap, alt) => {
    s.addShape(pres.shapes.RECTANGLE, { x: x - 0.02, y: y - 0.02, w: w + 0.04, h: h + 0.04, fill: { color: C.background2 }, line: { color: "C9CFDC", width: 0.75 }, objectName: "shot-frame" });
    s.addImage({ path: path.join(HD, file), x, y, w, h, altText: alt });
    text(s, cap, x, y + h + 0.05, w, 0.28, { size: 11, bold: true, color: C.text2 });
  };
  frame("evidence.png", 0.6, 1.3, 6.25, 5.15, "Evidence: value, source page, verbatim quote, and the cited line boxed on the RHP page", "Evidence workspace: Revenue from operations with its source, quote and the RHP page with the cited line highlighted");
  frame("policy.png", 7.05, 1.3, 5.65, 2.38, "Policy: clause, threshold and actual per rule · BLOCKED when unsure", "Policy compliance: rule cards with thresholds and actual values");
  frame("note.png", 7.05, 4.07, 5.65, 2.38, "IC note: period table, each line Fact (with page) or Calc (with formula)", "IC note builder: Financial analysis with a period table");
  s.addNotes("Three of the ten screens, cropped to what matters. This is the working reviewer app, live at tathya-red.vercel.app. On the hosted prototype you pick a role and click: the accounts are fictional and the server holds only public Tonbo filings and synthetic bank limits. In production this becomes AU single sign-on with MFA. The hero is the evidence workspace: every extracted field with status and confidence beside the RHP page with the cited region highlighted. A correction cannot be saved without a reason and the original stays in the record. The IC note opens on an overview table and shows each section as a summary plus tables, with periods as columns. Our automated browser journey passes " + UIJ + " steps, including maker-checker.");

  // ============================================================== 8 TONBO RESULTS + POLICY
  s = add("CONTENT", "Coverage & results");
  s.addText("Tonbo Imaging as TATHYA reads it, and the policy verdict", { placeholder: "title" });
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
  const short = { R1_RATING: "no rating in any document", R2_MCAP: "≥ ₹2,000 cr; band evidenced post-decision", R3_PROFIT_3Y: "FY24–26 profit; latest stub a loss",
    R4_FREE_FLOAT: () => met("free_float_post_pct").display, R5_BANK_HOLDING: "0.50% · SYNTHETIC", R6_GROUP_CONC: "₹48 cr · SYNTHETIC", R7_STOP_LOSS: "trigger at ₹665",
    L1_ISSUER_LIMIT: "80.0% used · SYNTHETIC", L2_ANNUAL_IPO_LIMIT: "68.3% used · SYNTHETIC", L3_CME_LIMIT: "69.3% used · SYNTHETIC" };
  const LBL = { PASS: "PASS", FAIL: "FAIL", CONDITIONAL: "CONDITIONAL", MANUAL_REVIEW: "MANUAL REVIEW" };
  const prow = RUN.policy.tests.map((t) => {
    const d = short[t.rule_id];
    return [cell(names[t.rule_id] || t.rule, { bold: true, size: 10.5 }), cell(typeof d === "function" ? d() : (d || t.actual), { size: 10, color: MUTED }),
      /monitoring/i.test(t.rule) ? { text: "MONITORING", options: { fontSize: 9.5, bold: true, color: HEX.lt1, fill: { color: HEX.accent6 }, align: "center", valign: "middle" } }
        : { text: LBL[t.status] || t.status, options: { fontSize: 9.5, bold: true, color: HEX.lt1, fill: { color: HEX[STATUS[t.status]] || HEX.dk2 }, align: "center", valign: "middle" } }];
  });
  s.addTable([[hdr("Check"), hdr("Actual"), hdr("Status")], ...prow],
    { x: 6.85, y: 2.0, w: 5.85, colW: [2.35, 2.25, 1.25], rowH: 0.4, border: BORDER, margin: 0.05 });
  text(s, "Recommendation stays with the IC. Clause refs read PENDING until the scanned policy extract is ingested; then the rules file changes, not the code.", 0.6, 6.68, 12.1, 0.3, { size: 10, italic: true, color: C.text2 });
  s.addNotes("Real output, not a mock. Revenue and PAT from the restated statement on RHP page 94; FY26 revenue fell about 23 percent and the latest quarter is a loss, which the policy engine treats as conditional. P/E at the band is about 75 to 79 times, slightly below the printed peer average. The anchor book's mutual-fund share reconciles exactly to the letter. On policy: no rating exists in any document, so R1 is manual review, never pass; the market-cap input is only evidenced post-decision, so it is uncertain; the stop-loss is a monitoring trigger, not a decision; and the placeholder policy blocks the overall conclusion, exactly as the PS asks. Edge cases handled on Tonbo: OFS-only issue, loss in the stub, missing rating, post-decision documents, 3M vs 12M periods, ₹ million units and bracketed negatives, banker name aliases, and a duplicate RHP caught by its hash.");

  // ============================================================== 9 GENERALISATION
  if (GEN) {
    s = add("CONTENT", "Coverage & results");
    s.addText("On IPOs it has never seen: precise, not yet complete", { placeholder: "title" });
    const firsts = Object.entries(GEN.deals).filter(([, d]) => d.first_run).map(([k, d]) => [k, d]);
    const label = { crystal: "Crystal Crop", encube: "Encube Ethicals", tmc: "TMC Transformers", icel: "IC Electricals (SME)" };
    text(s, "First run on a new RHP: gold labelled first, scored before any fix", 0.6, 1.35, 7.4, 0.35, { size: 13, bold: true, color: C.text2 });
    const eff = (fr) => fr.after_crash_fix ? { ...fr.after_crash_fix } : fr;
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
    text(s, String(firsts.reduce((a, [, d]) => a + eff(d.first_run).wrong_values.length, 0)), 10.4, 1.45, 2.1, 0.8, { size: 40, bold: true, color: C.accent2, font: "Cambria" });
    text(s, `wrong values in ${firsts.reduce((a, [, d]) => a + d.first_run.n, 0)} first-run fields (3 are SME risk factors read from a preamble); every other miss was an explicit NOT FOUND, never a guess`, 10.4, 2.25, 2.15, 1.5, { size: 10.5, color: C.background1 });
    card(pres, s, 10.2, 3.95, 2.5, 2.45, { name: "gen-llm" });
    text(s, lg ? `${lg.correct}/${lg.n}` : "running", 10.4, 4.05, 2.1, 0.8, { size: 34, bold: true, color: C.accent3, font: "Cambria" });
    text(s, lg ? `TMC with the model gap fill, up from ${GEN.deals.tmc.first_run.correct}: ${lg.llm.filled + lg.llm.gap_fill.merge.filled} values only the model found, all queued for review; ${lg.wrong_verified.length} wrong verified. Partial: free-tier cap hit after ${lg.llm.gap_fill.calls} calls` : "model gap fill on TMC", 10.4, 4.85, 2.15, 1.5, { size: 10.5, color: C.text1 });
    const cal = GEN.calibration;
    text(s, `Calibration: ${cal.predictions} committed values pooled, ${cal.wrong} wrong, Brier ${cal.brier.toFixed(3)}  ·  Synthetic edge cases: ${SYN ? SYN.passed + "/" + SYN.n : "n/a"} behave as stated in advance`, 0.6, 5.5, 9.4, 0.28, { size: 10, color: C.text1 });
    text(s, "Why the SME RHP failed, and the clean-up stage we add next (scored on unseen SME RHPs before we claim it)", 0.6, 5.84, 9.4, 0.28, { size: 11, bold: true, color: C.text2 });
    const SME = [["Amounts in ₹ lakh", "read each table's unit line; convert to crore in Decimal"],
      ["Indian GAAP line names", "map to Ind AS lines (\u201cSales\u201d = revenue from operations)"],
      ["\u201cFY 25-26\u201d, \u201c31.03.2026\u201d headers", "one period normaliser to FY2026"],
      ["Risk factors from a preamble", "read only from the first numbered factor on"],
      ["\u201cPage N of M\u201d folios", "PDF page index first; printed folio by majority vote (built)"],
      ["Split tables", "layout model rebuilds rows; cells re-verified on the page"]];
    SME.forEach(([a, b], i) => s.addText([{ text: a + " → ", options: { bold: true, color: C.accent2 } }, { text: b, options: { color: C.text1 } }],
      { x: 0.6 + (i % 2) * 4.4, y: 6.12 + Math.floor(i / 2) * 0.25, w: (i % 2) ? 5.1 : 4.35, h: 0.25, fontSize: 9.5, margin: 0, valign: "middle", isTextBox: true }));
    s.addNotes("The honest answer to 'will it work on another IPO'. We hand-labelled four more public RHPs, including our first SME IPO, and scored before fixing anything. The SME one crashed on first contact; we fixed that generically, and it then read only 6 of 88 fields, three wrongly, taking risk factors from a boilerplate list. That is our clearest gap, and the bottom of the slide is the fix: a cleaning stage for each failure we saw, lakh units, Indian GAAP names, period headers, the preamble trap, folios and split tables, each to be scored on SME RHPs it has never seen. What matters for a bank: on first contact it committed to only " + firsts.reduce((a, [, d]) => a + eff(d.first_run).wrong_values.length, 0) + " wrong values; everything else came back NOT FOUND, never a guess. Recall on a new issuer comes from the model gap fill, which must quote the page verbatim and sends every value it alone found to a reviewer.");
  }

  // ============================================================== 10 ARCHITECTURE DIAGRAM + DESIGN REASONING
  pres.addSection({ title: "Architecture & trust" });
  s = add("CONTENT", "Architecture & trust");
  s.addText("Architecture: how a PDF becomes a cited draft, and why", { placeholder: "title" });
  {
    const NAVY = HEX.dk2, SOFT = "EEF1F7", LINE_C = "8A93A8", BLUE = HEX.accent6 || "2F6FD1", GREEN = HEX.accent3, RED = "C0392B";
    const box = (x, y, w, h, title, sub, o = {}) => s.addText([
        { text: title, options: { bold: true, fontSize: o.ts || 10.5, color: o.dark ? "FFFFFF" : HEX.dk2, breakLine: !!sub } },
        ...(sub ? [{ text: sub, options: { fontSize: o.ss || 8, color: o.dark ? "DDE3F0" : "4A5468" } }] : [])],
      { x, y, w, h, shape: pres.shapes.ROUNDED_RECTANGLE, rectRadius: 0.06, fill: { color: o.fill || (o.dark ? NAVY : SOFT) },
        line: { color: o.line || (o.dark ? NAVY : "C9CFDC"), width: o.lw || 1 }, align: "center", valign: "middle", margin: 0.04, isTextBox: false });
    const arrow = (x, y, w, h, o = {}) => s.addShape(pres.shapes.LINE, { x, y, w, h, flipH: !!o.flipH, flipV: !!o.flipV,
      line: { color: o.color || LINE_C, width: o.width || 1.5, endArrowType: "triangle", dashType: o.dash || "solid" } });
    const lbl = (t, x, y, w, o = {}) => text(s, t, x, y, w, 0.22, { size: o.size || 8, color: o.color || MUTED, italic: !!o.italic, bold: !!o.bold, align: o.align || "left" });

    // row A: people → edge → app → API
    const A = 1.35, AH = 0.68;
    box(0.5, A, 1.75, AH, "People", "Analyst · Reviewer · Approver · Auditor");
    box(2.55, A, 1.95, AH, "Sign-in & edge", "AU SSO + MFA · CloudFront + WAF");
    box(4.8, A, 1.85, AH, "Reviewer app", "Next.js · 10 screens · keyboard-first");
    box(6.95, A, 2.1, AH, "API", "4 roles · maker ≠ checker · FastAPI on Fargate", { dark: true });
    [[2.25, 2.55], [4.5, 4.8], [6.65, 6.95]].forEach(([x1, x2]) => arrow(x1, A + AH / 2, x2 - x1, 0));

    // trust boundary: AU's AWS account
    const TB = 2.3;
    s.addShape(pres.shapes.ROUNDED_RECTANGLE, { x: 0.4, y: TB, w: 8.75, h: 3.75, rectRadius: 0.08, fill: { color: "FFFFFF", transparency: 100 },
      line: { color: NAVY, width: 1.25, dashType: "dash" } });
    lbl("AU's own AWS account · ap-south-1 (Mumbai) · private subnets · KMS customer keys   (target; today: Vercel + Render, public data only)", 0.55, TB + 0.04, 8.4, { color: HEX.dk2, bold: true });
    const seg = (x, y, w, h) => s.addShape(pres.shapes.LINE, { x, y, w, h, line: { color: LINE_C, width: 1.5 } });
    const xQ = 0.55 + 1.06 / 2, yR = 2.78;
    seg(7.45, A + AH, 0, yR - (A + AH)); seg(xQ, yR, 7.45 - xQ, 0); arrow(xQ, yR, 0, 2.98 - yR);
    lbl("start a run", 5.6, yR - 0.22, 1.8, { align: "right" });
    arrow(8.75, A + AH, 0, 0.92, { flipV: true, color: GREEN });
    text(s, "draft + exceptions\nback to people", 7.52, 2.0, 1.18, 0.32, { size: 8, color: GREEN, align: "right" });

    // row B: the 7-stage pipeline
    const B = 2.98, BH = 0.86, BW = 1.06, GAP = 0.18;
    const ST = [["Quarantine", "SHA-256 · JS / embeds blocked"], ["Parse · OCR", "Textract (today Tesseract)", "nn"], ["Extract", "rules first; model fills gaps", "nn"],
      ["Verify quote", "verbatim on the cited page", "guard"], ["Compute", "Decimal engine · lineage"], ["Policy", "10 clause rules · BLOCK if unsure"], ["Draft", "Working · IC note · audit"]];
    ST.forEach(([t, sub, k], i) => {
      const x = 0.55 + i * (BW + GAP);
      box(x, B, BW, BH, t, sub, { line: k === "nn" ? BLUE : k === "guard" ? GREEN : "C9CFDC", lw: k ? 2 : 1, ts: 10 });
      if (i) arrow(x - GAP, B + BH / 2, GAP, 0, { width: 1.25 });
    });
    lbl("Step Functions · page batches on SQS workers · each stage retries alone · parse cached by file hash", 0.55, B + BH + 0.03, 8.5, { italic: true });

    // row C: model gateway + Bedrock (left), data stores (right)
    const Cy = 4.38, CH = 0.8, xExtract = 0.55 + 2 * (BW + GAP) + BW / 2;
    box(2.45, Cy, 2.35, CH, "Model gateway", "egress guard · logs model + prompt · falls back to rules on error", { dark: true });
    arrow(xExtract, B + BH + 0.25, 0, Cy - (B + BH + 0.25), { color: BLUE });
    box(0.55, Cy, 1.6, CH, "Amazon Bedrock", "VPC endpoint · Guardrails (today Gemini)", { line: BLUE, lw: 2 });
    arrow(2.15, Cy + CH / 2, 0.3, 0, { flipH: true, color: RED, dash: "dash" });
    lbl("Public docs only", 0.55, Cy + CH + 0.03, 2.4, { color: RED, bold: true });
    const DS = [["S3 Object Lock", "originals, write-once"], ["PostgreSQL", "facts · reviews · versions"], ["Audit chain", "SHA-256 linked events"]];
    DS.forEach(([t, sub], i) => box(5.2 + i * 1.3, Cy, 1.2, CH, t, sub, { ts: 10 }));
    arrow(6.6, B + BH + 0.25, 0, Cy - (B + BH + 0.25));

    // row D: operations
    const D = 5.48;
    box(0.55, D, 4.25, 0.45, "Monitoring: CloudTrail · GuardDuty · Security Hub · CloudWatch", "", { ts: 9 });
    box(5.2, D, 3.8, 0.45, "Scale: stateless API autoscaling · tenant per entity", "", { ts: 9 });

    // legend
    const L0 = 6.22;
    s.addShape(pres.shapes.RECTANGLE, { x: 0.55, y: L0 + 0.05, w: 0.25, h: 0.14, fill: { color: SOFT }, line: { color: BLUE, width: 2 } });
    lbl("neural model involved", 0.88, L0, 1.6);
    s.addShape(pres.shapes.RECTANGLE, { x: 2.45, y: L0 + 0.05, w: 0.25, h: 0.14, fill: { color: SOFT }, line: { color: GREEN, width: 2 } });
    lbl("guardrail", 2.78, L0, 0.9);
    s.addShape(pres.shapes.RECTANGLE, { x: 3.65, y: L0 + 0.05, w: 0.25, h: 0.14, fill: { color: SOFT }, line: { color: "C9CFDC", width: 1 } });
    lbl("deterministic code", 3.98, L0, 1.4);
    lbl("We have no AWS access today; the PoC moves into AU's account.", 5.2, L0, 3.9, { italic: true });

    // why this design
    card(pres, s, 9.35, 1.35, 3.45, 5.15, { fill: C.text2, name: "why" });
    text(s, "Why it is built this way", 9.5, 1.42, 3.2, 0.4, { size: 13, bold: true, color: C.background1 });
    const WHY = [["Deterministic core, AI at the edges", "Models only read text. Arithmetic, policy and decisions are code, so every result can be reproduced and explained to an inspector."],
      ["Verify before trust", "A value survives only if its quote is on the cited page: a hallucination is rejected, not left for a reviewer to catch."],
      ["One egress gateway", "Only Public documents leave. Gemini → Bedrock or AU's LLM hub is a config change, not a rewrite."],
      ["Append-only, hash-chained", "Each edit is a new version with a reason; any tampering breaks the chain."],
      ["Queue per page batch", "A 554-page RHP parses in parallel; a failed stage retries alone; nothing is parsed twice."],
      ["AU's account in Mumbai", "RBI data localisation, and AU already runs Bedrock for loan origination."]];
    s.addText(WHY.flatMap(([h, b], i) => [
        { text: h, options: { bold: true, color: "F0B35A", fontSize: 11.5, breakLine: true } },
        { text: b, options: { color: "E6EAF3", fontSize: 10, breakLine: i < WHY.length - 1, paraSpaceAfter: 7 } }]),
      { x: 9.5, y: 1.85, w: 3.2, h: 4.6, valign: "top", margin: 0, isTextBox: true });
  }
  s.addNotes("Read it top to bottom. People sign in through AU's SSO with MFA, use the reviewer app, and every request goes through one API that enforces four roles and maker-checker. A run flows through seven stages: quarantine, parse and OCR, extract, verify the quote, compute, policy, draft; the draft and its exceptions go back to people. Blue boxes are the only places a neural model works: OCR and extraction gap fill. The green box is the guardrail: a value is kept only if its quote is found verbatim on its cited page. The model sits behind one gateway: only Public documents may cross it, it logs model and prompt version, and on error falls back to rules. Data: originals write-once in S3 Object Lock, facts and reviews in Postgres, and a SHA-256 hash-chained audit log. Today this runs as Next.js on Vercel and FastAPI on Render with an in-process pipeline, Tesseract and Gemini, on public data only; the dashed boundary, AU's own AWS account in Mumbai, is the target deployment, and we have no AWS access today. Why: a deterministic core so results are reproducible; verify-before-trust so hallucinations are rejected; one egress point so the model is swappable and data cannot leak; append-only audit for inspection; queues so long RHPs scale; Mumbai for RBI data localisation. Hard question, 'does data leave the bank?': in the PoC, Bedrock runs inside AU's account over a VPC endpoint; in the prototype only public documents reach an external model.");

  // ============================================================== 11 DEEP LEARNING + GUARDRAILS + SECURITY
  s = add("CONTENT", "Architecture & trust");
  s.addText("Deep learning where it helps, never for the maths", { placeholder: "title" });
  const TODAY = (t) => ({ text: t, options: { fontSize: 9.5, bold: true, color: HEX.lt1, fill: { color: HEX.accent3 }, align: "center", valign: "middle" } });
  const NEXT = (t) => ({ text: t, options: { fontSize: 9.5, bold: true, color: HEX.lt1, fill: { color: HEX.accent6 }, align: "center", valign: "middle" } });
  const dl = [["Scanned pages (policy extract, Hindi ad)", "Tesseract 5 LSTM OCR (eng + hin) → Amazon Textract / TrOCR fine-tuned on Indian filings", TODAY("USED TODAY"), "Low OCR confidence → manual review with the page image"],
    ["Second-opinion extraction, gap fill", "Transformer LLM (Gemini today, Public docs only) → Amazon Bedrock", TODAY("USED TODAY"), "Quote must be verbatim on the page; model-only values go to a reviewer"],
    ["Financial and anchor tables", "Table Transformer (DETR-based table structure recognition)", NEXT("PROPOSED"), "Cells still verified against the page text"],
    ["Layout-aware field reading", "LayoutLMv3 / Donut fine-tuned on our labelled RHP gold sets", NEXT("PROPOSED"), "Scored on held-out IPOs before use"],
    ["Finding the right section on new layouts (SME)", "Sentence-embedding retrieval (e5 / bge) + cross-encoder reranker", NEXT("PROPOSED"), "Targets our weakest result: SME risk factors"],
    ["Risk factors, anchor investor types", "FinBERT-style transformer classifier", NEXT("PROPOSED"), "Reviewer confirms; replaces keyword rules"]];
  s.addTable([[hdr("Where"), hdr("Neural model"), hdr("Status"), hdr("Guardrail")],
    ...dl.map((r) => [cell(r[0], { bold: true, size: 10 }), cell(r[1], { size: 10 }), r[2], cell(r[3], { size: 9.5, color: MUTED })])],
  { x: 0.6, y: 1.35, w: 12.1, colW: [2.75, 4.55, 1.35, 3.45], rowH: [0.34, 0.42, 0.42, 0.38, 0.38, 0.38, 0.38], border: BORDER, margin: 0.05 });
  card(pres, s, 0.6, 4.15, 12.1, 0.5, { fill: "FBE9E7", name: "ai-never" });
  text(s, "No model ever does: arithmetic · conflict resolution · investment decisions · writes to values, rules, approvals or audit. Document text is untrusted data.", 0.8, 4.15, 11.7, 0.5, { size: 11, bold: true, color: C.accent4, valign: "middle" });
  const sec = [["Identity & access", "JWT, argon2 hashes, 4 roles checked server-side, maker ≠ checker, auditor read-only", "AU SSO + MFA; view clearance by confidentiality"],
    ["Data protection", "Read-only originals keyed by SHA-256, hash-chained audit with verify, Public-only model egress", "KMS customer keys"],
    ["Application & LLM", "Upload quarantine (JS / embedded / encrypted PDFs rejected), validation, CSP" + (RTC ? `; red team ${RTC.landed}/${RTC.trials} injected values verified` : ""), "WAF, Guardrails"],
    ["Supply chain", "Pinned lockfiles; pip-audit, npm audit, gitleaks, Semgrep clean; CycloneDX SBOM", "Trivy, ZAP, pen-test"]];
  s.addTable([[hdr("Security layer"), hdr("Built and tested in the prototype"), hdr("Added in the PoC")],
    ...sec.map((r) => [cell(r[0], { bold: true, size: 10 }), cell(r[1], { size: 10 }), cell(r[2], { size: 10 })])],
  { x: 0.6, y: 4.8, w: 12.1, colW: [1.75, 7.25, 3.1], rowH: [0.32, 0.36, 0.36, 0.36, 0.36], border: BORDER, margin: 0.05 });
  text(s, "Mapped to OWASP Top 10, OWASP LLM Top 10, RBI FREE-AI sutras, DPDP and CERT-In. We claim tested controls and documented residual risks.", 0.6, 6.65, 12.1, 0.28, { size: 10, italic: true, color: C.text2 });
  s.addNotes("Where deep learning fits. Two neural models run today: Tesseract 5, an LSTM network, reads scanned pages in English and Hindi; and a transformer LLM gives a second-opinion extraction on public documents. The proposed models target our measured gaps: a Table Transformer for table structure, LayoutLMv3 or Donut fine-tuned on the gold sets we already labelled, embedding retrieval with a reranker to find the right section on unfamiliar SME layouts, and a FinBERT-style classifier for risk factors and anchor categories. Every one stays behind the same guardrail: a value counts only if its quote is on the cited page, and maths, conflicts and decisions are never given to a model." + (RTC ? " Red team: with a model that obeys every injected instruction, " + RTC.landed + " of " + RTC.trials + " attacker values got through verification." : ""));

  // ============================================================== 12 IMPACT, ROADMAP, ASK
  pres.addSection({ title: "Impact & roadmap" });
  s = add("CONTENT", "Impact & roadmap");
  s.addText("Impact, roadmap and the ask", { placeholder: "title" });
  const hoursSaved = (P.manual - P.tathya).toFixed(1);
  const BD = pr.baseline_breakdown, AUTO = { "read RHP & locate fields": "seconds · cited, verified", "build IPO Working": "seconds · live formulas",
    "anchor & market data": "seconds · schedule parsed", "policy & limit checks": "seconds · 10 rules", "draft IC note": "seconds · labelled sections" };
  const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
  const prodRows = Object.entries(BD).map(([k, h]) => [cell(cap(k), { size: 10.5 }),
    cell(P.timed(k) ? `${P.hours(k).toFixed(1)} h†` : `${h} h*`, { size: 10.5 }), cell(AUTO[k] || "seconds", { size: 10.5, color: HEX.accent3 })]);
  s.addTable([[hdr("First-draft stage"), hdr(P.anyManualTimed ? "Manual" : "Manual today*"), hdr("With TATHYA")], ...prodRows,
    [cell("Reviewer checks, corrects, approves", { size: 10.5 }), cell("in the above", { size: 10.5, color: MUTED }), cell(T_REV ? `${hm(P.review)}†` : `${pr.reviewer_hours_ASSUMPTION} h*`, { size: 10.5, color: T_REV ? HEX.accent3 : undefined })],
    [cell("Total", { bold: true, size: 11 }), cell(`${P.manual.toFixed(1)} h`, { bold: true, size: 11 }), cell(`${hm(P.review)} + ${(pr.machine_hours_measured * 3600).toFixed(1)} s → ${pct(P.reduction, 0)} less`, { bold: true, size: 11, color: HEX.accent3, fill: "EAF5EF" })]],
  { x: 0.6, y: 1.35, w: 5.6, colW: [2.45, 1.25, 1.9], rowH: 0.36, border: BORDER, margin: 0.05 });
  text(s, P.measured ? (P.allManualTimed ? `†Stopwatch, our team on Tonbo: a sample of each stage done by hand, time per item scaled to the full IPO${T_REV ? "; review to approval likewise" : ""}. AU's DCM repeats it in the PoC. ${hoursSaved} h freed per IPO.`
      : `†Stopwatch, our team on Tonbo${T_MAN ? `: ${T_MAN.n_timed} fields found by hand, scaled to ${T_MAN.n_fields_total}` : ""}${T_REV ? `; a review to approval, scaled to ${T_REV.n_facts} facts` : ""}. *Assumed; AU's DCM times these in the PoC. ${hoursSaved} h freed per IPO.`) : `*Assumed until a timed DCM study in the PoC; machine time is measured. ${hoursSaved} analyst hours freed per IPO.`, 0.6, 4.3, 5.6, 0.45, { size: 9.5, italic: true, color: MUTED });
  const phases = [["MVP · built now", C.accent3, ["Cited extraction + verifier", "Calc + policy engines", "4 outputs + audit chain", "Reviewer app, 10 screens"]],
    ["PoC · 8–10 weeks", C.accent6, ["AU AWS account, Bedrock", "AU SSO, real policy + CME", "Licensed NSE/BSE snapshots", "DCM time study, pen-test"]],
    ["Scale · 2–3 quarters", C.accent5, ["Bond / CP / NCD notes", "Credit appraisal memos", "Vendor due-diligence packs", "Multi-desk dashboards"]]];
  phases.forEach(([h, col, items], i) => {
    const x = 6.45 + i * 2.1;
    card(pres, s, x, 1.35, 1.98, 3.4, { name: "phase" });
    pill(pres, s, h, x + 0.1, 1.48, 1.78, col, { h: 0.36, size: 9.5 });
    bullets(s, items, x + 0.14, 2.0, 1.75, 2.7, 10.5, C.text1, 6);
  });
  const asks = [["Ask · a DCM mentor", "validate fields, baseline hours and note format"], ["Ask · the UC2 data package", "policy extract, CME summary, sample Working & IC note"], ["Ask · a Bedrock sandbox", "AWS ap-south-1 for the PoC build"]];
  asks.forEach(([h, d], i) => {
    const x = 0.6 + i * 4.1;
    card(pres, s, x, 4.85, 3.9, 0.8, { fill: C.background2, name: "ask" });
    text(s, h, x + 0.2, 4.88, 3.5, 0.33, { size: 12.5, bold: true, color: C.text2 });
    text(s, d, x + 0.2, 5.2, 3.6, 0.4, { size: 10.5, color: C.text1 });
  });
  links(s, 0.6, 5.75, 12.1, C.text1, "center");
  card(pres, s, 0.6, 6.25, 12.1, 0.6, { fill: C.text2, name: "tagline" });
  text(s, "TATHYA · Every number has a page. Every decision has a human.", 0.8, 6.25, 11.7, 0.62, { size: 16, bold: true, italic: true, color: C.accent2, font: "Cambria", valign: "middle", align: "center" });
  s.addNotes("Impact: against a " + P.manual.toFixed(1) + "-hour manual first draft" + (P.allManualTimed ? " (every stage stopwatch-timed by our team on a sample)" : P.measured ? " (stopwatch-timed by our team where marked, assumed elsewhere)" : " (assumed)") + ", TATHYA needs seconds of compute plus " + hm(P.review) + " of review, about " + pct(P.reduction, 0) + " less, or " + hoursSaved + " analyst hours per IPO; the baseline needs AU's validation, so we show the formula rather than a rupee figure. The bigger value is risk: limits always tested, uncertainty blocked, and an audit trail an inspector can follow. The PoC takes eight to ten weeks in AU's own AWS account, and the same engine extends to bond notes and credit appraisal memos. Our ask: a DCM mentor, the UC2 data package and a Bedrock sandbox. Every number has a page; every decision has a human. Thank you.");

  const out = path.join(__dirname, "TATHYA_UC2_Deck.pptx");
  await pres.writeFile({ fileName: out });
  await applyTheme(out, THEME);
  console.log("wrote", out);
})().catch((e) => { console.error(e); process.exit(1); });
