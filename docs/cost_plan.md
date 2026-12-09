# Cost plan (AWS target, ap-south-1)

Nothing is deployed yet. This is the plan to follow before the first deploy. The volumes are **measured** in this repo; unit prices must be taken from the AWS price list for ap-south-1 on the day of the PoC and are left as parameters here, not guessed.

## What one IPO consumes (measured on the public RHPs in this repo)

| Item | Measured | Note |
|---|---|---|
| RHP pages | 519–729 (Tonbo 554, Crystal 729, Encube 570, TMC 519) | Digital text, so no OCR needed |
| Pages needing OCR (Textract) | 0 in the RHPs; scanned price-band ads and the policy extract only (≈ 20 pages expected in the organiser package) | The page router sends only scanned pages to OCR |
| Deterministic pipeline | ≈ 15 s cold parse + ≈ 4–9 s warm run on a laptop | Results are cached by SHA-256: a re-upload is a cache hit |
| Model calls (gap fill + second read) | ≈ 6–12 calls; each prompt ≤ 2 pages × 14,000 characters (≈ 3,500–7,000 input tokens), JSON output ≤ 1,500 tokens | Capped by `llm.max_calls_per_run` |

**Cost per IPO** = Textract pages × price/page + Σ(input tokens × input price + output tokens × output price) + compute seconds × Fargate price + storage. With the volumes above, model and OCR usage are in the tens of thousands of tokens and tens of pages per IPO. At FY26 volume (366 IPOs) the variable cost is small next to fixed infrastructure. Validate this with Cost Explorer tags during the PoC.

## Sizing (smallest viable)

RDS PostgreSQL `db.t4g.micro` · Fargate 0.5 vCPU / 1 GB with workers scaled to zero when the SQS queue is empty · S3 with Object Lock for originals and audit exports · CloudFront + WAF in front of the app.

## Budget guards (personal credits ≈ $100)

- AWS Budgets alerts at $25 / $50 / $75.
- Tear down non-demo stacks nightly.
- Prefer the hackathon's AWS sandbox if one is provided; keep personal credits as backup.
- Cache every OCR and model result. Only pages the router marks as scanned go to Textract.
