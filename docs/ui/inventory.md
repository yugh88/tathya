# Reviewer app: screen inventory before the rebuild

Audited 2026-12-13 on run RUN-20261212T190713Z (Tonbo, 207 fields, 94 calculations, 10 policy tests, 9 exceptions), as the
analyst. Screenshots: `docs/ui/prompt2_before/`. The app had 11 screens under a 5-stage top switcher, plus sub-tabs.

## On every screen (the shell)

The shell repeated three bands on every screen: a header (stage switcher, sub-tabs with counts, avatar), a deal strip
(issuer, board, as-of, run ID, SYNTHETIC LIMITS, policy chip, ₹ crore/million toggle) and a red "Conclusion blocked" banner.
That put about 230 px of chrome above every page. The blocked state was shown three times on each screen: the chip, the
banner and the banner's link. The run ID was shown, but no version.

## Screen by screen

| # | Screen | What it shows | Duplicated elsewhere | Not needed by a judge on the main surface |
|---|---|---|---|---|
| 1 | Login | user picker, password | | |
| 2 | Deal inbox | one-row table (status, policy, facts, open exceptions, confidence ring, "SLA since run"); 4 evaluation tiles | the deal strip directly above shows the same deal; "Blocked" appears in two columns | confidence ring (an average of uncalibrated scores); "SLA since run" (wall clock since the run, not a measure) |
| 3 | Ingestion | upload form (PDF/XLSX/DOCX, owner, confidentiality, date); re-run; rejected files; hierarchy text; 10-column document table | document confidentiality is repeated in the audit log | SHA-256 and retrieval time columns, the hierarchy paragraph (audit detail); upload only drops a file into `inputs/`, so it is not a "new RHP" flow |
| 4 | Evidence · Fields | all 207 fields, open, in one scroll, grouped by internal group key; split view with value, source, quote and highlighted page; accept / correct / N.A. | free-text values are printed twice (value and quote); exception chips repeat the Exceptions tab | confidence · extractor · agreement line; keyboard hint line |
| 5 | Evidence · Conflicts | 6 conflict cards with candidates and rationale; cross-checks against printed figures | all 6 conflicts also appear in Exceptions; the cross-checks are calculation evidence | |
| 6 | Evidence · Exceptions | table of all 9 exceptions, filters, a comment box on every row | 6 of 9 rows repeat Conflicts; the policy row repeats the banner | a comment box on every row |
| 7 | Calculations | 5 tables (94 metrics), expandable formula and inputs | | |
| 8 | Policy compliance | 10 cards: threshold, actual, utilisation, reason, clause, input links | the conclusion repeats the strip and the banner | the clause and headroom on the card face (detail) |
| 9 | IC note builder | 4 tiles, section table, section rail, 6 generated files, a "how to read" legend; Regenerate and Approve | the section table repeats the rail; the legend is a fourth status vocabulary | |
| 10 | Versions & audit | hash-chain check, filter, event timeline, CSV export | | raw event hashes on the main surface |
| 11 | Productivity | 3 tiles, manual vs TATHYA table, three stopwatch time-study tools | the machine-time tile repeats the inbox tile | the stopwatch tools (team instruments, not results) |

## Cross-cutting problems found

1. **No single run state.** Screens fetched separately (`/api/run`, `/api/note`, `/api/outputs`, `/api/audit`). Nothing showed
   which version a screen was showing.
2. **Corrections never reached the engine.** Calculations and policy are computed once, at pipeline time. A reviewer
   correction changed the cited value in the IPO Working, but every metric and policy test stayed on the original value,
   and no screen said so. Outputs carried no run or version stamp.
3. **Four status vocabularies.** Field statuses (`verified`, `needs_review`, `not_found`), policy statuses (`Pass`,
   `Manual review`), calculation statuses (`Pass`, `non comparable period`) and note labels (`Draft`, `Human only`) were
   all separate, and none had a legend outside the note.
4. **Exceptions in three places** (Fields chips, Conflicts, Exceptions), each with its own actions.
5. **Enforcement.** Roles were enforced in the API (`ReviewStore.CAN`, maker ≠ checker). The gaps were:
   - no rate limiting on sign-in or upload;
   - upload accepted XLSX and DOCX;
   - validation errors echoed the input;
   - the JWT secret fell back to a predictable `dev-only-<repo path>` value when unset.

## What the rebuild keeps and moves

| Kept | Moved |
|---|---|
| Frosted Ledger styling; the split view (the signature screen); calculations' formula and inputs; the IC note section viewer | Exceptions into the field, calculation or policy item they belong to, with the full list under Audit › Details |
| | Conflicts into the field's details |
| | Ingestion into "Analyse a new RHP" (upload) and Audit › Details (document register) |
| | Productivity results to the Overview scorecard, and the stopwatch tools to Audit › Details |
