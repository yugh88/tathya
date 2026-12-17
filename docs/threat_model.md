# Threat model (STRIDE)

Scope: the TATHYA prototype (FastAPI reviewer API, Next.js reviewer app, ingestion and extraction pipeline, optional external model) and its AWS target design. **Built** means implemented and tested in this repository. **PoC** means designed for the AWS deployment in AU's account and not yet built.

## Assets

| Asset | Why it matters |
|---|---|
| Source documents (RHP, anchor letter, policy extract, CME summary) | Evidence for every number. Policy and CME are bank-internal |
| Extracted facts, metrics, policy results | Feed the IC decision |
| Reviewer actions and approvals | Accountability: who changed what and why |
| Audit chain | Proof that nothing was silently altered |
| Credentials: JWT secret, model API key | Access to the above |

## Trust boundaries

1. Uploader → ingestion (untrusted files).
2. Document text → model prompt (untrusted text inside a trusted pipeline).
3. Browser → API (authenticated users with different roles).
4. Pipeline → external model provider (data leaves the system).

## STRIDE

| Threat | Example | Controls | Status |
|---|---|---|---|
| **S**poofing | Someone uses a reviewer's session to approve | JWT on every request; argon2 password hashes; the role comes from the server's user table, never from the token (a forged role claim gets 403, tested); the JWT secret comes from the environment or SSM Parameter Store, and production or the public demo refuses to start with a missing, short (<32 characters) or `dev-only-` secret; one previous secret is accepted during rotation; locally a random per-process secret | Built |
| | | Cognito with mandatory TOTP MFA, AU SSO, 15-min idle timeout | PoC |
| **T**ampering | Edit a stored RHP or rewrite an extracted value | Originals stored read-only under their SHA-256 (WORM); corrections are an append-only overlay; hash-chained audit with verify (tampering is detected in tests) | Built |
| | | S3 Object Lock (compliance mode), daily anchor of the chain head | PoC |
| | Prompt injection makes the model change a number | Verbatim quote check against the cited page; model-only values go to review; red team 0/315 attacker values verified (105 attacks × 3 moves) | Built |
| **R**epudiation | "I never approved that" | Every action is recorded with actor, role, time, before/after and a mandatory reason; audit CSV export | Built |
| **I**nformation disclosure | Internal policy or CME limits sent to an external model | Egress guard: only Public, non-synthetic documents reach the model; tested for Internal/Confidential/Restricted | Built |
| | Path traversal to download arbitrary files | Output names are allow-listed; traversal attempt returns 404 (tested) | Built |
| | Error messages leak internals | Validation errors name the field, never echo the input; unhandled errors return "internal error" only (tested) | Built |
| | Data at rest or in transit | SSE-KMS with a customer key, TLS 1.3, VPC endpoints for Bedrock/Textract/S3, data kept in ap-south-1 | PoC |
| **D**enial of service | Zip bomb or a 10,000-page PDF | Upload: PDF only (name and `%PDF-` signature, else 415), 64 MB (413), 1,200 pages (422); encrypted PDFs rejected at quarantine | Built |
| | Request floods, password guessing | Rate limits in the API: login 20 per 5 min per IP and 5 failures per 15 min per username, upload 6 per 10 min per user, model calls 10 per hour per user (429, tested) | Built |
| | | WAF rate limits, autoscaling | PoC |
| **E**levation of privilege | Analyst approves own work; auditor edits | Server-side role checks; maker ≠ checker enforced in the API, so an analyst calling the endpoint directly gets 403, and so does an approver who corrected, resolved or reviewed anything on the run; approval is bound to a version (approving a stale version gets 409); auditor read-only; regenerate blocked for auditors (API tests) | Built |
| | Malicious PDF exploits the parser | JavaScript/Launch/EmbeddedFile rejected at intake | Built |
| | | Parsing in an isolated worker without network egress | PoC |

## LLM-specific (OWASP LLM Top 10)

| Risk | Control | Status |
|---|---|---|
| LLM01 Prompt injection | Document text delimited as untrusted data; system prompt forbids following it; phrase tripwire with de-obfuscation raises a SECURITY exception (held-out v2: 29/30 attacks caught, 1/30 benign lines flagged; 0 of 12,432 real filing pages flagged; still a tripwire, not relied on); values must quote the page verbatim; model-only values reviewed | Built |
| LLM02 Sensitive information disclosure | Public-only egress guard; no secrets in prompts; the key is never logged | Built |
| LLM06 Excessive agency | Model output is data only: it cannot write final values, policy rules, approvals or the audit log | Built |
| LLM09 Overreliance | Every line in the IC note is labelled Extracted / Calculated / Narrative; recommendation fields are human-only; conclusion BLOCKED when uncertain | Built |

## Residual risks (accepted or open)

- **Model gap-fill column errors.** On a wide statement the model could quote the right row but pick the wrong column. The verbatim check passes because the value is in the quote. Mitigation: model-only values are always NEEDS_REVIEW, never auto-verified. Planned: arithmetic cross-checks (total income = revenue + other income, PBT − tax = PAT) per column.
- **Cloud credentials.** The team AWS account is reached only through IAM Identity Center sessions with MFA (8-hour, short-lived CLI credentials); `make aws-check` refuses static keys and any role other than TeamDeveloper (DECISIONS 51). No IAM users or access keys exist to leak.
- **Model provider data use.** Closed: no external model API remains (DECISIONS 46). The model runs on the same host, reached only at a loopback address; a non-loopback URL is refused by the gateway (tested).
- **Deck-builder dependency** (`image-size`, high, DoS on crafted images). Accepted: offline tool on our own images (`docs/security/scans.md`).
- **Hosted demo has open, one-click demo accounts** (`TATHYA_PUBLIC_DEMO=1`, published demo password, no MFA). Accepted because the server holds only public filings and SYNTHETIC limits, its review state is lost on restart, and roles, maker ≠ checker and the audit chain still apply. With the flag unset, production refuses the default password. AU SSO with mandatory MFA replaces it in the PoC.
- **An external API key pasted in chat during early setup.** The product no longer reads it; revoke it and delete it from `.env` (MORNING_TODO).
