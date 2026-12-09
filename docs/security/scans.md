# Security scans

Run locally on 2026-12-09 against the code in this repository. The same scans run in CI (`.github/workflows/ci.yml`) and fail the build on findings. **CI has not run yet: the repository has no GitHub remote.**

| Scan | Tool | Scope | Result |
|---|---|---|---|
| Python dependency vulnerabilities | pip-audit 2.10 | `backend/requirements.lock` (69 pinned packages, runtime + dev) | No known vulnerabilities |
| App dependency vulnerabilities | npm audit | `frontend/` (reviewer app), incl. dev dependencies | 0 vulnerabilities |
| Deck-builder dependencies | npm audit | `deck/` (offline build tool, not deployed) | 1 high: `image-size` 1.2.1 (DoS via crafted JXL/HEIF/ICNS images). **Accepted residual risk, see below** |
| Secrets in git history | gitleaks (redacted) | all 13 commits | No leaks found |
| Static analysis (SAST) | Semgrep 1.188 (`p/python`, `p/typescript`, `p/secrets`) | `backend/tathya`, `frontend/app`, `frontend/lib`, `frontend/components`, `scripts` | 0 findings at any severity |
| Software bill of materials | CycloneDX 1.6 | backend lockfile | `docs/security/sbom-backend.cdx.json` (69 components) |
| Prompt injection (OWASP LLM01) | own red team | see `eval/report.md` | 0/120 injected values verified |

## Accepted residual risk

`deck/` depends on `pptxgenjs`, which pins `image-size` 1.x. The fix is in 2.x, and forcing a major-version override could break the deck build. The deck builder runs only on a developer machine, only on our own PNG screenshots, and is never part of the app or the API. A crafted image could at worst hang a local build. Revisit when `pptxgenjs` updates.

## Not yet done (honest)

- Container image scan (Trivy) and DAST (OWASP ZAP baseline): there is no container image or staging deployment yet. Both are planned for the AWS PoC.
- CI has not executed: the repository needs a GitHub remote first.
