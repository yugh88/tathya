# Data protection note (DPIA screening)

<!-- TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya -->

A screening note for AU's Data Protection Officer, written for the prototype. It is not legal advice. The legal
framework named is India's Digital Personal Data Protection Act, 2023 (DPDP Act) and RBI's outsourcing and IT
directions. Whether a full DPIA is required, and which rules apply, is the DPO's call.

## What personal data TATHYA handles

| Data | Source | Personal data? | Where it goes |
|---|---|---|---|
| RHP, prospectus, exchange notices, anchor letters | public filings (SEBI, BSE, NSE, issuer) | yes: names of promoters, directors, KMP, selling shareholders, anchor investors, as published | stored on the TATHYA host; extracted facts cite the page |
| Board investment policy extract, CME exposure summary | AU internal | normally no personal data (limits and exposures) | **Restricted**: masked for roles outside `TATHYA_RESTRICTED_ROLES`, never given to any model |
| Reviewer accounts and actions | TATHYA | yes: user id, name, role, timestamps, reasons typed | review log and hash-chained audit log on the TATHYA host |
| Ask TATHYA questions | users | possibly (free text) | audit log; the local model on the same host |
| Prototype limits and proposals | SYNTHETIC | no | labelled SYNTHETIC on every screen and output |

The prototype uses public filings and SYNTHETIC limits only. No AU customer data is processed.

## Controls that matter for privacy

- **No external model.** The only model runs on the same host, reached at a loopback address; the gateway refuses any other URL (DECISIONS 46). No document text leaves the host for a model.
- **Data stays in India.** The AWS deployment is Mumbai (ap-south-1) only, enforced in Terraform and by the team account's guardrails (DECISIONS 51).
- **Least privilege.** Four roles. Restricted documents are masked by role. Copilot and Ask TATHYA receive only the role-masked view (DECISIONS 52, 53).
- **Purpose limitation.** Extraction reads offer documents for the IPO appraisal only. Nothing is profiled about individuals. Anchor investors are classified by institution type, not by person.
- **Integrity and accountability.** Every change is a new version with a reason, and every action and model call is in the hash-chained audit log.
- **Security.** TLS, SSO with MFA in the PoC, rate limits, CSP and upload quarantine (`docs/threat_model.md`, `docs/security/`).

## Open points for the DPO

1. **Retention** of review logs, audit logs and Ask questions. Today they are kept indefinitely; the audit chain needs append-only storage, not deletion. Proposal: keep for the bank's investment-record retention period, then archive. Needs AU's policy.
2. **Notice to staff** that their review actions and questions are logged with their identity (an employee-monitoring notice).
3. **Free-text fields** (reasons, comments, questions) can contain personal data. Proposal: guidance to staff, and no customer data in them.
4. **Public-filing personal data.** Names published in an RHP are processed for the appraisal only. Is the "publicly made available" exemption in the DPDP Act enough here, or is a lawful-use basis needed? For the DPO.
5. **Microsoft 365 Copilot.** Answers about deals enter AU's M365 tenant under AU's existing Microsoft agreement. They are role-masked, never Restricted. The DPO should confirm this is covered by the bank's Copilot assessment.

## Assumptions

- The DPDP Act's provisions in force at deployment, and RBI's applicable directions, are checked by AU's legal and compliance teams. This note has not been reviewed by a lawyer.
