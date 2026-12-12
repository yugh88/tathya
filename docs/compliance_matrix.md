# Compliance matrix: UC2 problem statement → implementation → evidence

Status: ✅ built and tested · 🟡 partly built (gap stated) · ⏳ waiting on organiser data · 🗺 design only (AWS PoC). Evidence names point to `backend/tests/` and `docs/screenshots/`; the measured numbers are in `eval/report.md`.

## Task 1: Document ingestion and parsing

| PS requirement | Where | Evidence | Status |
|---|---|---|---|
| Upload RHP, anchor file, policy extract, snapshots, templates | `ingest/registry.py`, `POST /api/ingest`, app *Ingestion* screen | `test_upload_quarantine`, `10_ingestion.png` | ✅ |
| Record doc ID, file name, type, version/date, owner, confidentiality, checksum, ingestion time | `models.DocumentRecord`, `inputs/*/manifest.json` | `10_ingestion.png`, source register sheet in the IPO Working | ✅ |
| Parse text, tables, financial statements | `ingest/parse.py`, `extract/common.py` (`table_row`, `statement_periods`) | `test_golden_tonbo`, synthetic edge cases | ✅ |
| OCR for scanned pages (policy extract, price-band ads) | per-page router, Tesseract eng(+hin) | route recorded per page; OCR confidence lowers fact confidence | 🟡 router and OCR built; the organiser's scanned files are not released yet |
| Time-stamped NSE/BSE snapshots; retrieval time shown for changeable market data | `scripts/snapshot.py`, `retrieved_at` in the source register, stale-data rule | `test_as_of_guard_and_no_fabrication` | ✅ |

## Task 2: Field extraction with citations

| PS requirement | Where | Evidence | Status |
|---|---|---|---|
| Issuer, issue, financial, valuation, market, risk, objects, anchor fields | `extract/deterministic.py`; optional model gap fill `extract/llm.py` | Tonbo 128/129; three other RHPs in the generalisation section | ✅ Tonbo · 🟡 other RHPs need the model gap fill + review |
| Unit, period, source file, page/section, confidence, validation status per value | `models.ExtractedFieldRecord` | `02_evidence.png` | ✅ |
| Missing mandatory fields flagged critical / non-critical, never fabricated | missing-field exceptions; NOT FOUND | `test_as_of_guard_and_no_fabrication`, synthetic "missing row" | ✅ |
| Page image or excerpt when extraction is uncertain | `GET /api/docs/{id}/pages/{n}.png` with bbox highlight | `02_evidence.png`, `test_page_image_and_traversal` | ✅ |

## Task 3: Source validation and exceptions

| PS requirement | Where | Evidence | Status |
|---|---|---|---|
| Source hierarchy RHP → exchange/issuer/BRLM → anchor → policy → snapshots → previous notes | `validate/verify.reconcile` (rank from manifest) | synthetic "source conflict" | ✅ |
| Never silently pick when sources disagree | conflict → value withheld, exception raised | `test_disagreement_is_flagged_not_resolved`, `04_conflicts.png` | ✅ |
| Reviewer's chosen value, rationale, source, timestamp recorded | `POST /api/exceptions/{id}/resolve` + audit chain | `test_review_flow_with_roles_and_maker_checker` | ✅ |
| Exception report: missing, conflicts, stale, unsupported calcs, low confidence, policy breaches | `outputs/build.py` exception report | `08_exceptions.png` | ✅ |

## Task 4: Calculation and policy engine

| PS requirement | Where | Evidence | Status |
|---|---|---|---|
| Deterministic metrics with formula, inputs, unit, period, lineage; unrounded | `calc/engine.py`, `calc/metrics.py` (`Decimal`) | 47/47 vs independent oracle; 10/10 vs issuer's figures; `05b_calculation_detail.png` | ✅ |
| Flag division by zero, negative denominators, non-comparable periods | `calc/engine.py` | `test_ratio_and_flags`, `test_growth_non_comparable_and_negative_base` | ✅ |
| Configurable rules with clause references; 7 mandatory checks | `policy/engine.py`, `policies/*.yaml` | `test_seven_mandatory_checks_present`, `test_thresholds_and_boundaries` | ✅ engine · ⏳ clause text from the scanned policy extract |
| Issuer, annual, exposure limits with utilisation and headroom | `policy/engine.py` limits | `test_limits_utilisation_headroom` | ✅ engine · ⏳ limits SYNTHETIC until the CME summary arrives |
| Pass / fail / conditional / manual review; block when policy or inputs uncertain | BLOCKED conclusion | `test_placeholder_policy_always_blocks`, `test_uncertain_input_downgrades_pass`, `06_policy.png` | ✅ |

## Task 5: IPO Working and IC Note

| PS requirement | Where | Evidence | Status |
|---|---|---|---|
| IPO Working (Excel) and IC Note (Word/PDF) from configurable templates | `outputs/build.py`, `templates/` | `test_outputs_complete_and_human_only_recommendation`, `07_ic_note.png` | ✅ · ⏳ re-map to AU's sample templates when released |
| Adapts to any Mainboard or SME IPO | deal config `deals/<id>/deal.yaml`; same templates for every deal | three mainboard RHPs and one SME RHP run end to end | 🟡 SME RHP (₹ lakh, Indian GAAP) crashed on first run, 6/88 after a crash fix; SME sections (market maker) not yet in the template |
| Labels: extracted / calculated / AI narrative; source and page per material fact | line labels in the IC note | 124/124 material facts cited | ✅ |
| Unavailable or N/A fields marked without breaking the rest | NOT FOUND / N/A cells | `test_outputs_complete_and_human_only_recommendation` | ✅ |

## Task 6: Reviewer workflow, versioning, audit (good to have)

| PS requirement | Where | Evidence | Status |
|---|---|---|---|
| Comment, correct with reason, approve, regenerate without overwriting the source | `review/`, API, reviewer app | `test_correction_requires_reason_and_numeric_check`, `03_evidence_corrected.png`, `07b_ic_note_regenerated.png` | ✅ |
| Version history and approval status | `/api/facts/{id}/history`, section status, approve | `test_reviewer_journey_all_steps_pass` | ✅ |
| Audit export: file, page, original, revised, reviewer, rationale, time, version | hash-chained `audit/chain.py`, `/api/audit/export.csv` | `test_audit_chain_detects_tampering`, `09_audit.png` | ✅ |
| Access control by confidentiality; mask what the prototype doesn't need | roles; limits masked for analysts when real; only Public documents leave the system | `test_confidential_documents_never_leave`, `test_auth_required_and_bad_password` | ✅ prototype · 🗺 Cognito/MFA in the PoC |

## Non-negotiables

| Rule | Evidence |
|---|---|
| No investment decision by the system | recommendation fields human-only (test above); disclaimer on every output |
| No fabricated values | First runs on 11 unseen RHPs: 174 of 184 committed values right (10 wrong), every one with a verbatim-verified quote; the other gold fields of 713 were left NOT FOUND, not guessed (`eval/report.md`); red team 0/315 |
| No LLM arithmetic | model output is copied text only; all metrics via `Decimal` engine |
| Data stays in India (PoC) | AWS ap-south-1 deployment as Terraform (`infra/`): validated, planned (26 resources), not yet applied 🟡; controls in `docs/security/checklist.md`, cost in `docs/cost_plan.md` (≈ $13.7 a month at list prices, no spend yet) |
