# Security scans

Dependency and secret scans re-run locally on 2026-12-17 against the current code; Semgrep is from 2026-12-09 (not re-run: not installed on this machine now). The same scans run in CI (`.github/workflows/ci.yml`) and fail the build on findings. CI has run on GitHub: the last five runs passed (latest 2026-12-12, commit 8c03dcb). Commits made since then are not pushed, so CI has not run on them.

| Scan | Tool | Scope | Result |
|---|---|---|---|
| Python dependency vulnerabilities | pip-audit 2.10 | `backend/requirements.lock` (82 pinned packages, runtime + dev; +13 for the schema validators of the Copilot package) | No known vulnerabilities (2026-12-17) |
| App dependency vulnerabilities | npm audit | `frontend/` (reviewer app), incl. dev dependencies | 0 vulnerabilities (2026-12-17) |
| Deck-builder dependencies | npm audit | `deck/` (offline build tool, not deployed) | 1 high: `image-size` 1.2.1 (DoS via crafted JXL/HEIF/ICNS images), unchanged on 2026-12-17. **Accepted residual risk, see below** |
| Secrets in git history | gitleaks (redacted) | all 108 commits | No leaks found (2026-12-17) |
| Static analysis (SAST) | Semgrep 1.190 (`p/python`, `p/typescript`, `p/secrets`) | `backend/tathya`, `frontend/app`, `frontend/lib`, `frontend/components`, `scripts`, `finetune/*.py`, `m365/build.py` (133 files) | 0 findings at any severity (2026-12-19) |
| Software bill of materials | CycloneDX 1.6 | backend lockfile | `docs/security/sbom-backend.cdx.json` (69 components) |
| Prompt injection (OWASP LLM01) | own red team | see `eval/report.md` | 0/315 injected values verified; tripwire 29/30 on held-out v2 |
| Infrastructure as code | `terraform validate`, `terraform test` (7 guard tests), plan review | `infra/` | Valid; 7/7 tests pass; plan reviewed in `docs/security/evidence.md` (tags, IMDSv2, encryption, no port 22) |
| IaC, secrets, lockfiles | Trivy 0.77 `fs` (misconfig, secret, vuln) | repo, excluding dependency folders, models, filings and `var/` | 7 IaC finding types, triaged below: outbound narrowed to TCP 80/443 (still flagged, as any 0.0.0.0/0 destination is), the rest accepted. Secret: a Vercel CLI token in `frontend/.env.local`, git-ignored and never committed (gitleaks agrees). Vulnerabilities: only the deck's `image-size` (above). Vulnerability database of 2026-12-19 (fetched with curl and checked against its OCI digest, because Trivy's own download hung) |
| DAST, passive baseline | OWASP ZAP 2.17.1 (Automation Framework: spider 2 min, passive scan; no active attacks) | the live AWS demo (our own deployment, ap-south-1) | 0 High; 2 Medium: CSP allows `'unsafe-inline'` in `script-src` and `style-src` (accepted, below); 1 informational (cache-control). Spider found 39 URLs, 15 endpoints: most of the app is behind sign-in, so this covers the public shell and unauthenticated API answers. Report: `docs/security/zap-baseline-2026-12-19.md` (2026-12-19) |

## Accepted residual risk

`deck/` depends on `pptxgenjs`, which pins `image-size` 1.x. The fix is in 2.x, and forcing a major-version override could break the deck build. The deck builder runs only on a developer machine, only on our own PNG screenshots, and is never part of the app or the API. A crafted image could at worst hang a local build. Revisit when `pptxgenjs` updates.

### Trivy IaC findings (2026-12-19)

| Finding | Severity | Decision |
|---|---|---|
| AWS-0104 unrestricted egress | CRITICAL | **Narrowed, still flagged**: was all protocols and ports; now TCP 443 (AWS endpoints, Let's Encrypt, registries) and TCP 80 (Ubuntu mirrors) only. Trivy flags any 0.0.0.0/0 destination; a destination allow-list needs VPC endpoints or an egress proxy, listed for the PoC |
| AWS-0164 public IP on launch | HIGH | Accepted for the demo: the single host serves HTTPS itself; no load balancer or NAT keeps it near USD 0.60/day (assumption). Only 80/443 are open inbound; no SSH. The PoC plan puts the app behind AU's own ingress |
| AWS-0132 S3 without a customer-managed key | HIGH | Accepted: SSE-S3 (AES-256) encrypts every object; the bucket blocks public access and holds deploy bundles and public filings only. AU would use its own KMS key |
| AWS-0090 S3 versioning off | MEDIUM | Accepted: the bucket is rebuilt from git on every deploy; nothing in it is the only copy |
| AWS-0178 no VPC flow logs | MEDIUM | Accepted for the demo (cost); listed for the PoC |
| AWS-0089 no S3 access logging | LOW | Accepted (same reason) |
| AWS-0017 log group without a customer-managed key | LOW | Accepted: CloudWatch encrypts log data at rest by default |

### CSP `'unsafe-inline'` (ZAP 10055, Medium)

Next.js inlines its bootstrap scripts, and React writes inline `style` attributes. Removing `'unsafe-inline'` from `script-src` needs a per-request nonce, which forces every page to render dynamically; we did not make that change the day before submission because it could break the hosted app. What limits the risk today: React escapes every value it renders and the app never inserts document text as HTML; `connect-src` allows only the app and its API; `frame-ancestors 'none'`, `base-uri 'self'` and `form-action 'self'` are set. Planned for the PoC: a nonce-based `script-src`.

## Not yet done (honest)

- An authenticated or active ZAP scan, and a pen-test: planned for the PoC. There is no container image (the instance runs systemd services), so an image scan does not apply.
