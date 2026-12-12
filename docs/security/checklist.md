# Security controls checklist

Status key: **Verified** = checked by a test, a request or a screenshot in this repo. **In plan** = present in the validated Terraform plan (`infra/`), not yet deployed. **Pending deploy** = can only be checked on the live AWS stack, which has not been applied yet. **Open** = not done.

Evidence: `docs/security/evidence.md` (requests and plan output), `docs/security/screenshots/`, `docs/security/scans.md` (dependency, secret and IaC scans).

## AWS deployment (ap-south-1, `infra/`)

| Control | Status | Evidence |
|---|---|---|
| Region ap-south-1 (Mumbai) | In plan | `infra/variables.tf` default; provider region |
| One t4g.small, gp3 root volume, encrypted, auto-assigned public IP, **no Elastic IP** | In plan | Plan JSON: `volume_type = gp3`, `encrypted = true`, 20 GB; no `aws_eip` in the plan |
| IMDSv2 only (hop limit 1) | In plan | Plan JSON: `http_tokens = required` |
| HTTPS by Caddy, HSTS, port 80 only redirects | In plan | `infra/user_data.sh.tftpl` (Caddyfile); Caddy binary checked against its published SHA-512 before install |
| Private S3: Block Public Access (all four), owner-enforced, SSE-S3, TLS-only bucket policy | In plan | `aws_s3_bucket_public_access_block`, `aws_s3_bucket_ownership_controls`, `aws_s3_bucket_server_side_encryption_configuration`, `aws_s3_bucket_policy.tls_only` |
| Generated outputs expire after 30 days; failed multipart uploads cleaned after 1 day | In plan | `aws_s3_bucket_lifecycle_configuration` |
| **Free S3 gateway endpoint** | In plan | `aws_vpc_endpoint.s3` (Gateway type, route table attached) |
| Downloads by **pre-signed URL** (5 minutes, attachment) | Verified (code) / Pending deploy | `backend/tathya/storage.py`; test `test_outputs_go_to_private_s3_and_download_by_presigned_link` |
| Secrets in **Parameter Store SecureString**, never in Terraform state | In plan | `aws_ssm_parameter.jwt` with `value_wo` from an `ephemeral "random_password"` |
| Instance role with **least privilege** | In plan | `data.aws_iam_policy_document.app`: bundle read, outputs read and write, `/tathya/prod/*` parameters, KMS decrypt only via SSM, its own log group |
| **Session Manager; port 22 closed** | In plan | Security group ingress is 443 and 80 only; `AmazonSSMManagedInstanceCore` attached |
| The VPC's default security group allows nothing | In plan | `aws_default_security_group.default` with no rules |
| **CloudWatch logs, 7-day retention** | In plan | `aws_cloudwatch_log_group.app`, `retention_in_days = 7` |
| Tags **Owner** and **Project=tathya** on everything taggable | In plan | Plan JSON: 18 of 18 taggable resources carry both; root volume via `volume_tags` |
| No NAT gateway, load balancer, EKS, SageMaker or OpenSearch | In plan | None of these resource types appear in the plan (26 resources, listed in `evidence.md`) |
| `terraform destroy` leaves nothing billable | Pending deploy | Bucket has `force_destroy`; the log group is managed (destroyed with the stack); the instance depends on it. To be confirmed after the first apply with Tag Editor search `Project=tathya` |
| Deployed HTTPS URL loads in under 3 s warm | Pending deploy | |

## Application

| Control | Status | Evidence |
|---|---|---|
| Sign-in with JWT; roles enforced **in the API**, not only the UI | Verified | `evidence.md`: analyst calling `/api/approve` gets 403; screenshot 01 |
| Maker-checker: the person who made a change cannot approve it | Verified | `test_maker_checker_enforced_in_the_api` |
| Auditor is read-only | Verified | Screenshot 03 (actions disabled, "auditor is read-only here") |
| Login rate limits (20 per 5 min per IP; 5 failures per 15 min per user) | Verified | Screenshot 04 ("too many attempts"); limits in `backend/tathya/api/app.py` |
| Upload validation: PDF signature, 64 MB, 1,200 pages, 6 uploads per 10 min | Verified | `evidence.md`: text renamed `.pdf` gets 415; screenshot 02 |
| Safe errors: no stack traces or paths; malformed IDs rejected | Verified | `evidence.md`: 401, 422 and 404 responses |
| Security headers (CSP, `frame-ancestors 'none'`, nosniff, no-referrer) | Verified (local) / Pending deploy | `evidence.md` header capture |
| Public health and status pages carry no run or user data | Verified | `test_health_is_public_and_carries_no_run_data`; screenshot 05 |
| Hash-chained audit log; chain verified on every health check | Verified | `/health` check `audit_chain`; Audit & History page, "hash chain verified" |
| Prompt injection: tripwire plus containment | Verified | `eval/report.md`: 0/315 injected values landed; tripwire 29/30 on held-out v2 |
| Only Public documents go to an external model; hosted demo has the model path off | Verified (config) | `TATHYA_LLM_PROVIDER=none` in `infra/user_data.sh.tftpl` |
| Dependency and secret scans clean | Verified | `scans.md` (pip-audit, npm audit, gitleaks over 72 commits) |

## IaC scan (Checkov 3.4.14 on `infra/`, 2026-12-13): 73 passed, 14 failed, accepted for the prototype

Four findings were fixed before this run: a default security group that allows nothing, aborting incomplete uploads, EBS-optimised, and descriptions on every security-group rule. The 14 that remain are deliberate:

| Check | Why it is accepted here |
|---|---|
| CKV_AWS_88, CKV_AWS_130: instance and subnet have a public IP | Required by the brief (attached public IP, no load balancer or NAT) |
| CKV_AWS_260: port 80 open to the internet | Only the HTTPS certificate challenge and a redirect to 443 |
| CKV_AWS_337, CKV_AWS_158, CKV_AWS_145: AWS-managed keys instead of a customer-managed KMS key | A customer-managed key is a monthly charge and adds little for public data and a demo secret; use one in AU's account |
| CKV_AWS_338: logs kept 7 days, not 1 year | 7 days is the requirement for the prototype |
| CKV_AWS_126: no detailed monitoring | Extra cost; basic monitoring plus logs is enough for a demo |
| CKV_AWS_18, CKV_AWS_21, CKV_AWS_144, CKV2_AWS_62: no S3 access logs, versioning, replication or event notifications | The bucket holds deploy bundles and short-lived outputs from public filings; the audit trail lives in the hash-chained log |
| CKV2_AWS_11: no VPC flow logs | Extra cost; add in AU's account |
| CKV_AWS_394: availability-zone data source not pinned to zone IDs | The stack uses only the first standard zone; the filter excludes Local and Wavelength zones |

## Open

- Live checks on AWS (marked Pending deploy above), plus a DAST baseline (OWASP ZAP) against the deployed URL.
- Screenshots of the AWS console (bucket Block Public Access, Parameter Store, log retention, security group) after the first apply.
- Semgrep was not re-run on this machine; the last SAST run is from 2026-12-09.
