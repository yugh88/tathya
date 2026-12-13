# UI: the rebuild on the approved mocks (13 Dec)

- `mocks/`: the approved mocks (`html/`, `png/01_overview` … `09_new_appraisal`, `base.css`).
- `compare/`: the app at 1440 wide, taken by the end-to-end tests: `A_*` (shell), `B_*` (screens 01–05 and the STALE flow), `C_*` (screens 06–09 and the full journey), with each test's result file.
- `lighthouse/`: Lighthouse reports for Overview and Evidence, from a production build (`scores.json` has the scores).
- `differences.md`: where the app departs from the mocks, and why.
- `inventory.md`, `before/`, `after/`, `prompt2_before/`, `prompt2_after/`: earlier rounds, kept for the record.

## Screens

The shell is a 48 px top bar (deal switcher, run, version and data-as-of, environment, New appraisal, user and role) and a 220 px rail. The rail lists Overview and the seven stages of the open deal, each with that deal's own count and a done tick, then the deals list (In review, Approved, Extracting).

| # | Screen | What it holds |
|---|---|---|
| 01 | Overview | progress through the seven stages with owner; open items by severity; issue at a glance (cited); evaluation readiness; CONCLUSION BLOCKED only when policy blocks; one primary action per role |
| 02 | Documents | register with rank, type, version, confidentiality, parse result (text, OCR, empty pages), checksum; templates; source hierarchy; market snapshots with age, STALE after 24 h and maker-checker approval |
| 03 | Evidence | virtualised field list grouped by section; page image zoomed to the quoted region; Confirm, Correct, Comment, N.A., Search with model; used-by; J/K/Enter/C/E |
| 04 | Exceptions | six types with what each blocks; resolve with sources by hierarchy rank, another value, a rationale and a preview of what re-runs |
| 05 | Analysis | metric groups; lineage (inputs with pages, unit, period, rounding for display only, guards); STALE and open-exception banners |
| 06 | Policy | the seven mandatory checks (rule, clause, threshold, actual, status, reviewer note); limits with used/limit, utilisation bar and headroom; `POLICY v0-PLACEHOLDER · SYNTHETIC LIMITS`; NO AUTOMATED CONCLUSION while anything is uncertain |
| 07 | Outputs | IC note (Word/PDF), IPO Working (Excel), exception report (PDF/CSV/Excel), audit trail (CSV/Excel); sections with status; facts underlined blue with their page, calculations green, narrative in a labelled block; Regenerate section / stale sections, Comment, Edit narrative (audited), Mark reviewed, Return, Send for approval |
| 08 | Review & audit | maker / checker / approver with the server rule; versions with Compare vN → vM; audit log (time, actor, action, field, source page, before, after, rationale, version) with filters, search, CSV export and the hash-chain state |
| 09 | New appraisal | upload; eight stages with measured times; verified / needs review / not found / remaining; values listed as they are verified; Search with model on NOT FOUND fields; Cancel; the new deal opens with its own counts |

Every status is one of twelve: PASS, FAIL, CONDITIONAL, MANUAL REVIEW, BLOCKED, NOT FOUND, VERIFIED, CORRECTED, LOW CONFIDENCE, CONFLICT, STALE, CALCULATED. The `?` dialog lists them with their meaning, next to the keyboard shortcuts.

## Checks (13 Dec, local)

| Check | Result | Source |
|---|---|---|
| Correct a low-confidence field; dependents STALE; resolve; counts update without a reload | 3/3 | `compare/B_result.json` |
| Full journey: analyst corrects (v2), reviewer resolves (v3), regenerates and reviews a section, approver approves v3; the approver then resolves an exception herself (v4) and her approval is refused on screen and by the API (403 maker-checker); the analyst's is refused (403) | 6/6 | `compare/C_result.json` |
| New appraisal of `swara` (580 pages, cold parse) through the UI | 15.1 s in total; parse 10.9 s, extract 1.2 s, verify 2.2 s, draft outputs 0.6 s; 124 fields: 102 verified, 2 to review, 20 NOT FOUND | `compare/C_09_result.json` |
| Every screen × analyst and approver × 1280 and 1440 wide, no horizontal page scroll | 44/44 | `frontend/e2e/width.py` |
| Lighthouse 12.8.2, desktop preset, production build: Overview | accessibility 100, performance 99 | `lighthouse/scores.json` |
| Lighthouse, Evidence | accessibility 100, performance 96 (98 on the run before) | `lighthouse/scores.json` |

The appraisal uses `swara`, a held-out v1 RHP that was scored once on 12 Dec and is now dev. Held-out v2 RHPs are locked and were not used. The times are measured by the API from the job record. They are from one laptop run, with the API and the app on the same machine.

The model was off for these runs, so no call was made to an external model. "Search with model" is covered by an API test with a fake gateway: it sends Public pages only, and its answer is queued for review, never applied.

## Reproduce

The tests change review state, so run them against a scratch copy of `var/`, never the real one:

```sh
V=$(mktemp -d)/var; mkdir -p $V/runs $V/store/originals $V/cache $V/audit $V/review
RID=$(python -c "import json;print(json.load(open('var/runs/latest.json'))['run_id'])")
cp var/runs/latest.json var/runs/$RID.json $V/runs/; cp var/audit/audit.jsonl $V/audit/
for f in var/store/originals/* var/cache/*; do ln -s "$PWD/$f" $V/${f#var/}; done
(cd backend && TATHYA_VAR=$V TATHYA_CORS=http://localhost:3000,http://localhost:3001 .venv/bin/uvicorn tathya.api.app:app --port 8000) &
(cd frontend && npm run dev) &
backend/.venv/bin/python frontend/e2e/stale_flow.py http://localhost:3000 docs/ui/compare
backend/.venv/bin/python frontend/e2e/journey.py http://localhost:3000 http://localhost:8000 docs/ui/compare   # on a fresh scratch var
backend/.venv/bin/python frontend/e2e/appraise.py http://localhost:3000 $V deals/swara/inputs/public/swara_RHP.pdf 2026-12-01 docs/ui/compare
backend/.venv/bin/python frontend/e2e/width.py http://localhost:3000
```

For a cold parse, remove swara's entry from the scratch `$V/cache` first (it is a symlink to the real cache). Otherwise the page reports that the pages were parsed before.

Lighthouse uses a production build (`npm run build && npx next start -p 3001`). `lighthouse` and `puppeteer-core` are not app dependencies, so install them in a scratch folder and run `frontend/e2e/lighthouse.mjs` from there (usage is at the top of the file).
