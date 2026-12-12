# Cost plan (AWS ap-south-1)

Two parts: the **prototype deployment** in `infra/`, priced from the AWS Price List API for Mumbai, and the **PoC target** design for AU's own account.

**Real AWS spend so far: none.** The Terraform is written, validated and planned (26 resources) but has not been applied, so no charge has been incurred yet. After `make aws-up`, actual spend is read from Cost Explorer filtered by the tag `Project=tathya`. Activate that tag as a cost-allocation tag once; data appears after about 24 hours. Record it here; do not replace it with the estimate below.

## Prototype deployment (`infra/`): list prices

Unit prices come from the AWS Price List API (publication date 2026-12-11, region ap-south-1, on-demand, USD), fetched and summed by `scripts/aws_cost.py` into `eval/aws_cost.json`. A month is 730 hours.

| Resource | Unit price | Quantity | Per month |
|---|---|---|---|
| EC2 t4g.small, Linux, on-demand | $0.0112 per hour | 730 h | $8.18 |
| EBS gp3 root volume | $0.0912 per GB-month | 20 GB | $1.82 |
| Public IPv4 address, in use (auto-assigned, no Elastic IP) | $0.005 per hour | 730 h | $3.65 |
| CloudWatch Logs, custom logs ingested | $0.67 per GB | ≈ 0.1 GB (estimate: four quiet services) | ≈ $0.07 |
| CloudWatch Logs storage (7-day retention) | $0.03 per GB-month | < 0.05 GB | < $0.01 |
| S3 Standard (bundles ≈ 0.1 GB; outputs expire after 30 days) | $0.025 per GB-month | ≈ 0.12 GB | < $0.01 |
| S3 gateway endpoint, VPC, subnet, internet gateway, security group, IAM, Parameter Store (standard) | no charge | | $0 |
| **Total, running all month** | | | **≈ $13.7** (≈ $0.45 a day, ≈ $0.019 an hour) |

Excluded by design: NAT gateway (≈ $0.056 per hour plus data), load balancer, Elastic IP, EKS, SageMaker, OpenSearch. Data transfer out to judges' browsers is a few MB per session; the first 100 GB a month are free. `make aws-down` removes every resource above, so nothing billable remains. Destroy also deletes the 7-day log group and empties the bucket.

### Cost per IPO on the prototype

The instance is a fixed cost: analysing one more RHP adds seconds of CPU on a machine that is running anyway. The deterministic pipeline measured 11.0 s on a laptop for the 554-page Tonbo RHP: a 6.83 s cold parse plus 4.21 s for the pipeline (`eval/metrics.json`). On a t4g.small it will be slower, so time it after deploying. Even at 2 minutes, the marginal compute is 2/60 × $0.019 ≈ **$0.0006 per IPO**. No model tokens are spent: the hosted demo runs with the model path off. Spread over volume, the fixed ≈ $165 a year is:

| IPOs appraised per year | Infrastructure cost per IPO |
|---|---|
| 10 | ≈ $16.5 |
| 50 | ≈ $3.3 |
| 366 (FY26 volume) | ≈ $0.45 |

## PoC target (AU's account): what one IPO consumes

| Item | Measured | Note |
|---|---|---|
| RHP pages | 519–729 (Tonbo 554, Crystal 729, Encube 570, TMC 519) | Digital text, so no OCR needed |
| Pages needing OCR (Textract) | 0 in the RHPs; scanned price-band ads and the policy extract only (≈ 20 pages expected in the organiser package) | The page router sends only scanned pages to OCR |
| Deterministic pipeline | 11.0 s first run on a laptop (6.83 s cold parse + 4.21 s pipeline) | Results are cached by SHA-256: a re-upload is a cache hit |
| Model calls (gap fill + second read) | ≈ 6–12 calls; each prompt ≤ 2 pages × 14,000 characters (≈ 3,500–7,000 input tokens), JSON output ≤ 1,500 tokens | Capped by `llm.max_calls_per_run`; token cost per IPO not yet measured on Bedrock |

**Cost per IPO** = Textract pages × price/page + Σ(input tokens × input price + output tokens × output price) + compute seconds × compute price + storage. Bedrock and Textract prices for ap-south-1 should be taken from the price list on the day of the PoC, as above, not guessed.

## Sizing for the PoC (smallest viable)

RDS PostgreSQL `db.t4g.micro` · Fargate 0.5 vCPU / 1 GB with workers scaled to zero when the SQS queue is empty · S3 with Object Lock for originals and audit exports · CloudFront + WAF in front of the app.

## Budget guards

- AWS Budgets alerts at $25 / $50 / $75 on the account that runs the prototype.
- `make aws-down` when judging ends. Nothing in `infra/` survives a destroy.
- Cache every OCR and model result. Only pages the router marks as scanned go to Textract.
