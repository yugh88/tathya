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
| 2 | Gemini second-read extractor, public-only egress (removed 17 Dec: replaced by the local model, DECISIONS 46) | done | tests/test_llm_gateway.py |
| 3 | Reviewer API (JWT roles, maker-checker, WORM, regenerate, audit verify/export) | done | tests/test_api.py |
| 3 | Next.js reviewer app, 10 screens, Playwright journey | done | docs/screenshots/, journey_result.txt |
| 4 | Prompt-injection red team: dev + held-out sets, real-filing FP scan, obedient-model containment | done | eval/redteam/, tests/test_redteam.py; 0/120 landed, tripwire 4/15 held-out |
| 4 | Generalisation: 3 further mainboard RHPs (Crystal, Encube, TMC), gold labelled before first run | done | deals/, eval/generalisation/first_runs.json; first runs 44/105, 33/122, 19/105; 2 wrong in 332 |
| 4 | Model gap fill on held-out TMC | done (partial) | 19 → 32/105, 0 wrong verified, 13 model-only values all correct and queued for review; stopped by the free-tier cap of 20 requests/day after 2 gap-fill calls |
| 4 | SME RHP (IC Electricals, NSE Emerge), gold labelled before run | done | first run crashed (stray folio → negative pages); generic crash fix → 6/88, 3 wrong risk factors; held-out, no rule tuned |
| 4 | Confidence calibration (reliability, Brier) | done | eval/report.md; too few wrong values to fit a calibrator, reported as-is |
| 4 | Synthetic edge-case set | done | tathya/eval/synthetic.py, 16/16 |
| 4 | Security scans (pip-audit, npm audit, Semgrep, gitleaks, SBOM) + CI workflow | done locally | docs/security/scans.md; CI runs once a GitHub remote exists |
| 6 | README, threat model, cost plan, compliance matrix, model card, demo script | done | README.md, docs/ |
| 5 | Deploy (Vercel + Render; AWS CDK as target) | blocked | needs your sign-in (MORNING_TODO #6) |
