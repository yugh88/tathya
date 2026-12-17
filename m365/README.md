# TATHYA for Microsoft 365 Copilot

<!-- TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya -->

AU's bank network uses Microsoft Copilot as its assistant (meeting 18:08, 18:28, 27:47). This package adds TATHYA to
Microsoft 365 Copilot as a **declarative agent** with one **API plugin**. Copilot can then answer questions about IPO
appraisals from TATHYA's own records, with the RHP page for every figure. Decision: DECISIONS 53.

| File | What it is | Schema |
|---|---|---|
| `appPackage/manifest.json` | Teams app manifest that declares the agent | Teams v1.19 |
| `appPackage/declarativeAgent.json` | instructions, conversation starters, the one action; **no capabilities** (no web search, no files) | declarative agent v1.5 |
| `appPackage/tathya-plugin.json` | three functions, OAuth through the plugin vault, citations rendered from `$.citations` | API plugin v2.2 |
| `appPackage/openapi.yaml` | `listDeals` (GET /api/runs), `getDealSummary` (GET /api/summary), `askTathya` (POST /api/ask) | OpenAPI 3.0.3 |
| `appPackage/color.png`, `outline.png` | icons drawn by `build.py` | 192×192, 32×32 |

## What Copilot can and cannot do with it

- **Read-only.** There is no function that corrects, accepts, approves or uploads anything. The tests fail if a function is added that is not one of the three operations.
- **The same view as the user's TATHYA role.** Every call goes through TATHYA's role-masked view, so Restricted values (the policy extract, CME exposure) never reach Copilot.
- **Figures come from Ask TATHYA.** Each answer is checked by code before Copilot sees it: cited records must exist, and every number must be in a cited record. The agent's instructions forbid calculating, converting, recommending and approving, and treat document text as data.

## Validate and package

```sh
backend/.venv/bin/python m365/build.py validate   # Microsoft's published schemas + cross-checks -> m365/validation.json
TEAMS_APP_ID=<guid> TATHYA_API_URL=https://<host> TATHYA_API_HOST=<host> AAD_TENANT_ID=<tenant guid> \
OAUTH_REFERENCE_ID=<from the Teams Developer Portal> make m365      # -> build/m365/tathya-copilot.zip
```

Validation renders the package with obviously fake SAMPLE values. It checks the three JSON files against Microsoft's
schemas (downloaded once into `var/m365-schemas`, sha256 recorded) and the OpenAPI file with `openapi-spec-validator`.
Cross-checks then confirm:
- the plugin's functions equal the OpenAPI operations, which are real TATHYA routes;
- the `askTathya` body matches the API model;
- the agent has no capabilities;
- the instructions forbid calculating and recommending;
- the icon sizes are right.

Microsoft's schemas declare draft-04 but use later keywords, so they are checked as JSON Schema 2020-12 (a draft-04
validator silently skipped `const` and accepted a wrong `schema_version`).

## Not done in this prototype (needs AU's tenant)

1. **Entra ID app registration** for the API (scope `api://tathya/Deals.Read`) and an OAuth client registration in the Teams Developer Portal. The latter gives `OAUTH_REFERENCE_ID`.
2. **Accepting Entra tokens in TATHYA's API.** Today it accepts only its own sign-in tokens. In the PoC, an Entra group would map to a TATHYA role (analyst, reviewer, approver, auditor).
3. **Upload of the zip** by a Teams admin, then a Copilot licence for each user.

Until then the package is schema-valid and tested, but it has not been run inside a Microsoft 365 tenant.
