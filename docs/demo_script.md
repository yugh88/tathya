# Demo video scripts

Setup before recording: run `make ingest && make outputs && make api`, then `cd frontend && npm run dev`. Open http://localhost:3000. Demo users: `asha` (analyst), `ravi` (reviewer), `meera` (approver); the password is in `.env` or is the dev default. Screen sizes: 1440×900, browser zoom 100%.

## 2-minute version

| Time | Screen | Say |
|---|---|---|
| 0:00 | Title card | "Every IPO appraisal at AU is rebuilt by hand from a 500-page prospectus. TATHYA drafts it in minutes, and every number has a page." |
| 0:10 | Inbox, logged in as asha | "Here is Tonbo Imaging, the reference case. The pipeline has read the RHP and the anchor letter: 202 facts, each with a citation." |
| 0:25 | Evidence: press `j` twice | "On the left, the value; on the right, the RHP page with the exact line highlighted. If the quote isn't on the page, the value is rejected, so the model can't invent numbers." |
| 0:45 | Evidence: press `c`, correct a value, type a reason | "If I disagree I correct it, and a reason is mandatory. The original source is never overwritten." |
| 1:00 | Calculations, open a ratio | "Every metric shows its formula, inputs and lineage, computed in exact decimal arithmetic. 47 of 47 match an independent check." |
| 1:15 | Policy | "Seven mandatory policy checks with clause references. The policy file is still a placeholder, so the conclusion is BLOCKED. TATHYA does not guess when it is unsure." |
| 1:30 | IC note, then regenerate | "The IC note labels every line as extracted, calculated or narrative. The recommendation is left for a human." |
| 1:45 | Audit | "Every action is hash-chained, so tampering is detected. TATHYA drafts the note and the decision stays with a human." |

## 5-minute version

1. **Problem (0:00–0:30).** FY26: 366 IPOs. Each one has 500+ pages, multiple sources, and policy checks done by hand.
2. **Ingestion (0:30–1:00).** *Ingestion* screen: the source register shows SHA-256, confidentiality, version date and retrieval time for market snapshots. Mention quarantine: PDFs with JavaScript or embedded files are rejected.
3. **Evidence workspace (1:00–2:00).** Keyboard review: `j`/`k` to move, `a` to accept, `c` to correct, `n` for N/A. Show one low-confidence item and the page highlight. Mention that only Public documents ever reach the external model.
4. **Conflicts and exceptions (2:00–2:40).** Open a conflict: two sources disagree, the value is withheld and the reviewer picks one with a rationale. *Exceptions* screen: missing, stale, low confidence, policy.
5. **Calculations and policy (2:40–3:30).** One metric's lineage; division-by-zero and non-comparable flags; the seven checks; utilisation and headroom against SYNTHETIC limits; BLOCKED and why.
6. **IC note and audit (3:30–4:15).** Regenerate after the correction and show the changed line. *Audit*: hash chain verify, CSV export. Log in as `meera` (approver) to approve; maker ≠ checker means no one who edited or reviewed the run can approve it.
7. **Honesty and next steps (4:15–5:00).** *Productivity* screen and the eval report. On three mainboard IPOs it had never seen, the rules alone read 18–42% of fields on the first run with 2 wrong values in 332; the rest came back as NOT FOUND. The first SME RHP crashed on first contact and scored 6/88 after a crash fix, so SME is our clearest gap. The model gap fill adds recall under review. Next steps: AU's templates and policy, an SME RHP, and an AWS PoC in ap-south-1.
