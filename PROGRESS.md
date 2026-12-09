# Progress

| Phase | Item | Status | Evidence |
|---|---|---|---|
| 0 | Repo, gitignore, env example, Makefile | done | this commit |
| 0 | Inputs: Gmail search + public snapshots + manifest | done | INPUTS_STATUS.md, inputs/public/manifest.json |
| 1 | Number/scale normaliser (Indian grouping, parentheses, dashes) | done | tests/test_numbers_calc.py |
| 1 | Deterministic calc primitives (Decimal, lineage, flags) | done | tests/test_numbers_calc.py (incl. Hypothesis) |
| 1 | Policy engine + placeholder policy (7 checks + 3 limits, BLOCKED) | done | tests/test_policy_audit.py |
| 1 | Audit hash chain | done | tests/test_policy_audit.py |
| 1 | Cited deterministic extraction, verbatim verifier, cross-source reconcile, exceptions | done | eval/report.md (128/129 fields, 124/124 citations) |
| 2 | Outputs: IPO Working (live formulas), IC Note docx/pdf, exception report, audit trail | done | eval/report.md (Excel formulas = engine; 9/9 sections) |
| 2 | Gemini second-read extractor, public-only egress | done | tests/test_llm_gateway.py |
| 3 | Reviewer API (JWT roles, maker-checker, WORM, regenerate, audit verify/export) | done | tests/test_api.py |
| 3 | Next.js reviewer app, 10 screens, Playwright journey | done | docs/screenshots/, journey_result.txt |
| 4 | Prompt-injection red team: dev + held-out sets, real-filing FP scan, obedient-model containment | done | eval/redteam/, tests/test_redteam.py; 0/120 landed, tripwire 4/15 held-out |
| 4 | Generalisation on a second public RHP / SME RHP | todo | |
| 4 | Confidence calibration (reliability, Brier) | todo | |
| 4 | Synthetic edge-case set (scale swaps, split tables, stale snapshots) | todo | |
| 4 | Security scans in CI (pip-audit, npm audit, Semgrep, gitleaks) | todo | |
| 5 | Deploy (Vercel + Render; AWS CDK as target) | blocked | needs your sign-in (MORNING_TODO #6) |
