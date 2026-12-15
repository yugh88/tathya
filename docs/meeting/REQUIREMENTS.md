# Requirements checklist: AU Treasury brief (14 Dec 2026 session)

Live checklist. Each row: requirement → meeting timestamp (from `meeting_notes.md`) or brief item → where it is
implemented → test or evidence → status. Status: ✅ done · 🟡 partial · ⛔ blocked (outside our control) · ⬜ open.
Honest reasons for anything not ✅ are in `docs/STATUS.md`.

## From the meeting (every MUST and PREFERRED in `meeting_notes.md`)

| # | Mark | Requirement | Time | Implemented in | Test / evidence | Status |
|---|---|---|---|---|---|---|
| M1 | MUST | Board-approved investment policy binds every investment; limits cannot be exceeded | 07:36, 07:50 | `policies/*.yaml` (rule engine) + Policy_Limits sheet of the internal data workbook overrides thresholds (`internal/workbook.py`, `policy/engine.py`) | `test_workbook_limits_replace_policy_thresholds_with_their_clause` | ✅ (approved AU policy extract still awaited: placeholder blocks) |
| M2 | MUST | RBI compliance checked as well as the internal policy | 08:13 | `config/rbi_rules_v1.yaml` (cited to the 13-Feb-2026 Concentration Risk Management Amendment Directions and RBI's restatement of BR Act s.19(2)), evaluated in `pipeline.py` next to the board policy | `tests/test_rbi_rules.py` (8 tests incl. Hypothesis: unverified never PASS) | ✅ (2 of 4 SFB rules MANUAL_REVIEW by design: RBI wording discrepancy; see STATUS) |
| M3 | MUST | Accuracy paramount; audited (internal, statutory, RBI); no errors | 10:12, 10:28 | | | ⬜ |
| M4 | MUST | One template that fits any company | 11:12 | config-driven templates per board; Working rows that need a missing input are left out with a NOT FOUND note instead of breaking (fixed for SME deals) | `test_sme_working_builds_without_promoter_holding`, `test_templates_per_board` | ✅ |
| M5 | MUST | Both large (mainboard) and SME issuers | 11:19 | SME clean-up stage (2.1) + board detection (2.2) | dev rules-only 15-Dec: mainboard P 99.7% / R 93.7%; SME P 99.7% / R 81.2%; auto-accepted precision 100% on both | 🟡 unseen score in 2.3 |
| M6 | MUST | Conflicts: SEBI and stock exchanges are the first source | 19:10 | `config/source_hierarchy.yaml`, `validate/hierarchy.py`, `validate/verify.py::reconcile` | `test_hierarchy_tiers_follow_the_meeting`; synthetic cases "hierarchy: …" (19/19) | ✅ |
| M7 | MUST | Aggregator sites conflict; exchange/SEBI data wins | 19:38 | aggregator tier rank 8 (by kind or host); rule-resolved conflicts stay on the exception list | synthetic case "hierarchy: exchange over aggregator" | ✅ |
| M8 | MUST | Evaluate at the upper price band | 20:21 | `calc/metrics.py` (upper band computed and listed first; ids `_high`), policy R2/R5 at the upper band with lower alongside (`lower_band_input`), IC note and Working lead with the upper band | `test_upper_band.py`, `test_thresholds_and_boundaries` (band-sensitive → CONDITIONAL); Tonbo R2 "₹4,009.75 cr @ upper band (₹3,809.26 cr @ lower band)" | ✅ |
| M9 | MUST | Copilot is the only assistant the bank uses; Claude/Gemini-type services not on the bank network | 18:08 | | | ⬜ |
| P1 | PREFERRED | Target time: half an hour or 15–20 minutes | 11:47 | | | ⬜ |
| P2 | PREFERRED | Efficiency, accuracy, traceability | 11:56 | | | ⬜ |
| P3 | PREFERRED | More quality, not more pages | 16:42 | concise IC note (`outputs.ic_note.mode`): key figures per section, all cited facts and formulas in Appendix A, compliance clauses in Appendix B; Tonbo body 6 pages (was 11 pages in all) | `make outputs` prints body/total pages | ✅ |
| P4 | PREFERRED | Add short analytical lines (e.g. anchor quality) | 17:00 | 2–3 cited anchor lines in the IC note (see 5.1) | `test_categories_amcs_allocators_…` | ✅ |
| P5 | PREFERRED | Characterise anchors, don't just list names | 17:07 | category mix incl. pension; top-15 AMC and global-allocator tags per allottee | `test_anchor_quality.py` | ✅ |
| P6 | PREFERRED | Copilot preferred | 18:28, 27:47 | | | ⬜ |
| P7 | PREFERRED | Copilot or an open-source model | 18:35 | | | ⬜ |
| P8 | PREFERRED | Open-source model over the Gemini API | 25:36 | | | ⬜ |
| P9 | PREFERRED | Download exchange documents manually for now | 22:55 | deal-pack import: `ingest/dealpack.py`, `POST /api/dealpacks`, `make import-pack` | `test_pack_*`, `test_dealpack_endpoint_imports_and_lists` | ✅ (UI view in 8.4) |
| P10 | PREFERRED | Manual first; exchange APIs later | 24:49 | `ingest/fetch.py` behind `fetch.exchange_auto` + env, OFF | `test_fetcher_*` | ✅ |

## From the brief (workstreams, in build order 3 → 4 → 6 → 5 → 2 → 1 → 7 → 8 → 9)

| # | Requirement | Time | Implemented in | Test / evidence | Status |
|---|---|---|---|---|---|
| 3.1 | Deal-pack import (folder/zip; auto-classify; checksum, URL, retrieval time) | 22:55, 24:26 | `ingest/dealpack.py` (zip-slip, symlink, ratio, count guards; quarantine per file; internal data refused), `ingest/registry.py::classify` (issue info, bidding centres, security parameters, BoA ad, Reg 30), API + CLI | `test_external_internal.py` (pack tests); all 8 Tonbo filings classify correctly | ✅ (drag-and-drop UI in 8.4) |
| 3.2 | Exchange auto-fetch behind a flag, OFF by default, robots/terms respected | 23:05–23:19 | `ingest/fetch.py`; `config/tathya.yaml fetch.exchange_auto: false`; NSE not in allow_hosts | `test_fetcher_is_off_…`, `test_fetcher_obeys_robots_hosts_and_https` | ✅ (off until AU confirms) |
| 3.3 | Internal data module: policy limits + CME template and validator; versioned, tagged, never to a model, role-gated, zero-code swap | 13:11, 13:50 | `templates/internal_data_template.xlsx`, `internal/workbook.py` (validator), `internal/store.py` (versions), `/api/internal*` (Restricted roles), pipeline audit `internal_data_used`; SYNTHETIC sample `inputs/synthetic/internal_data_SYNTHETIC.xlsx` | `test_validator_…`, `test_store_versions_…`, `test_internal_data_endpoints_are_role_gated_and_audited`; Tonbo policy outcomes unchanged (10/10 same) | 🟡 (egress proof in 8.2; UI in 8.4; AU's real file awaited) |
| 3.4 | Source hierarchy: SEBI/exchange first, RHP authoritative for its content, aggregators last; conflicts logged and shown | 19:10–19:51 | see M6/M7; equal-rank conflicts still withheld | synthetic set 19/19 | ✅ |
| 4.1 | Upper band default for valuation, mcap, sizing, lot value, policy; lower alongside | 20:11–20:45 | mcap, issue size, P/E, P/S, EV/EBITDA, P/B, lot value, bank shares and holding at both bands, upper first; R2 + R5 band-paired | `test_metrics_put_the_upper_band_first_…`, `test_thresholds_and_boundaries` | ✅ (sizing calculator itself in 5.5) |
| 4.2 | Lower → upper band conversion in Decimal with formula and lineage; lot rounding and odd lots tested | 20:27 | `calc/band.py`: fixed-share amounts, multiples, fixed-amount fresh issues (share count and post-issue shares per band), whole-lot applications with unused remainder, odd-lot flag; any fact `<x>@lower_band` gets an `<x>@upper_band` twin | `test_upper_band.py` (Hypothesis: 4 properties × 200–300 cases; Tonbo golden lots 13,605 @ ₹700 / 14,321 @ ₹665) | ✅ |
| 6.1 | Board-policy rule engine kept (clause-referenced, versioned YAML) | 07:36 | `policy/engine.py`, `policies/ipo_equity_v0_placeholder.yaml`; thresholds overridable from the internal workbook | `test_policy_audit.py` | ✅ |
| 6.2 | RBI rule set, each rule cited to the RBI direction/paragraph/date; unverified → MANUAL_REVIEW | 08:13 | 4 SFB rules + 2 commercial-bank rules + s.19(2); each with reference no., paragraph, date, URL, verbatim quote and `verification`; effective-date gate; `rbi.bank_category` switch | `test_every_rbi_rule_is_cited_…`, `test_a_rule_whose_text_is_not_verified_never_passes`, `test_rule_not_yet_in_force_…` | ✅ |
| 6.3 | Single compliance table (policy + RBI); BLOCKED if anything uncertain | 08:27 | one `policy.tests` list with `regime`; Working Limits_Policy sheet (regime, rule, clause + URL, threshold, actual, headroom, status, verification) and IC note table; any RBI MANUAL_REVIEW/CONDITIONAL adds a block reason; RBI checks masked for roles without Restricted access | `test_pipeline_puts_both_regimes_in_one_table`, `test_missing_bank_capital_is_manual_review_and_blocks` | ✅ |
| 5.1 | Anchor quality analytics, reference lists, 2–3 cited lines, lock-in expiry dates | 15:33, 17:07 | `analysis/anchors.py`; reference lists `config/reference/amc_aaum_2026q3.yaml` (AMFI, Jul–Sep 2026) and `global_allocators_2025.yaml` (Thinking Ahead Institute; Global SWF); lock-in % and days from the RHP (Tonbo p.126), allotment date actual or RHP-indicative (p.478); IC note Anchor section, Working Anchor sheet, `GET /api/anchor-quality` | `test_anchor_quality.py` (6 tests incl. Tonbo golden: 10 top-15 AMCs, 53.41% of the anchor book; release 20-Nov-2026 / 19-Jan-2027) | ✅ (release dates indicative until the Basis of Allotment ad is imported) |
| 5.2 | Business analysis from the RHP, cited | 06:15–07:25 | `extract/deterministic.py::business_kpis` (customer concentration, export share, order book; period order read from the RHP's own sentence, never guessed); order book / revenue; IC note Company section lines | `test_tonbo_business_and_cash_flow_golden`, `test_stated_period_order` | ✅ (KPI set is what RHPs commonly print; issuer-specific KPIs stay with the reviewer) |
| 5.3 | Financial analysis and capital allocation | 06:15–07:25 | summary cash-flow statement extracted (CFO/CFI/CFF, PPE and intangible capex); metrics capex, FCF, cash conversion, capex/revenue, 3-year cumulative CFO/FCF/PAT; capital-allocation line (OFS vs fresh-issue objects) | `test_tonbo_business_and_cash_flow_golden` (RHP p.95 figures) | ✅ |
| 5.4 | Relative valuation at the upper band; indicator with thresholds, never a recommendation | 07:00 | `analysis/valuation.py` + `config/valuation_indicator.yaml` (bands ±15% vs peer median, ASSUMPTION for DCM to set); peer median/rank, lower band shown, context caveats; IC note, Working (MEDIAN formula), `GET /api/valuation-indicator` | `test_valuation_indicator_bands_and_never_recommends`, Hypothesis band test, Tonbo golden (−6.07% vs median 83.92x: In line) | ✅ |
| 5.5 | Sizing calculator at the upper band; human enters the final size | 08:27–09:08 | `analysis/sizing.py`: headroom under every internal, board and RBI limit in whole lots at the upper band, binding limit, position for a typed amount; `GET /api/sizing` (Restricted, audited); `POST /api/sizing/final` (reviewer/approver, refused on a breach, audited); IC note Recommendation shows the person-entered size | `test_sizing_*` (Tonbo: ceiling 14,965 lots, binding industry limit; ₹20 cr → 13,605 lots), API role/audit test | ✅ (limits SYNTHETIC until AU's file) |
| 5.6 | Concise IC note; page count vs the reference case | 16:42 | concise mode + page count in the output manifest (`ic_note_pages_body`, `_total`, budget 6) | Tonbo: body 6 / total 13 pages (full layout: 11 pages, all inline) | 🟡 the organisers' sample IC note was not received, so the comparison is against a 6-page budget (ASSUMPTION) |
| 2.1 | SME clean-up stage (lakh, Indian GAAP, periods, risk factors, folios, split tables) | 11:19 | `config/gaap_map.yaml` (Schedule III labels, tried after Ind AS); unlabelled Shareholders' funds subtotal read only when it equals Share capital + Reserves; Unicode hyphens normalised; wrapped statement headings; 'Page N of M' folios; dd/mm/yyyy periods; SME cover forms; issuer CIN must be a public company's (PLC/GOI/SGC); lakh amounts stored in ₹, shown in ₹ crore | `test_any_company.py` (8 tests); dev SME recall 59.9% → 81.2% (icel 54→78, aj 43→80, shyamdhani 79→88, shreyas 70→78), precision unchanged | ✅ (scanned PDFs still weak: SME scan R 7.2%, mainboard scan R 20.4%) |
| 2.2 | Template auto-selects mainboard or SME | 11:12 | `pipeline._board_check`: board read from the RHP cover; unset/auto → detected; configured ≠ detected → kept + CONFLICT exception; `templates.ic_note.{mainboard,sme}`; SME title and line (platform, market maker reservation, minimum application) | `test_board_detection_auto_and_mismatch`; AJ Packaging run: SME template, market maker 1,50,400 | ✅ |
| 2.3 | Honest score on held-out SME/TMC and 2 more unseen RHPs (≥1 SME), gold labelled first | 21:27 | | | ⬜ |
| 1.1 | Open-source 7–8B self-hosted engine behind the gateway (gap fill, second opinion, assistant only) | 25:43, 25:55 | | | ⬜ |
| 1.2 | **Fine-tuning mandatory** (user update, 15-Dec): one multi-task LoRA/QLoRA adapter on an Apache-2.0 7–8B model, MLX on this Mac | 25:55 | | | ⬜ |
| 1.2a | Base model permissively licensed; licence in the model card | | | | ⬜ |
| 1.2b | Tasks: field extraction JSON / NOT_FOUND; page section+table classification; anchor classification; grounded Ask-TATHYA answers with refusal | | | | ⬜ |
| 1.2c | Data: gold + silver (30+ public RHPs, verbatim-verified, 10% hand-checked) + labelled synthetic + hard negatives; hold out TMC, ICEL + 2 new unseen (≥1 SME), by document; datasheet | | | | ⬜ |
| 1.2d | Training sweep (rank, LR, epochs), early stop on dev, logs; AWS spot GPU only as fallback, with $50 budget alert (needs credentials) | | | | ⬜ |
| 1.2e | Held-out eval: rules / base / fine-tuned × coverage, wrong, precision, citation rate, NOT_FOUND, anchor accuracy, refusal, injection, latency, RAM | | | | ⬜ |
| 1.2f | Deliverables: merged MLX + GGUF, adapter, `make finetune`, `make eval-model`, model card, deployment note; weights not in git | | | | ⬜ |
| 1.2g | Deck slide "Fine-tuned for AU" with honest before/after | | | | ⬜ |
| 1.3a | Ask TATHYA assistant drawer (records only, cited, role-gated, audited, red-teamed) | 18:08, 27:59 | | | ⬜ |
| 1.3b | Microsoft 365 Copilot integration package (declarative agent, API plugin, OpenAPI, schema-validated) | 18:28, 27:47 | | | ⬜ |
| 1.4 | Hosted demo kept; `make serve-local` with the live local model | 21:56 | | | ⬜ |
| G1 | No Gemini/Claude/OpenAI calls anywhere in the product | 25:36, 27:47 | | | ⬜ |
| 7.1 | Time-to-IC-ready timer per deal, every stage instrumented | 01:35, 11:47 | | | ⬜ |
| 7.2 | Deal pipeline view, batch processing, per-deal status | 10:44 | | | ⬜ |
| 7.3 | Timed end-to-end trial on 3 deals | 11:47 | | | ⬜ |
| 8.1 | Tests: unit, property, golden, E2E all roles + assistant, 20-reviewer load, red team | 10:12 | | | ⬜ |
| 8.2 | Security: egress test, CSP, rate limits, scans clean | 10:12 | | | ⬜ |
| 8.3 | Docs: README, OpenAPI, model card, DPIA note, runbook, M365 guide | | | | ⬜ |
| 8.4 | UI: Frosted Ledger; Ask TATHYA, Deal pipeline, Internal data, Anchor quality views | | | | ⬜ |
| 9.1 | Outputs regenerated for Tonbo + an unseen mainboard + an SME deal | | | | ⬜ |
| 9.2 | Deck updated (13 slides), every number from `eval/metrics.json` | | | | ⬜ |
| 9.3 | `docs/meeting/video_changes.md` | | | | ⬜ |
