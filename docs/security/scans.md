# Security scans

Dependency and secret scans re-run locally on 2026-12-17 against the current code; Semgrep is from 2026-12-09 (not re-run: not installed on this machine now). The same scans run in CI (`.github/workflows/ci.yml`) and fail the build on findings. CI has run on GitHub: the last five runs passed (latest 2026-12-12, commit 8c03dcb). Commits made since then are not pushed, so CI has not run on them.

| Scan | Tool | Scope | Result |
|---|---|---|---|
| Python dependency vulnerabilities | pip-audit 2.10 | `backend/requirements.lock` (82 pinned packages, runtime + dev; +13 for the schema validators of the Copilot package) | No known vulnerabilities (2026-12-17) |
| App dependency vulnerabilities | npm audit | `frontend/` (reviewer app), incl. dev dependencies | 0 vulnerabilities (2026-12-17) |
| Deck-builder dependencies | npm audit | `deck/` (offline build tool, not deployed) | 1 high: `image-size` 1.2.1 (DoS via crafted JXL/HEIF/ICNS images), unchanged on 2026-12-17. **Accepted residual risk, see below** |
| Secrets in git history | gitleaks (redacted) | all 108 commits | No leaks found (2026-12-17) |
| Static analysis (SAST) | Semgrep 1.188 (`p/python`, `p/typescript`, `p/secrets`) | `backend/tathya`, `frontend/app`, `frontend/lib`, `frontend/components`, `scripts` | 0 findings at any severity |
| Software bill of materials | CycloneDX 1.6 | backend lockfile | `docs/security/sbom-backend.cdx.json` (69 components) |
| Prompt injection (OWASP LLM01) | own red team | see `eval/report.md` | 0/315 injected values verified; tripwire 29/30 on held-out v2 |
| Infrastructure as code | `terraform validate`, plan review | `infra/` | Valid; plan reviewed in `docs/security/evidence.md` (tags, IMDSv2, encryption, no port 22). No IaC scanner (tfsec/Checkov) run yet |

## Accepted residual risk

`deck/` depends on `pptxgenjs`, which pins `image-size` 1.x. The fix is in 2.x, and forcing a major-version override could break the deck build. The deck builder runs only on a developer machine, only on our own PNG screenshots, and is never part of the app or the API. A crafted image could at worst hang a local build. Revisit when `pptxgenjs` updates.

## Not yet done (honest)

- DAST (OWASP ZAP baseline) against the deployed URL: the AWS deployment is written but not yet applied. There is no container image (the instance runs systemd services), so an image scan does not apply.
- An IaC scanner (Checkov or tfsec) on `infra/`.
