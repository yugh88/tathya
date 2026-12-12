# UI: before and after the information-architecture rebuild

- `inventory.md`: the one-page audit of the old screens (what each showed, what was duplicated, what no judge needed).
- `prompt2_before/`: the old screens, captured before the rebuild.
- `prompt2_after/`: the new workspace, captured by the end-to-end test as it walks the guided path and the "Analyse a new RHP" flow.
- `lighthouse/`: accessibility reports for Overview and Evidence & Extraction.

## The new structure

`/` lists one workspace per IPO run (latest run per deal). A workspace `/run/<run id>` has a fixed left rail:

| Section | What it holds |
|---|---|
| Overview | issuer, run ID and version, coverage ("X of N found · Y to review · Z NOT FOUND"), scorecard tiles (accuracy, citations, policy tests, completeness, time saved), each linking to its evidence, and the one next action for your role |
| Evidence & Extraction | fields grouped by RHP section (collapsed), filter chips All / Needs review / NOT FOUND / Corrected; a field opens the split view: value and actions on the left, source page with the highlighted region on the right |
| Calculations | one card per group, formula / inputs / unrounded result behind each row, checks against printed figures under Details |
| Policy Checks | one row per rule, reason, clause, utilisation and input links behind each row; BLOCKED reasons on top |
| Outputs | approval of the version on screen, generated files stamped with run ID and version, IC note sections |
| Audit & History | versions (view any one), hash chain and CSV export; event log, evaluation, source documents, all exceptions and the time study under Details |

"Start here" walks the six steps: open evidence → correct with reason → approver approves → regenerate IC note → history and audit → download outputs.

One status vocabulary everywhere, with its legend in the rail: PASS, FAIL, CONDITIONAL, MANUAL REVIEW, BLOCKED, NOT FOUND, plus STALE for anything computed from an earlier version.

## Reproduce

The test changes review state (a correction, an approval, an upload), so run it against a scratch copy of `var/`, never the real one:

```sh
V=$(mktemp -d)/var; mkdir -p $V/runs $V/store/originals $V/cache $V/audit
RID=$(python -c "import json;print(json.load(open('var/runs/latest.json'))['run_id'])")
cp var/runs/latest.json var/runs/$RID.json $V/runs/; cp var/audit/audit.jsonl $V/audit/
for f in var/store/originals/* var/cache/*; do ln -s "$PWD/$f" $V/${f#var/}; done
(cd backend && TATHYA_VAR=$V .venv/bin/uvicorn tathya.api.app:app --port 8000) &
(cd frontend && npm run dev) &
backend/.venv/bin/python frontend/e2e/guided.py http://localhost:3000 deals/swara/inputs/public/swara_RHP.pdf docs/ui/prompt2_after
```

The analyse step uses `swara`, a held-out v1 RHP that is now part of dev. Held-out v2 RHPs are locked and the upload refuses them. Without a model key, "Find with the model" returns 503 and the test records that instead of failing.

Accessibility (Lighthouse, desktop, signed in as the analyst): `frontend/e2e/lighthouse.mjs` writes the HTML reports and `scores.json` into `docs/ui/lighthouse/`.
