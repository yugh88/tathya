# Demo video scripts

Setup: record the live app (https://tathya-red.vercel.app, one-click demo roles) or run locally with `make ingest && make outputs && make api` and `cd frontend && npm run dev`. Demo users: asha (analyst), ravi (reviewer), meera (approver). Screen 1440×900, browser zoom 100%.

## 2-minute version (submission video)

Record the live app at https://tathya-red.vercel.app (one-click demo roles, no password typing), 1440×900, browser zoom 100%. Open the login page a minute early so the demo server is awake ("Demo server ready"). Overlays are animated captions added in the editor; every number is measured (`make eval`).

| Time | Scene | On screen (action + animated overlay) | Narration | PS item it proves |
|---|---|---|---|---|
| 0:00–0:10 | Hook | Title card: TATHYA / तथ्य. Counter animates 554 pages → 4 seconds | "A 554-page prospectus. An IC note that takes a day by hand. TATHYA drafts it in seconds, and every number has a page." | Problem |
| 0:10–0:22 | Workflow | Animated 7-chevron pipeline lights up in turn: Ingest → Parse → Extract → Validate → Compute → Comply → Draft, with a human icon approving at the end | "Ten documents go in. Out come the IPO Working, the IC note, the exception report and the audit trail. A human approves every one." | MVP journey, required outputs |
| 0:22–0:32 | Ingestion | Click "Analyst: Asha", then Ingestion: register with SHA-256, confidentiality, retrieval time. Overlay: "Scanned pages → OCR · duplicates caught by hash" | "Each file is fingerprinted, classified by confidentiality and time-stamped. Scanned pages go through OCR." | Task 1 |
| 0:32–0:52 | Evidence (hero) | Fields tab: press J, J; the RHP page highlights the exact line. Overlay: "201 facts · each cited to page + quote · 99.2% on our gold set" | "Every value sits next to its page, with the line highlighted. If the quote is not on that page, the value is rejected. Missing values say NOT FOUND, never a guess." | Task 2 · Extraction 20% · Traceability 15% |
| 0:52–1:02 | Conflicts | Conflicts tab: two sources disagree; pick one, type a rationale | "When sources disagree, TATHYA never picks silently. A person chooses, with a reason." | Task 3 |
| 1:02–1:14 | Calculations | Analysis → Calculations: expand P/E; formula, inputs, unrounded value. Overlay: "47/47 exact vs an independent check · 75/75 Excel formulas" | "Every ratio shows its formula and inputs. The maths is exact decimal arithmetic, never the AI." | Task 4 · Numerical 20% |
| 1:14–1:26 | Policy | Policy tab: 14 tiles (10 bank rules + 4 RBI rules); zoom on the red "Conclusion blocked" banner | "All fourteen policy checks run, with clause, threshold and headroom. The policy file is a placeholder, so TATHYA blocks the conclusion instead of guessing." | Task 4 · Policy 15% |
| 1:26–1:40 | IC note | Output → IC note: overview table (9/9 sections), open Financial analysis (FY columns); Regenerate; files appear | "The IC note follows the bank's ten sections, each line labelled fact, calculation or narrative. The recommendation stays with the committee." | Task 5 · Completeness 10% |
| 1:40–1:50 | Review + audit | Sign in as Meera, approve (maker ≠ checker); Audit: "Hash chain verified" | "Corrections need a reason, the editor can't approve their own work, and every action is hash-chained, so tampering shows." | Task 6 (good-to-have) · Usability & audit 10% |
| 1:50–2:00 | Scorecard | Animated checklist, each line ticking: Extraction 99.2% (≥95) · Numerical 100% · Traceability 100% · Policy 10/10 tested · Completeness 9/9 · Draft time −81%* · Review journey 29/29. Footer: "*vs an assumed 16 h manual baseline" | "Every acceptance target in the brief, measured on the real Tonbo filings. TATHYA: every number has a page, every decision has a human." | All 7 criteria |

Words ≈ 270 (about 2:00 at a calm pace). Do not say "10/10"; let the ticks show each target met. Keep the footnote on the draft-time figure.

## 5-minute version

1. **Problem (0:00–0:30).** FY26: 366 IPOs. Each one has 500+ pages, multiple sources, and policy checks done by hand.
2. **Ingestion (0:30–1:00).** *Ingestion* screen: the source register shows SHA-256, confidentiality, version date and retrieval time for market snapshots. Mention quarantine: PDFs with JavaScript or embedded files are rejected.
3. **Evidence workspace (1:00–2:00).** Keyboard review: `j`/`k` to move, `a` to accept, `c` to correct, `n` for N/A. Show one low-confidence item and the page highlight. Mention that only Public documents ever reach the external model.
4. **Conflicts and exceptions (2:00–2:40).** Open a conflict: two sources disagree, the value is withheld and the reviewer picks one with a rationale. *Exceptions* screen: missing, stale, low confidence, policy.
5. **Calculations and policy (2:40–3:30).** One metric's lineage; division-by-zero and non-comparable flags; the seven checks; utilisation and headroom against SYNTHETIC limits; BLOCKED and why.
6. **IC note and audit (3:30–4:15).** Regenerate after the correction and show the changed line. *Audit*: hash chain verify, CSV export. Log in as `meera` (approver) to approve; maker ≠ checker means no one who edited or reviewed the run can approve it.
7. **Honesty and next steps (4:15–5:00).** *Productivity* screen and the eval report. On three mainboard IPOs it had never seen, the rules alone read 18–42% of fields on the first run with 2 wrong values in 332; the rest came back as NOT FOUND. The first SME RHP crashed on first contact and scored 6/88 after a crash fix, so SME is our clearest gap. The model gap fill adds recall under review. Next steps: AU's templates and policy, an SME RHP, and an AWS PoC in ap-south-1.
