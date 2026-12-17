# Instructions to Run

TATHYA reads an IPO's public filings, extracts every field with the page it came from, computes the metrics, checks them against the bank's investment policy, and drafts the IPO Working and the IC note for a human to review and approve. The demo uses **public filings and SYNTHETIC limits only**. The system makes no investment decision.

There are two ways to see it: the hosted demo, which only needs a browser, and a local setup.

---

## Path A: hosted demo (browser only)

**URL:** `https://<host>/`, the HTTPS address printed by `make aws-up` (AWS ap-south-1, Mumbai). Health: `https://<host>/status`.
*Until the AWS deployment is applied, the demo runs at https://tathya-red.vercel.app (UI on Vercel, API on Render's free plan), with the interface described below. Sign in by clicking a role. The first click after idle can take about a minute while the API wakes up. Changes made there are lost when the free server restarts.*

The accounts are fictional and the demo password is public: **`tathya-demo`**. Nothing personal is asked.

| User | Role | Can |
|---|---|---|
| asha | Analyst | correct values with a reason, find missing fields, regenerate drafts |
| ravi | Reviewer | review sections, resolve conflicts |
| meera | Approver | approve a version (not one she changed herself) |
| audit | Auditor | read everything, change nothing |

### Click path (about 5 minutes)

1. **Sign in** as `asha`, password `tathya-demo`. Open **Tonbo Imaging India Limited** from the deals list. The left rail has **Overview** and the seven stages, each with this deal's own count. **Guided path for judges** (foot of the rail) lists the same steps and ticks each one as you do it. Press `?` for the keyboard shortcuts and the twelve statuses.
2. **Overview** shows the seven-stage progress with owners, open items by severity, the issue at a glance (each value cited) and evaluation readiness. **CONCLUSION BLOCKED** appears because the policy is a placeholder and the limits are SYNTHETIC.
3. **Evidence.** Choose the **Needs review** chip, then **Bid lot (shares)**. The page image is zoomed to the quoted value. It reads 21; press `C` to confirm it, or, to see the version chain, press `E` (Correct), enter another value (for example `22`, for the demo only) and a reason. A correction says **Version 2 saved** and lists what turned STALE (calculations, a policy check, note sections, Working tabs).
4. Sign in as **`ravi`** (reviewer). **Exceptions**: open **Price band – floor**. The sources are listed by hierarchy rank, and the panel shows what will re-run. Give a rationale and resolve it; this saves a new version. The rail count drops without a reload.
5. **Analysis.** Each metric shows its formula and lineage (inputs with pages, unit, period). STALE metrics say what changed.
6. **Policy.** The seven mandatory checks show the clause (PENDING until the policy extract arrives), threshold, actual and status. The limits show utilisation and headroom. **NO AUTOMATED CONCLUSION** is shown while any input is uncertain.
7. **Outputs.** Click **Regenerate stale sections**. Facts are underlined in blue with their page, calculations in green, and the narrative is labelled **SYSTEM NARRATIVE · NOT A FACT**. Click **Mark section reviewed**, then **Send for approval**. Download the IC note (Word/PDF), the IPO Working (Excel), the exception report and the audit trail. Each is stamped with the run ID and version.
8. Sign in as **`meera`** (approver). **Review & audit** shows the maker (asha), the checker (ravi) and the approver (pending). Click **Approve vN for IC** and give a reason. Then resolve **Price band – cap** yourself (a new version) and return: Approve is now disabled, and the API answers 403 "maker-checker" if asked directly.
9. On **Review & audit**, **Compare** shows what changed between two versions. The audit log shows time, actor, action, field, source page, before, after, rationale and version, and **chain intact**. **Export audit log (CSV)** downloads it.
10. Optional, as `asha`: **New appraisal** (top bar). Upload a public mainboard or SME RHP PDF (up to 64 MB and 1,200 pages). The stages run with their times; verified values are listed as they are checked against their page; then **Open the appraisal**. The new deal appears in the rail with its own counts. The hosted demo does not call a language model, so fields the rules miss stay **NOT FOUND**, never guessed.
11. Optional: sign in as `audit`. Every action is disabled, and Restricted values stay visible because auditors may see them.

---

## Path B: local setup

### Requirements

- Python **3.12**, Node **20** or later, `make`, and about 2 GB free disk.
- macOS or Linux; on Windows, use WSL.
- Optional: LibreOffice (`soffice` on the PATH) for the IC Note PDF; without it the Word file and everything else are still produced.
- No API key is needed. The model path is off unless you turn it on (see the end of this section).

### 1. Get the code

From the source zip, run `unzip tathya-source.zip && cd tathya`. Or clone the repository.

### 2. Backend

```bash
python3.12 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.lock
(cd backend && .venv/bin/pip install --no-deps -e .)
cp .env.example .env          # defaults work as they are; never commit .env
```

### 3. Public filings

The filings are not in the zip. They are re-downloaded from their official sources (SEBI, BSE, the BRLM and the issuer). Each download's SHA-256 is written to `inputs/public/manifest.json`; the committed manifest holds the hashes the evaluation used, so in a git checkout `git diff inputs/public/manifest.json` shows whether a source has changed since:

```bash
scripts/fetch_public.sh
```

The fine-tuned retriever (`model.onnx`, 32.5 MB) is downloaded on first use from the repository's GitHub release and accepted only if its SHA-256 matches `models/bge-small-tathya/card.json`. Offline, retrieval falls back to BM25 and everything else works.

### 4. Run the pipeline, the API and the app

```bash
make ingest                   # Tonbo filings → var/runs/latest.json (≈ 11 s on a laptop)
make outputs                  # IPO Working.xlsx, IC Note.docx/.pdf, exception report, audit export
make api                      # API on http://localhost:8000  (health: /health)
```

In a second terminal:

```bash
cd frontend && npm ci && npm run dev    # app on http://localhost:3000
```

Open http://localhost:3000 and follow the **click path** in Path A. Locally the users and password are the same.

### 5. Tests and the evaluation

```bash
make test                     # backend unit, property, red-team and API tests
make eval                     # eval/report.md and eval/metrics.json; every number in the docs comes from here
cd frontend && npx tsc --noEmit -p .
# browser tests (Playwright; pip install playwright && playwright install chromium) run against a scratch var/:
# see docs/ui/README.md for the commands (e2e/stale_flow.py, journey.py, appraise.py, width.py, lighthouse.mjs)
```

### Optional: the local model path (Apple Silicon)

The model runs on the same machine; nothing is sent anywhere. Weights are not in git: build them with `make finetune && make export-models` (about 7 hours on an M3 Pro 18 GB), or copy the `models/tathya-qwen2.5-7b-au-*` folders from whoever built them.

```bash
python3.11 -m venv finetune/.venv && finetune/.venv/bin/pip install mlx-lm   # once
make serve-local              # the fine-tuned model on 127.0.0.1:8081 (loopback only)
TATHYA_LLM_PROVIDER=local make ingest-llm
```

Without the confidentiality switch only Public documents reach the model; `TATHYA_LOCAL_CONFIDENTIAL=on` also admits Internal and Confidential ones (the model is on the same machine), never Restricted. Model values must pass the same verbatim check and always go to human review. A GGUF build of the same model runs on `llama-server` (CPU or GPU, Linux included): see `docs/model_card.md`.

### Optional: deploy to the hackathon team AWS account (ap-south-1)

```bash
aws configure sso             # once: the access portal URL from the organisers' guide, team account, TeamDeveloper
aws sso login --profile team && export AWS_PROFILE=team
make aws-check                # SSO TeamDeveloper session, ap-south-1, no static keys
make aws-cost                 # team spend vs the USD 100 budget
make aws-up   OWNER="<your name>" PROJECT=<team name>   # ≈ 26 resources; prints the HTTPS URL; refused at USD 80 spent
make aws-down OWNER="<your name>" PROJECT=<team name>   # removes everything, then lists anything still billable
```

Never use access keys with the team account. Billing lags usage by hours: plan to finish well under USD 90.

Details: `infra/README.md`. Controls: `docs/security/checklist.md`. Cost: `docs/cost_plan.md`.

---

## Source zip

Built from the committed code only. Local files, `.env`, the corpus, videos and build output are never included:

```bash
git archive --format=zip --prefix=tathya/ -o tathya-source.zip HEAD
```

It is about 38 MB, under the 50 MB limit. Public filings and the retriever weights are fetched as described above.
