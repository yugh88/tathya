# TATHYA runbook

<!-- TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya -->

How to run, check and recover TATHYA. Install and first run are in [`INSTRUCTIONS_TO_RUN.md`](INSTRUCTIONS_TO_RUN.md),
the AWS deployment in [`../infra/README.md`](../infra/README.md), the Copilot package in [`../m365/README.md`](../m365/README.md).

## Services

| Service | Start | Port | Notes |
|---|---|---|---|
| API (FastAPI) | `make api` | 8000 | Needs `TATHYA_JWT_SECRET` outside local development (refuses the default demo password in production) |
| Reviewer app (Next.js) | `cd frontend && npm run dev` | 3000 | `NEXT_PUBLIC_API_URL` points at the API; empty = same origin behind Caddy |
| Local model | `make serve-local` | 8081 | Loopback only. Optional: with it off, every model feature says so and nothing else changes |
| Live demo with the model on | `make demo-model` | 8081 · 18000 · 13000 | Model + API + web on this Mac, own data folder (`build/demo_model/var`, a clone of `var/`; `RESET=1` re-clones). Open http://localhost:13000. Ctrl-C stops all three |

The model is used only if `TATHYA_LLM_PROVIDER=local`. Without it, extraction is rules-only. "Search with model" and Ask TATHYA then return 503 "the model path is off", and nothing is sent anywhere.

## Health checks

- `GET /health` (no sign-in): reference run present, **audit chain intact**, storage writable. HTTP 503 if any check fails. The `/status` page shows the same.
- Audit chain: the Review & audit screen shows "intact" or the first broken sequence number. `GET /api/audit` returns `intact` and `broken_at`.
- Model: `curl -s http://127.0.0.1:8081/v1/models` on the host. If the model is down, extraction falls back to rules and Ask returns refusal "unavailable".

## Configuration (environment)

| Variable | Default | What it does |
|---|---|---|
| `TATHYA_JWT_SECRET` / `TATHYA_JWT_SECRET_PREVIOUS` | random per process (dev) | sign-in tokens; set both during rotation |
| `TATHYA_LLM_PROVIDER` | `none` | `local` turns the model path on |
| `TATHYA_LOCAL_URL` | `http://127.0.0.1:8081/v1` | must be a loopback URL or the gateway refuses it |
| `TATHYA_LOCAL_CONFIDENTIAL` | off | `on` lets the local model read Internal and Confidential documents; never Restricted |
| `TATHYA_RESTRICTED_ROLES` | `reviewer,approver,auditor` | roles that see Restricted values unmasked |
| `TATHYA_ANALYSIS_WORKERS` | 2 | RHPs read at once; the rest queue |
| `TATHYA_MAX_UPLOAD_MB`, `TATHYA_MAX_PAGES` | 64, 1,200 | upload limits |
| `TATHYA_RL_LOGIN_IP`, `TATHYA_RL_LOGIN_FAIL`, `TATHYA_RL_UPLOAD`, `TATHYA_RL_MODEL` | 20/300, 5/900, 6/600, 10/3600 | rate limits (attempts/seconds) |
| `TATHYA_PUBLIC_DEMO` | off | one-click demo accounts; only on the public demo host |
| `TATHYA_OCR_PROFILE` | `v2` | OCR settings (DECISIONS 45) |

## Routine tasks

- **Re-run the reference deal:** `make ingest && make outputs`. A new run is written; earlier runs and every review action stay.
- **Evaluation:** `make eval` (rules, dev set) and `make eval-model` (local model: rules / base / fine-tuned). Locked held-out sets refuse to run: they are scored once, by `--final`, from a clean tree.
- **Rotate the JWT secret:** set the new value in `TATHYA_JWT_SECRET` and the old one in `TATHYA_JWT_SECRET_PREVIOUS`, restart, and remove the old one after a day (8-hour tokens). On AWS: bump `secret_version` and run `make aws-up`.
- **Approve a deal:** only the approver role, and never the same person who made a change (maker ≠ checker). Approval stamps the outputs of that version.

## Incidents

| Symptom | First steps |
|---|---|
| `/health` audit_chain false | Do not edit `var/audit/audit.jsonl`. Note `broken_at` from `/api/audit`, take a copy of the file, and restore it from the last backup or S3 version. The chain makes tampering visible; it cannot repair it. |
| A model answer looks wrong | It cannot have changed a value: model values are always NEEDS REVIEW. Reject the suggestion on the Evidence screen. Ask TATHYA answers are logged (`ask_tathya` audit events) with their citations. |
| Model server down or slow | Extraction continues on rules. Restart `make serve-local`. Check memory: the 4-bit weights alone are 4.0 GB; the measured peak RSS is in `eval/model_eval.json`. |
| Upload refused | The message says which check failed (type, size, pages, active content). Nothing is stored from a refused file; the attempt is in the audit log. |
| Credentials or a key exposed | Revoke it at its source first, rotate (above), remove it from git history, and record what happened. For the hackathon AWS account, tell the organisers marked urgent, as their guide says. |
| AWS spend alert | `make aws-cost`, then `make aws-down` and `make aws-leftovers` if the demo is not needed. Billing lags by hours. |

## Backups

`var/` holds everything stateful: runs, review actions, the audit chain, the stored originals and the outputs. Back it up
as one unit. On AWS the instance is disposable: the bundle and the outputs are in the private S3 bucket. Review state
on the demo host is not kept across instance replacement (`infra/README.md`).
