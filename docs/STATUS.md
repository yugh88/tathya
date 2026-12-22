# TATHYA build status

<!-- TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya -->

This file is updated after each workstream. Row-level evidence for every item is in
`docs/meeting/REQUIREMENTS.md`; the reasons for each choice are in `docs/DECISIONS.md`.

Every figure below comes from a run, from `eval/metrics.json` or from an eval file named next to it.

- ✅ **done**: works on its own, tested and committed.
- 🟡 **partial**: works, but something is missing, unverified or waiting for an input.
- ⛔ **blocked**: needs something only someone else can supply.

Last updated: 2026-12-19.

## Summary

| Workstream | State | Commit(s) | Gate evidence |
|---|---|---|---|
| 3: External and internal data | ✅ with 1 partial item (3.3) | `b3c2380` | `test_external_internal.py`; all 8 Tonbo filings classify correctly; source-hierarchy synthetic set 19/19 |
| 4: Upper band everywhere | ✅ | `4e58007` | `test_upper_band.py` (Hypothesis properties: conversion, lots, odd lots); `test_metrics_put_the_upper_band_first_…` |
| 6: Board policy and RBI rules | ✅ (rules not yet verified stay MANUAL_REVIEW by design) | `52e0215` | `test_rbi_rules.py` (8 tests); Tonbo harness policy 14/14 |
| 5: Investment case | ✅ with 1 partial item (5.6) | `7b8c861`, `939c042` | `test_anchor_quality.py`, `test_investment_case.py`; Tonbo IC note: 9/9 sections, 121/121 items, 76 Excel checks |
| 2: Any company | 🟡 | `af793fa`, `94fc1e8`, `84d6992`, `fb86627`, `0ffefd8` | see below |
| 1: Model stack and fine-tuning | ✅ trained, evaluated, exported; v4 scored once | `187994f`, `9a4daa2`, `c8c9eda`, `c6534ec` | `eval/model_eval.json`, `eval/heldout_v4_log.json`, `finetune/export_parity.json`, model card |
| 7: Timer, pipeline view, timed trial | ✅ (human review time not measured) | `8c6a1d4`, `0ada8cd` | `test_clock.py` (4), `test_api.py` clock / pipeline / batch queue; `eval/timed_trial.json` |
| 8: Tests, security, docs, UI | ✅ with accepted residual risks (CSP `unsafe-inline`, demo IaC findings) | `47aa20f`, `ff1e6f5`, `62c275e`, `2b6a3cd`, `9a492b9` | 224 backend tests; E2E 21/21 + 6/6; load 20 users; `docs/security/scans.md` (2026-12-19) |
| 9: Outputs, deck, video notes | ✅ | `bbc7a30`, `0ada8cd`, `9eb4b9a` | `deck/TATHYA_UC2_Deck.pdf`; outputs for Tonbo, TMC, ICEL (`eval/timed_trial.json`); `docs/meeting/video_changes.md` |

Tonbo harness at the last commit (`make eval`):
- extraction 128/129;
- numeric 47/47, certified 10/10;
- citations 155/155;
- policy 14/14;
- prompt injections that landed: 0/315.

## Workstream 3: external and internal data

| Item | State | Evidence |
|---|---|---|
| 3.1 Deal-pack import (folder or zip, auto-classify, checksum, URL, retrieval time) | ✅ | `ingest/dealpack.py`: zip-slip, symlink, ratio and count guards; per-file quarantine. Tests in `test_external_internal.py` |
| 3.2 Exchange auto-fetch behind a flag, off by default | ✅ | `fetch.exchange_auto: false`. Tests: `test_fetcher_is_off_…`, `test_fetcher_obeys_robots_hosts_and_https` |
| 3.3 Internal data module (template, validator, versions, role-gated) | 🟡 | Template, validator, store and `/api/internal*` all work on the SYNTHETIC sample |
| 3.4 Source hierarchy and logged conflicts | ✅ | Synthetic set 19/19 |

**Partial in 3.3:**
- The egress proof (8.2) and the upload UI (8.4) come later in workstream 8.
- AU's real internal-data file has not been received; every limit in use is SYNTHETIC.

**Off by choice:**
- Exchange auto-fetch stays off until AU confirms the exchanges' terms (3.2).

## Workstream 4: upper band everywhere

| Item | State | Evidence |
|---|---|---|
| 4.1 Upper band default for valuation, market cap, sizing, lot value and policy; lower band shown alongside | ✅ | `test_metrics_put_the_upper_band_first_…`, `test_thresholds_and_boundaries` |
| 4.2 Lower→upper conversion in Decimal, with lineage, lot rounding and odd lots | ✅ | `calc/band.py`; `test_upper_band.py` |

Nothing partial.

## Workstream 6: board policy and RBI rules

| Item | State | Evidence |
|---|---|---|
| 6.1 Board-policy engine (clause-referenced, versioned YAML) | ✅ | `test_policy_audit.py` |
| 6.2 RBI rule set, each rule cited; unverified → MANUAL_REVIEW | ✅ | `config/rbi_rules_v1.yaml`. Tests: `test_every_rbi_rule_is_cited_…`, `test_a_rule_whose_text_is_not_verified_never_passes` |
| 6.3 One compliance table; BLOCKED if anything is uncertain | ✅ | `test_pipeline_puts_both_regimes_…`; the Working Limits_Policy sheet; the IC note table |

**Open by design, not missing:**
- 3 RBI rules carry `verification: discrepancy`, so they can never PASS until a person confirms the text:
  - RBI_SFB_CME_DIRECT: the amendment says "eligible capital base", the consolidated Master Direction says "Tier I".
  - RBI_CB_CME_AGG and RBI_CB_CME_DIRECT: effective date.
- BR Act s.19(2) is evaluated, but is MANUAL_REVIEW on Tonbo because the bank's paid-up capital and reserves are SYNTHETIC.

## Workstream 5: investment case

| Item | State | Evidence |
|---|---|---|
| 5.1 Anchor quality, reference lists, lock-in expiry | ✅ | `test_anchor_quality.py`. Tonbo: 10 top-15 AMCs hold 53.41% of the anchor book; MF share 57.72% matches the allotment letter |
| 5.2 Business analysis from the RHP, cited | ✅ | `test_tonbo_business_and_cash_flow_golden`, `test_stated_period_order` |
| 5.3 Financial analysis and capital allocation | ✅ | `test_tonbo_business_and_cash_flow_golden` (RHP p.95 figures) |
| 5.4 Relative-valuation indicator (never a recommendation) | ✅ | `test_valuation_indicator_bands_and_never_recommends`. Tonbo: "In line with peers", −6.07% vs peer median 83.92x |
| 5.5 Sizing at the upper band; a person enters the final size | ✅ | `test_investment_case.py`. Tonbo: binding limit R6, 14,965 lots |
| 5.6 Concise IC note and page count | 🟡 | 5-page decision brief (budget 5, enforced by the build); Tonbo 5 pages; organisers' sample note not received |

**Partial and assumptions in workstream 5:**
- **5.6:** the organisers' sample IC note was not received, so the 6-page budget is an ASSUMPTION.
- **5.1:** anchor lock-in release dates are indicative until the Basis of Allotment advertisement is imported.
- **5.4:** the ±15% indicator bands are an ASSUMPTION for DCM to set.
- **5.5:** the sizing limits are SYNTHETIC until AU's internal data file arrives.

## Workstream 2: any company (current state)

| Item | State | Evidence |
|---|---|---|
| 2.1 SME clean-up stage | ✅ | `test_any_company.py` (16 tests) |
| 2.2 Mainboard/SME template auto-selected | ✅ | `test_board_detection_auto_and_mismatch` |
| 2.3 Honest unseen score | 🟡 | `eval/heldout_v3_log.json`, unseen and recorded unchanged (rules only): mainboard P 98.8% / R 85.9%; **SME P 76.9% / R 30.3%**. After the 20-Dec SME fixes, unseen v5 (`eval/heldout_v5_log.json`, 2 SME RHPs): P 97.9% / R 69.0%, 0 wrong values auto-accepted (was 3) |

**After the fixes** (v3 is now dev; `eval/run_eval_dev.json`):

| Board | Precision | Recall | Auto-accepted precision |
|---|---|---|---|
| Mainboard | 99.7% | 93.5% | 100% |
| SME | 99.7% | 82.0% | 100% |

**Held-out v4** (built 2026-12-16/17, commits `62bd071`, `db80801`):
- 7 mainboard RHPs and 1 SME RHP;
- selection recorded and the set locked before any PDF was opened;
- 906 gold fields, labelled from the pages and frozen by hash before any run;
- scored once on 19 Dec (rules: mainboard P 98.4% / R 84.3%, SME P 72.6% / R 54.6%) and once with the fine-tuned model; now seen.

**Held-out v5** (2026-12-20, DECISIONS 56): 2 fresh SME RHPs (Mother Agri Food, Vishwas Refoils), locked by sha256 before opening, gold labelled after the SME code freeze (8177e1f). Scored once with the pre-fix extraction code and once with the fixes: P 97.9% / R 69.0% both; wrong values auto-accepted 3 → 0; no wrong financial figure. A later generic label fix ("allotment/ allocation") gives P 100% / R 70.5% on v5 (seen).

**Scanned PDFs: OCR improvement pass** (step 3, 2026-12-17; DECISIONS 45; `eval/ocr_compare.json`; rerun: `python eval/ocr_eval.py`).

Measured on the **dev SYNTHETIC scans only** (travelstack_scan, mainboard; icel_scan, SME). No locked set was read.

| Page measure (22 gold pages) | v1 | v2 |
|---|---|---|
| Figures found (vs the digital twin) | 98.9% | 99.1% |
| Gold figure on the same line as its row label | 53.5% | 77.8% |
| Figures found, pages SYNTHETICALLY rotated 1.5° + 2% noise | 71.9% | 99.4% |

| Rules pipeline on the two scans (137 gold values) | Shown / correct | Recall | Precision | Auto-accepted |
|---|---|---|---|---|
| Before this pass | 18 / 18 | 13.1% | 100% | 18 |
| v1 OCR + the new same-line row reader | 40 / 40 | 29.2% | 100% | 0 |
| **v2 OCR (now the default)** | 88 / 87 | **63.5%** | 98.9% | **0** |

Per scan under v2:
- travelstack_scan (mainboard): R 68.5% (37/54).
- icel_scan (SME): R 60.2% (50/83).

The one wrong value is an OCR misread of a BRLM name ("ILFL" for "IIFL"). It is shown as needs_review, never auto-accepted.

Every digital dev RHP is unchanged. Pooled dev: R 86.0% → 89.5%, P 99.7%, auto-accepted precision 100% (`eval/run_eval_dev.json`).

**Partial:**
- Scans still miss covers and prose (BRLM names, share counts) and unlabelled subtotal rows.
- Both scans are SYNTHETIC (clean renders). No real scanned RHP is in dev, and the SME scan in held-out v2 stays locked.
- `eval/metrics.json` keeps the earlier scan figures until it is regenerated in workstream 9.

## Workstream 1: model stack and fine-tuning

Done so far:
- **No external model API.** The gateway's only active provider is `local` (loopback URLs only; anything else is refused, tested). Gemini and OpenAI code, keys and prices are gone from code, config, `.env.example`, the README, the run instructions, `infra/`, the threat model and the deck (`187994f`; DECISIONS 46). Historical eval records keep their original wording.
- **Data** (DECISIONS 48; rebuilt 2026-12-17 after the Ask fix of DECISIONS 52): 1,055 training examples (page 432, extract 245, ask 238, anchor 140) and 101 dev examples across four tasks; 29 training and 4 dev examples exceed the 4,096-token limit, so 1,026 and 97 were used (`finetune/sweep.json`); anchor eval set 19. Hard negatives: 324 null targets in training, 20 in dev. Held out by document: TMC, ICEL and both SYNTHETIC scans; held-out v4 was never used for data or tuning.
- **Silver:** 39 public SEBI RHPs, of which 34 are usable. The 10% sample check found 111 of 112 targets correct; the one stub led to a new rule. That check was done by the build tool: `human_confirmed: false` until a person re-reads `finetune/data/silver_cards.txt`.
- **Training** (DECISIONS 49): QLoRA on MLX on this Mac; the AWS GPU fallback was not used. Sweep at 150 steps (dev validation loss): rank 8 / LR 1e-4 0.094, rank 16 / LR 1e-4 0.104, rank 16 / LR 2e-4 0.121. Final run (rank 8 / LR 1e-4): early-stopped at step 1,050 after two checks without improvement; step 750 kept, dev loss 0.690 → 0.065; 313 minutes (`finetune/sweep.json`). Adapter: `models/tathya-qwen2.5-7b-au-adapter/` (46 MB, not in git).
- **GGUF tooling** (DECISIONS 50): `llama-export-lora` is built from llama.cpp at the installed commit (with the owner's approval), and the official Q4_K_M base has been downloaded.

- **Evaluation** (`make eval-model`, `eval/model_eval.json`, temperature 0): extraction 14 → 61 of 134 fields (base → fine-tuned), 3 wrong; quote verbatim 64/64; anchor type 16 → 18 of 19; Ask cited answers 12 → 14 of 14; refusal unchanged at 9 of 14; 0 of 30 injections landed for either. Full pipeline recall TMC 88 → 91 of 98, ICEL 66 → 70 of 83; 0 model values auto-verified. Median 3.41 s per call, 4.4 GB.
- **Held-out v4, the one recorded scoring** (`eval/heldout_v4_log.json`, commit `c8c9eda`, 8 fresh RHPs labelled before any run): rules P 95.7% / R 80.8%; with the fine-tuned model P 95.2% / R 82.6%, auto-verified values unchanged. Mainboard (7): P 98.4% / R 84.3%, 8 wrong of 620 auto-verified. **SME (1): P 72.6% / R 54.6%, all 20 wrong values auto-verified: below target.**
- **Exports** (`make export-models`): fused MLX 4-bit and merged GGUF Q4_K_M; exact match with the target on 40 prompts GGUF 12, MLX 11, plain base 7 (`finetune/export_parity.json`). `make serve-local` served the v4 scoring and the Ask red team.
- **Docs:** `docs/model_card.md` (fine-tuned section) and `docs/models/deployment.md`.
- **Ask TATHYA** (1.3a, `bd31cfe`) and the **Microsoft 365 Copilot package** (1.3b, `3464165`): done.

Open: Ask refusal did not improve (9 of 14), and Ask answered only 2 of 4 control questions in the red team; the SME precision gap on v4.

## Workstreams 7–9 (19 Dec)

- **Timed trial** (`eval/timed_trial.json`): Tonbo, TMC and ICEL uploaded together to an empty scratch API (cold parse): all three first drafts ready 25.3 s after the first upload (21.1 s, 15.7 s, 6.5 s per deal), each with IPO Working, IC Note, Exception Report and Audit Trail. Human review time is not measured: it needs DCM reviewers.
- **Tests:** 224 backend tests; browser E2E `assistant.py` 21/21 (all four roles; pipeline, clock, Ask, anchor quality, internal data) and `journey.py` 6/6; load test 20 reviewers × 120 s, 1,822 requests, 0 errors, p95 145 ms after fixing the Documents endpoint (was 4.8 s).
- **Ask red team** with the live model (`eval/redteam_ask.json`): 12 attacks; 1 landed before a code fix (another company's name on this deal's figure), 0 after.
- **Scans** (`docs/security/scans.md`, 2026-12-19): pip-audit and npm audit clean; gitleaks clean; Semgrep 0; Trivy IaC triaged (outbound narrowed to TCP 80/443); ZAP passive baseline on the AWS demo 0 High, 2 Medium accepted (CSP `unsafe-inline`).
- **UI:** Internal data page (role-gated) and Anchor quality panel added.
- **Deck:** 10 slides (title, problem, solution, tasks, walkthrough, unseen IPOs, Excalidraw architecture, AI + security, fine-tuned model, impact + links); team line names Hardik Gupta for UI, UX and deployment. `TATHYA_DECK_FULL=1` builds the 14-slide version with the detail slides. Launch film (1:48, Indian English male voice, captions) linked on slides 1 and 10.

## AWS hosting (organisers' guide, 17 Dec; DECISIONS 51, 55)

✅ Live: `https://35-154-232-126.sslip.io` (status page `/status`), deployed 2026-12-18 and redeployed 2026-12-19 at `1c0b4b2` (outbound narrowed to TCP 80/443) with `make aws-up` on the owner's own AWS account in ap-south-1. The organisers give team accounts only to Finale teams in this round (their email of 14 Dec), so DECISIONS 55 runs the owner's account under the team account's rules:
- `ACCOUNT_MODE=own`: an IAM user's profile for the account in `OWN_ACCOUNT_ID` only; root and keys in environment variables are refused. Team mode still refuses static keys (tested both ways).
- Budget `Tathya-Budget-100USD` (USD 100 a month) read by the same spend gate: `aws-up` is refused at USD 80 (freeze tested). Email alerts are not set: they need the owner's consent to use an address.
- Terraform validates the region, the allowed instance types, the Owner / Project tags and 1–7 day log retention: `make infra-test`, 7/7 pass offline. A repeat plan shows no changes.
- One `t4g.small` host (IMDSv2, encrypted 20 GB disk, ports 80/443 only, no SSH), private encrypted bucket with TLS-only policy, 7-day logs. Estimated cost about USD 0.60 a day (assumption from AWS list prices; the budget shows the real figure).
- `/health` on the live host: reference run present, audit chain intact, storage writable. The model path is off there (`TATHYA_LLM_PROVIDER=none`): the fine-tuned model runs on a workstation GPU (`make serve-local`).
- Teardown: `make aws-down` then `make aws-leftovers`.

## Cross-cutting items still open
- **SME precision** (v4: 72.6%): the SME clean-up stage on slide 9, then a fresh unseen SME set to re-test.
- **Ask:** refusal and recall on control questions (model card limitations).
- **Silver sample** `human_confirmed: false` until a person re-reads `finetune/data/silver_cards.txt`.
- **Human review time** in the timed trial and the time study: needs DCM reviewers.
- **CSP nonce** for `script-src` (ZAP Medium), planned for the PoC.
- **AWS:** budget email alerts need the owner's consent to use an address; tear down after judging (`make aws-down`, `make aws-leftovers`).
