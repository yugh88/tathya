# TATHYA (तथ्य, "fact")

*Every number has a page. Every decision has a human.*

## Ownership

**TATHYA (c) 2026 Yugh Juneja. All rights reserved.** Canonical source: https://github.com/yugh88/tathya

Proprietary: no permission is granted to copy, modify, distribute or use this work, except that the organisers and judges of the AU Small Finance Bank AUreka hackathon may view and run it to evaluate the submission. See [`LICENSE`](LICENSE), [`NOTICE`](NOTICE) and [`AUTHORS`](AUTHORS).

A prototype for AU Small Finance Bank's AUreka 2026 problem statement UC2, AI-powered IPO Note and Investment Working automation. TATHYA reads an IPO's offer documents and prepares an IPO Working (Excel), an IC Note (Word/PDF), an exception report and an audit trail. A human reviews, corrects and approves every draft. **It never makes or executes an investment decision.**

> Prototype – not an official AU Bank product. The policy file is a v0 placeholder and the exposure limits are SYNTHETIC until the organiser's data package is released.

## What it does

1. **Ingest.** Upload quarantine checks magic bytes, size and page caps, and rejects PDFs with JavaScript, launch actions, embedded files or encryption. Originals are stored read-only under their SHA-256. A metadata record holds owner, confidentiality and version date.
2. **Extract with citations.** Rule-based anchors follow SEBI ICDR sections. Every value carries file, page, bbox and a verbatim quote. A verifier rejects any value whose quote is not on the cited page.
3. **Validate.** The PS source hierarchy applies. Disagreements become exceptions and the value is withheld until a reviewer chooses. An as-of guard drops documents dated after the appraisal date.
4. **Compute.** A `Decimal` engine computes on unrounded inputs and records formula, inputs and lineage. Division by zero, negative denominators and non-comparable periods are flagged, never computed.
5. **Test policy.** A YAML rule engine references each clause. Statuses are PASS / FAIL / CONDITIONAL / MANUAL_REVIEW, and the whole conclusion is **BLOCKED** when inputs or the policy version are uncertain.
6. **Draft.** The IPO Working uses live Excel formulas, each checked against the engine. The IC Note labels every line as Extracted / Calculated / Narrative, and its recommendation fields are human-only.
7. **Review.** A deal opens with Overview and seven stages in a fixed rail (Documents, Evidence, Exceptions, Analysis, Policy, Outputs, Review & audit), each with that deal's own count. A field shows its value beside the source page, zoomed to the quoted region. A correction or resolution needs a reason and creates a new version. Dependent calculations, policy checks, note sections and Working tabs turn STALE until regenerated, and outputs are stamped with the run ID and version. Maker ≠ checker is enforced by the API (tested) and the audit is hash-chained. "New appraisal" uploads one RHP and streams its staged run, with measured times, into its own deal. Playwright tests walk the full journey (analyst corrects, reviewer resolves and regenerates, approver approves, self-approval refused) and the new appraisal. Lighthouse on a production build: accessibility 100 on Overview and Evidence, performance 99 and 96. Screenshots next to the approved mocks, and the differences from them, are in `docs/ui/`.

An optional model path does a second read and **fills gaps**, through a swappable model gateway. It only ever receives Public documents; Internal, Confidential and Restricted documents (policy extract, CME summary) use deterministic extraction only. Model values must pass the same verbatim check, anything only the model found is queued for review, and each one is logged in the audit trail with provider, model and prompt version.

## Deployment

**Prototype deployed on Vercel (UI) + Render (API)**, using public data and SYNTHETIC limits only: https://tathya-red.vercel.app. Pick a role and click: the accounts are fictional and the demo password is public, so nothing personal is asked. The first click after idle can take about a minute while the free API server wakes up. **AWS ap-south-1 (Mumbai):** Terraform in `infra/` (`make aws-up` / `make aws-down`: one t4g.small, Caddy HTTPS, private S3, Parameter Store, Session Manager); validated and planned, not yet applied. Step-by-step for both the hosted demo and a local setup: [`docs/INSTRUCTIONS_TO_RUN.md`](docs/INSTRUCTIONS_TO_RUN.md). Operations: [`docs/runbook.md`](docs/runbook.md). API: [`docs/api/openapi.json`](docs/api/openapi.json). Data protection: [`docs/dpia_note.md`](docs/dpia_note.md). Microsoft 365 Copilot: [`m365/README.md`](m365/README.md).

| Model provider | Status |
|---|---|
| `local`: TATHYA's fine-tuned open-weight model (Qwen2.5-7B-Instruct + AU adapter, Apache-2.0) on the same machine, loopback address only | the only active provider ([model card](docs/model_card.md)) |
| Amazon Bedrock in AU's AWS account (ap-south-1, VPC endpoints) | stub, fails closed (target deployment) |
| AU's self-hosted endpoint inside the bank network | stub, fails closed (target deployment) |

No external model API is called anywhere in the product (DECISIONS 46). Switching provider is one setting: `TATHYA_LLM_PROVIDER`.

## Run it

```bash
make test                      # unit, property, red-team and synthetic tests
scripts/fetch_public.sh        # re-download the public Tonbo filings (SEBI/BSE/BRLM/issuer)
make ingest                    # deterministic pipeline on inputs/ → var/runs/latest.json
make outputs                   # IPO Working.xlsx, IC Note.docx/.pdf, exception report, audit export
make eval                      # eval/report.md + eval/metrics.json (also re-runs the deals/ generalisation set)
make api                       # reviewer API on :8000 (demo users: asha / ravi / meera / audit)
cd frontend && npm install && npm run dev   # reviewer app on :3000
```

To run another IPO, put its public RHP under `deals/<id>/inputs/public/` with a `deal.yaml`, then call `run(deal="<id>")`. Model gap fill: `make serve-local` in one terminal (the fine-tuned model on 127.0.0.1:8081), then `TATHYA_LLM_PROVIDER=local make ingest-llm`.

## Measured (see `eval/report.md`)

All numbers are produced by `make eval`; none is typed by hand. The gold sets are team-labelled, not the organiser's answer key.

- **Tonbo (reference RHP):** extraction 128/129; calculations 47/47 against an independent exact-rational oracle and 10/10 against the issuer's printed figures; 124/124 material facts cited; 10/10 policy statuses; IC note 9/9 sections.
- **Never-seen RHPs (first run, gold labelled first):** mainboard Crystal Crop 44/105, Encube 33/122, TMC 19/105, with two wrong values in 332 fields. The first **SME** RHP (IC Electricals: ₹ lakh, Indian GAAP) **crashed** on first contact. After a generic crash fix it scores 6/88, with 3 wrong risk-factor values read from a preamble list. Every other miss was an explicit NOT FOUND. SME layouts are the clearest gap. Fixes made after a first run turn that RHP into a dev set, so later scores on it are optimistic. On held-out TMC the model gap fill raised 19 → 32/105 with no wrong value verified, in a run cut short by the free API tier's daily cap.
- **Prompt injection:** 0/315 attacker values verified when the model fully obeys the attack (105 attack strings × 3 moves). The phrase tripwire, broadened on the dev set, catches 29/30 attacks on a held-out set frozen before the change (1/30 benign lines flagged, 0 of 12,432 real filing pages), but values still rely on verification and review, not detection.
- **Synthetic edge cases:** all pass (scale labels, bracket negatives, missing rows, merged columns, OCR noise, conflicts, stale sources).

## Layout

`backend/tathya`: ingest, extract, validate, calc, policy, outputs, review, audit, api, eval · `frontend/`: Next.js reviewer app · `policies/`: versioned rule files · `deals/`: generalisation RHPs with gold labels · `eval/`: gold, red team, reports · `deck/`: submission deck (built from `eval/metrics.json`) · `docs/`: threat model, cost plan, compliance matrix, model card, demo script, security scans. The AWS production target is a design on the deck; no infrastructure code yet.

## Limitations

See `eval/report.md` ("Limitations") and `docs/compliance_matrix.md`. Most importantly: recall on IPOs drafted differently from the reference depends on the model gap fill under human review; the first SME RHP scored 6/88 after a crash fix; the policy, CME limits and productivity baseline are placeholders or assumptions until AU's data arrives; nothing is deployed yet.
