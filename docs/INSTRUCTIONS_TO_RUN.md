# Instructions to Run

TATHYA reads an IPO's public filings, extracts every field with the page it came from, computes the metrics, checks them against the bank's investment policy, and drafts the IPO Working and the IC note for a human to review and approve. The demo uses **public filings and SYNTHETIC limits only**. The system makes no investment decision.

There are two ways to see it: the hosted demo, which only needs a browser, and a local setup.

---

## Path A: hosted demo (browser only)

**URL:** `https://<host>/`, the HTTPS address printed by `make aws-up` (AWS ap-south-1, Mumbai). Health: `https://<host>/status`.
*Until the AWS deployment is applied, the previous prototype is at https://tathya-red.vercel.app. It runs the earlier interface, so some labels below differ.*

The accounts are fictional and the demo password is public: **`tathya-demo`**. Nothing personal is asked.

| User | Role | Can |
|---|---|---|
| asha | Analyst | correct values with a reason, find missing fields, regenerate drafts |
| ravi | Reviewer | review sections, resolve conflicts |
| meera | Approver | approve a version (not one she changed herself) |
| audit | Auditor | read everything, change nothing |

### Click path (about 5 minutes)

1. **Sign in** as `asha`, password `tathya-demo`. You land on the list of IPO workspaces.
2. Open **TONBO IMAGING INDIA LIMITED**. The **Overview** shows the run's status, its version and what needs attention. The left rail has the six sections plus **Start here**.
3. Click **Start here** for the guided path. Each step turns done as you complete it.
4. **Evidence & Extraction.** Fields are grouped by RHP section. Click **Needs review** to filter, then open **Bid lot (shares)**. The split view shows the value next to the RHP page with the source highlighted. Keys: J/K to move, A to accept, C to correct, N for not applicable.
5. **Correct** the value: enter `21` and give a reason, for example "Checked against the Bid Lot row of the final prospectus, p.9". This creates **version 2**. Anything computed from the field becomes **STALE**.
6. **Calculations.** Each metric shows its formula and its inputs, each input linked to its page. STALE metrics ask to be recomputed.
7. **Policy Checks.** Each rule shows PASS, FAIL, CONDITIONAL or MANUAL REVIEW, with the clause and the utilisation against the limit. The conclusion is **BLOCKED**, because the policy is a placeholder and the limits are SYNTHETIC.
8. **Outputs.** As asha, **Approve version 2** is disabled: the person who made a change cannot approve it.
9. Sign out. Sign in as **`meera`**, open the same IPO and go to **Outputs**. Approve version 2 with a reason, then click **Regenerate at version 2**. Download the IPO Working (Excel) and the IC Note (Word or PDF). Each is stamped with the run, the version and the approver.
10. **Audit & History.** Every version, who made it and why. The hash-chained audit trail shows "hash chain verified". **View** opens version 1 read-only. **Export CSV** downloads the audit trail.
11. Optional, as `asha`: on the home page, **Analyse a new RHP**. Upload any public mainboard or SME RHP PDF (up to 64 MB and 1,200 pages). Progress is shown by stage, then field coverage, then **Open the workspace**. The hosted demo does not call a language model, so fields the rules miss stay **NOT FOUND**, never guessed.
12. Optional: sign in as `audit`. Every action is disabled and the page says the auditor is read-only.

Status words used throughout: PASS, FAIL, CONDITIONAL, MANUAL REVIEW, BLOCKED, NOT FOUND, STALE. The legend is in the left rail.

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
backend/.venv/bin/python frontend/e2e/guided.py   # browser journey (needs make api + npm run dev; pip install playwright && playwright install chromium)
```

### Optional: the model path (Public documents only)

Put `TATHYA_LLM_PROVIDER=gemini` and your own `GEMINI_API_KEY` in `.env`, then run `make ingest-llm`. Only documents classed Public are ever sent. Model values must pass the same verbatim check and always go to human review. The free tier allows about 20 requests per model per day.

### Optional: deploy to your own AWS account (ap-south-1)

```bash
aws configure                 # credentials for the target account, region ap-south-1
make aws-up                   # ≈ 26 resources; prints the HTTPS URL (about $13.7 a month if left running)
make aws-down                 # removes everything it created
```

Details: `infra/README.md`. Controls: `docs/security/checklist.md`. Cost: `docs/cost_plan.md`.

---

## Source zip

Built from the committed code only. Local files, `.env`, the corpus, videos and build output are never included:

```bash
git archive --format=zip --prefix=tathya/ -o tathya-source.zip HEAD
```

It is about 38 MB, under the 50 MB limit. Public filings and the retriever weights are fetched as described above.
