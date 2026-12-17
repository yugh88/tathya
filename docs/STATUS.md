# TATHYA build status

<!-- TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya -->

This file is updated after each workstream. Row-level evidence for every item is in
`docs/meeting/REQUIREMENTS.md`; the reasons for each choice are in `docs/DECISIONS.md`.

Every figure below comes from a run, from `eval/metrics.json` or from an eval file named next to it.

- ✅ **done**: works on its own, tested and committed.
- 🟡 **partial**: works, but something is missing, unverified or waiting for an input.
- ⛔ **blocked**: needs something only someone else can supply.

Last updated: 2026-12-17.

## Summary

| Workstream | State | Commit(s) | Gate evidence |
|---|---|---|---|
| 3: External and internal data | ✅ with 1 partial item (3.3) | `b3c2380` | `test_external_internal.py`; all 8 Tonbo filings classify correctly; source-hierarchy synthetic set 19/19 |
| 4: Upper band everywhere | ✅ | `4e58007` | `test_upper_band.py` (Hypothesis properties: conversion, lots, odd lots); `test_metrics_put_the_upper_band_first_…` |
| 6: Board policy and RBI rules | ✅ (rules not yet verified stay MANUAL_REVIEW by design) | `52e0215` | `test_rbi_rules.py` (8 tests); Tonbo harness policy 14/14 |
| 5: Investment case | ✅ with 1 partial item (5.6) | `7b8c861`, `939c042` | `test_anchor_quality.py`, `test_investment_case.py`; Tonbo IC note: 9/9 sections, 121/121 items, 76 Excel checks |
| 2: Any company | 🟡 | `af793fa`, `94fc1e8`, `84d6992`, `fb86627`, `0ffefd8` | see below |
| 1: Model stack and fine-tuning | 🟡 in progress (training running) | `187994f` | see below |
| 7: Timer, pipeline view, timed trial | ⬜ | | |
| 8: Tests, security, docs, UI | ⬜ | | |
| 9: Outputs, deck, video notes | ⬜ | | |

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
| 5.6 Concise IC note and page count | 🟡 | Tonbo body 6 pages (budget 6), 13 in total |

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
| 2.3 Honest unseen score | 🟡 | `eval/heldout_v3_log.json`, unseen and recorded unchanged (rules only): mainboard P 98.8% / R 85.9%; **SME P 76.9% / R 30.3%** |

**After the fixes** (v3 is now dev; `eval/run_eval_dev.json`):

| Board | Precision | Recall | Auto-accepted precision |
|---|---|---|---|
| Mainboard | 99.7% | 93.5% | 100% |
| SME | 99.7% | 82.0% | 100% |

**Held-out v4** (built 2026-12-16/17, commits `62bd071`, `db80801`):
- 7 mainboard RHPs and 1 SME RHP;
- selection recorded and the set locked before any PDF was opened;
- 906 gold fields, labelled from the pages and frozen by hash before any run;
- not yet scored. It is reserved for one rules re-test and one fine-tuned model test.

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

## Workstream 1: model stack and fine-tuning (in progress)

Done so far:
- **No external model API.** The gateway's only active provider is `local` (loopback URLs only; anything else is refused, tested). Gemini and OpenAI code, keys and prices are gone from code, config, `.env.example`, the README, the run instructions, `infra/`, the threat model and the deck (`187994f`; DECISIONS 46). Historical eval records keep their original wording.
- **Data** (DECISIONS 48; rebuilt 2026-12-17 after the Ask fix of DECISIONS 52): 1,055 training examples (page 432, extract 245, ask 238, anchor 140) and 101 dev examples across four tasks; anchor eval set 19. Hard negatives: 324 null targets in training, 20 in dev. Held out by document: TMC, ICEL and both SYNTHETIC scans; held-out v4 is still locked.
- **Silver:** 39 public SEBI RHPs, of which 34 are usable. The 10% sample check found 111 of 112 targets correct; the one stub led to a new rule. That check was done by the build tool: `human_confirmed: false` until a person re-reads `finetune/data/silver_cards.txt`.
- **Training** (DECISIONS 49): the QLoRA sweep is running on MLX on this Mac. The AWS GPU fallback is not used.
- **GGUF tooling** (DECISIONS 50): `llama-export-lora` is built from llama.cpp at the installed commit (with the owner's approval), and the official Q4_K_M base has been downloaded.

Still to do: the final run, `make eval-model` (rules / base / fine-tuned), the exports and parity check, the model card and deployment note, 1.3a Ask drawer, 1.3b M365 Copilot package, 1.4 `serve-local` check, and the v4 recorded scorings.

## Hackathon AWS team account (organisers' guide, 17 Dec)

✅ Code and docs follow the guide (DECISIONS 51):
- SSO-only preflight (`make aws-check`), which refuses static keys, other roles and other regions.
- `make aws-cost` reads team spend against the USD 100 budget; `aws-up` is refused at USD 80.
- `make aws-leftovers` covers the cleanup checklist and runs after every `aws-down`.
- Terraform validates the region, allowed instance types, the Owner / Project tags and log retention: `make infra-test`, 7/7 pass offline.
- Nothing has been created in the account yet: `aws-up` needs the owner's SSO sign-in and go-ahead.

## Cross-cutting items still open
- **Unpushed commits:** the user decides when to push.
