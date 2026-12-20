# TATHYA (तथ्य, "fact")

*Every number has a page. Every decision has a human.*

TATHYA drafts the **IPO Working** (Excel) and the **IC Note** (Word/PDF) for an IPO from its offer documents and the bank's own policy data, together with an **exception report** and a **hash-chained audit trail**. Every value carries the page and the verbatim quote it came from, all arithmetic is done in code, and people review, correct and approve every draft. **It never makes or executes an investment decision.**

Built for AU Small Finance Bank's AUreka 2026 hackathon, problem statement **UC2: AI-powered IPO Note and Investment Working automation**.

| | |
|---|---|
| **Live demo** | https://35-154-232-126.sslip.io (pick a role and click; fictional accounts, public filings and SYNTHETIC bank limits only) |
| **Launch video** (1:48) | https://youtu.be/QYmgAgvZJ14 |
| **Deck** (10 slides) | [`deck/TATHYA_UC2_Deck.pdf`](deck/TATHYA_UC2_Deck.pdf) |
| **Team Legit** | Yugh Juneja (engine, AI, backend) · Hardik Gupta (UI, UX, deployment) |

> Prototype – not an official AU Bank product. The investment-policy file is a v0 placeholder and the exposure limits are SYNTHETIC until AU's own extract is loaded. RBI rules are real (read from rbi.org.in).

## Ownership

**TATHYA (c) 2026 Yugh Juneja. All rights reserved.** Canonical source: https://github.com/yugh88/tathya

Proprietary: no permission is granted to copy, modify, distribute or use this work, except that the organisers and judges of the AU Small Finance Bank AUreka hackathon may view and run it to evaluate the submission. See [`LICENSE`](LICENSE), [`NOTICE`](NOTICE) and [`AUTHORS`](AUTHORS).

## Architecture

![TATHYA architecture: people sign in to the reviewer app, which calls the API; the API runs seven governed stages inside a private network in Mumbai; a local fine-tuned model is reached only through a gateway, and no document leaves the host](deck/architecture/architecture.png)

*Editable source: [`deck/architecture/tathya_architecture.excalidraw`](deck/architecture/tathya_architecture.excalidraw) (open it at [excalidraw.com](https://excalidraw.com)). Regenerate: `python deck/architecture/make_scene.py`, then `python deck/architecture/render.py <dir with @excalidraw/utils>`.*

**How to read it.** Blue boxes are neural (a model or OCR reads text). Green boxes are guardrails (code that checks the model and the documents). White boxes are deterministic code. The dashed line is the trust boundary: everything inside runs in one private network in Mumbai (ap-south-1) under the bank's own keys. Today that is our own AWS account with public filings and SYNTHETIC bank data. In the PoC, the same design moves into AU's account.

### The four design rules

1. **Deterministic core, AI at the edges.** Models only read text. Arithmetic, policy tests, conflict handling and decisions are code, so the same input always gives the same output, and an auditor can reproduce every number.
2. **Verify before trust.** A value without a verbatim quote that code finds on the cited page is rejected. A value that only the model found is never auto-verified: it goes to a reviewer as NEEDS REVIEW.
3. **No external model.** The only model is TATHYA's own fine-tuned open-weight model on the same host, reached through a gateway that accepts loopback addresses only. Restricted documents (policy extract, CME position) never reach a model.
4. **Append-only, hash-chained audit.** A correction creates a new version with its reason. The original stays, and every event's SHA-256 includes the previous one.

### Components

| Component | What it does | Code |
|---|---|---|
| Sign-in & edge | Roles (analyst, reviewer, approver, auditor) enforced by the API, not just the screen; rate limits on sign-in, upload and model calls | `backend/tathya/api/` |
| Reviewer app | Next.js. Overview with a card per role, seven stages in the left rail, each value beside its source page, keyboard review | `frontend/` |
| API | FastAPI: runs, review actions, outputs, Ask TATHYA, audit export ([OpenAPI](docs/api/openapi.json)) | `backend/tathya/api/` |
| Object store | Originals stored read-only under their SHA-256; outputs stamped with run ID and version | `backend/tathya/storage.py` |
| Review store | Review actions and versions as an append-only overlay on the run | `backend/tathya/review/` |
| Audit chain | Hash-chained events, verified on the audit page | `backend/tathya/audit/` |
| Model gateway | One active provider, `local`; refuses non-loopback URLs and Restricted documents; logs provider, model and prompt version per value | `backend/tathya/llm/` |
| Local AU model | Qwen2.5-7B-Instruct (Apache-2.0) with TATHYA's QLoRA adapter, served on 127.0.0.1 ([model card](docs/model_card.md)) | `finetune/`, `make serve-local` |
| Copilot package | Microsoft 365 Copilot declarative agent + read-only API plugin, schema-validated; needs AU's tenant to install | `m365/` |

### The seven governed stages

| # | Stage | What happens | Code |
|---|---|---|---|
| 1 | **Quarantine** | Checks magic bytes, size and page caps; rejects PDFs with JavaScript, launch actions, embedded files or encryption; records owner, confidentiality and version date | `ingest/` |
| 2 | **Parse · OCR** | Text layer per page, OCR (Tesseract, 400 dpi, denoised and deskewed) where there is none; pages cached by file hash | `ingest/` |
| 3 | **Extract** | Rules first, following SEBI ICDR sections; the model fills only the gaps. Each value has file, page, box, unit, period and verbatim quote | `locate/`, `extract/` |
| 4 | **Verify quote** | Code searches the quote on the cited page; no match, no value. Conflicts follow the source hierarchy (SEBI and exchanges first) and become exceptions for a person | `validate/`, `config/source_hierarchy.yaml` |
| 5 | **Compute** | `Decimal` engine on unrounded inputs, at the **upper price band** (lower band alongside); formula and lineage per metric; division by zero and non-comparable periods are flagged, never computed | `calc/`, `analysis/` |
| 6 | **Policy** | Board-policy rules and 4 RBI rules, each with its clause, threshold and actual value: PASS / FAIL / CONDITIONAL / MANUAL REVIEW. The conclusion is **BLOCKED** when an input or the policy version is uncertain | `policy/`, `policies/`, `config/rbi_rules_v1.yaml` |
| 7 | **Draft** | IPO Working with live Excel formulas, each checked against the engine; IC Note with every line labelled Extracted, Calculated or Narrative; exception report; audit export. Recommendation fields are human-only | `outputs/` |

Then **review**: a correction or resolution needs a reason and creates a new version. Everything that depends on it turns STALE until it is regenerated. **Maker ≠ checker** is enforced by the API: whoever edited a version cannot approve it.

## Measured

Every number is produced by `make eval` (`eval/metrics.json`, `eval/report.md`); none is typed by hand. Gold labels are ours, written before each scoring run, not the organisers' answer key.

| What | Result | Source |
|---|---|---|
| Extraction on Tonbo Imaging (reference RHP, 554 pages) | **128/129** fields, critical **61/61** | `eval/metrics.json` |
| Calculations vs an independent exact-fraction checker | **47/47**; 10/10 vs figures the issuer printed | `eval/metrics.json` |
| Facts with a verbatim quote verified on the cited page | **249/249**; material facts cited **155/155** | `eval/metrics.json` |
| Policy checks as expected | **14/14**; conclusion BLOCKED (placeholder policy) | `eval/metrics.json` |
| IC Note | 9/9 sections, 121/121 items | `eval/metrics.json` |
| 11 RHPs never seen before, first run | 184 values committed across 713 labelled fields, **10 wrong**; every other gap was NOT FOUND, never guessed | `eval/generalisation/` |
| Fresh locked set v4 (8 RHPs, scored once) | mainboard (7) precision **98.4%**, recall 84.3% · SME (1) precision **72.6%**, recall 54.6% | `eval/heldout_v4_log.json` |
| Fresh locked set v5 (2 SME RHPs, after the SME fixes) | scored once with the old code and once with the fixes: precision **97.9%** both, recall 69.0%; wrong values auto-accepted **3 → 0**; no wrong financial figure on either | `eval/heldout_v5_log.json`, `eval/heldout_v5_before_fix_log.json` |
| Prompt injection planted in real pages | **0/315** attacker values verified | `eval/redteam/` |
| Ask TATHYA attacks, live model | 12 attacks, 0 landed (after one code fix) | `eval/redteam_ask.json` |
| Fine-tuned model on held-out deals | extraction 14 → 61 of 134 fields; quotes verbatim 64/64; anchor type 16 → 18 of 19; refusals unchanged at 9/14 | `eval/model_eval.json` |
| Machine time, Tonbo first run | **14.3 s** (6.86 s parse + 7.48 s pipeline); 3 RHPs uploaded together: all drafts in 25.3 s | `eval/timing_study.json`, `eval/timed_trial.json` |
| Time per case | 53 min of review (timed by our team) + 14.3 s vs AU's own 4–5 hours: **78–82% less** | deck, slide 10 |
| Load | 20 reviewers × 120 s: 1,822 requests, 0 errors, p95 145 ms | `eval/load_test.json` |

## Deployment

The live demo runs on **our own AWS account in Mumbai (ap-south-1)**, deployed with Terraform (`infra/`):
- one ARM host with HTTPS via Caddy;
- a private S3 bucket for the bundle and originals, and secrets in Parameter Store;
- Session Manager instead of SSH, with outbound traffic limited to TCP 80/443;
- a budget alarm, and a deploy guard that refuses once USD 80 is spent.

| Command | Does |
|---|---|
| `make aws-up` / `make aws-down` | create or destroy the stack (a new host gets a new address) |
| `make aws-bundle && scripts/aws_web_update.sh` | update only the web app, keeping the host and address |

Step by step: [`docs/INSTRUCTIONS_TO_RUN.md`](docs/INSTRUCTIONS_TO_RUN.md) · operations: [`docs/runbook.md`](docs/runbook.md) · cost: [`docs/cost_plan.md`](docs/cost_plan.md) · data protection: [`docs/dpia_note.md`](docs/dpia_note.md).

| Model provider | Status |
|---|---|
| `local`: the fine-tuned model on the same machine, loopback only | the only active provider |
| Amazon Bedrock in AU's account (ap-south-1, VPC endpoints) | stub, fails closed (PoC target) |
| AU's self-hosted endpoint inside the bank network | stub, fails closed (PoC target) |

The 7B model needs a GPU, so on the small demo host it is off and Ask TATHYA says so. The model results above were measured locally through the same gateway.

## Security

- **Access:** roles and maker ≠ checker are enforced server-side. Signed tokens expire after 8 hours. Production sign-in is AU SSO with mandatory MFA (see the sign-in page).
- **Documents:** document text is treated as data, never as instructions. Upload quarantine applies, originals are read-only, and Restricted documents never reach a model.
- **Scans** ([`docs/security/scans.md`](docs/security/scans.md)):
  - pip-audit and npm audit (app): 0 known vulnerabilities;
  - gitleaks: no secrets in history;
  - Trivy: IaC findings triaged;
  - ZAP baseline on the live site: 0 High, 2 Medium accepted (CSP `unsafe-inline`; a nonce-based CSP is planned for the PoC).
- **Threat model:** [`docs/threat_model.md`](docs/threat_model.md); requirement-by-requirement status: [`docs/meeting/REQUIREMENTS.md`](docs/meeting/REQUIREMENTS.md), [`docs/compliance_matrix.md`](docs/compliance_matrix.md).

## Run it locally

**With Docker (one command).** Needs Docker Desktop or Docker Engine with Compose.

```bash
docker compose up --build      # first start builds the Tonbo run from inputs/public (~30 s)
# open http://localhost:3000 and pick a demo role (password tathya-demo); API on http://localhost:8000
# ports busy? WEB_PORT=3100 API_PORT=8100 docker compose up --build
docker compose down -v         # stop and remove the run data volume
```

If `inputs/public/` has no PDFs, run `scripts/fetch_public.sh` first. Both images carry the owner and copyright in
their OCI labels (`docker inspect tathya-api:local`), and the API's `/api/health` names the owner and source.

**Without Docker.**

```bash
make test                      # unit, property, golden, red-team and synthetic tests
scripts/fetch_public.sh        # re-download the public Tonbo filings (SEBI/BSE/BRLM/issuer)
make ingest                    # pipeline on inputs/ → var/runs/latest.json
make outputs                   # IPO Working.xlsx, IC Note.docx/.pdf, exception report, audit export
make eval                      # eval/report.md + eval/metrics.json
make api                       # reviewer API on :8000 (demo users: asha / ravi / meera / audit)
cd frontend && npm install && npm run dev   # reviewer app on :3000
```

To run another IPO, put its public RHP under `deals/<id>/inputs/public/` with a `deal.yaml`, then call `run(deal="<id>")`. Model gap fill: `make serve-local` (the fine-tuned model on 127.0.0.1:8081), then `TATHYA_LLM_PROVIDER=local make ingest-llm`.

## Repository layout

| Path | Contents |
|---|---|
| `backend/tathya/` | ingest, locate, extract, validate, calc, analysis, policy, outputs, review, audit, llm, api, eval |
| `frontend/` | Next.js reviewer app and browser tests (`frontend/e2e/`) |
| `policies/`, `config/` | versioned policy rules, RBI rules, source hierarchy, field definitions, GAAP label map |
| `deals/` | unseen RHPs with their gold labels |
| `eval/` | gold sets, red team, reports and `metrics.json` |
| `finetune/` | training data, sweep, adapter and export parity |
| `infra/` | Terraform for AWS ap-south-1 |
| `m365/` | Microsoft 365 Copilot package |
| `deck/` | the deck (built from `eval/metrics.json`) and the Excalidraw architecture diagram |
| `docs/` | decisions log, status, threat model, model card, runbook, security scans |

## Limitations

- **SME layouts still need a person.** On the fresh SME RHP of set v4, precision was 72.6%: an unnamed Notes column shifted every year by one, and the investor split came from the regulatory wording. Both were fixed generically on dev prospectuses (DECISIONS 56), then re-tested on two fresh SME RHPs (set v5): no wrong value was accepted without a person, and no financial figure was wrong. Recall on SME layouts is 69%, so misses come back NOT FOUND, and on an SME deal every financial figure is confirmed by a reviewer by design.
- **The bank's data isn't loaded yet.** The investment policy and the CME limits are placeholders until AU's extract is loaded, which is why the conclusion is BLOCKED.
- **Review time is our estimate.** It was timed by our team, not by AU's DCM analysts, and a DCM time study is in the PoC plan.
- **OCR is lightly tested.** It was tested on SYNTHETIC scans only, not yet on a real scanned RHP.
- **The model is off on the demo.** The fine-tuned model needs a GPU host, and the demo host has none.
