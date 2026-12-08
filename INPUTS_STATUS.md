# Inputs status

_Last updated: 2026-12-09 (overnight run)_

## 1. Gmail search (read-only)

Searched the last 60 days for: "AU Small Finance Bank", "AU Bank", AUreka, Tonbo, "IPO Note", UC2, "input package", dataset, "problem statement", Unstop, HackerEarth.

| Found | Sender | Content | Attachments / links |
|---|---|---|---|
| Shortlisted for AUreka (3-Dec) | support@hackerearth.com | Phase 2 Ideation runs **3–9 Dec 2026**; **idea submission deadline 9 Dec 2026 EOD**; Phase 3 prototype details "will be communicated"; Grand Finale 28–30 Dec, Jaipur | None. Points to the HackerEarth event page (sign-in needed) |
| Phase 2 deadline reminders (7–8 Dec) | support@hackerearth.com | Team of 1–4; submit the idea on the platform | None |
| Team invite (4-Dec) | support@hackerearth.com | **Sanjay Aski invited you to join "Sanjay's Team"**. Still pending; accept or reject on HackerEarth | Sign-in link only |
| Registration mails | support@hackerearth.com | Registration confirmations | None |

**Conclusion:** the organiser input package was **not** emailed. The four PS PDFs in `~/Downloads` came from the HackerEarth event page, so the UC2 data package is almost certainly there too, as a "Resources", "Problem statement" or "Dataset" download. It may only be released to Phase 3 shortlisted teams.

## 2. Public files downloaded (official sources), in `inputs/public/`

Each file is logged in `inputs/public/manifest.json` with URL, sha256, retrieved_at (UTC), source owner, doc date and source-hierarchy rank. To re-create the folder, run `scripts/fetch_public.sh`.

| File | Source | What it is | Use |
|---|---|---|---|
| `tonbo_RHP_2026-10-10_SEBI.pdf` | sebi.gov.in | **RHP dated 10-Oct-2026, 554 pages, digital text** | Primary (rank 1) |
| `tonbo_jmfl_CA86AB52.pdf` | JM Financial (BRLM) | Same RHP, **SHA-256 byte-identical** to the SEBI copy | Integrity check |
| `tonbo_abridged_prospectus_SEBI.pdf` | sebi.gov.in | Abridged prospectus | Secondary |
| `tonbo_anchor_intimation_letter_BSE.pdf` | bseindia.com | **Anchor allocation intimation letter, 14-Oct-2026** (7 pages) | Primary for anchor data |
| `tonbo_bse_notice_20261014-45.pdf` | bseindia.com | BSE notice: 36,48,013 anchor shares at ₹700 | Secondary (exchange) |
| `tonbo_Prospectus_final_issuer.pdf` | tonboimaging.com | Final Prospectus, 19-Oct-2026 | Post-decision; regression reference |
| `tonbo_jmfl_55F3FDCC.pdf` | JM Financial | Basis of Allotment ad (21-Oct-2026) | **Excluded** by the as-of-date guard (it is future data relative to the appraisal) |
| `tonbo_bse_corpfiling_fae1e8ae.pdf` | bseindia.com | Reg 30 MoD-order intimation (18-Nov-2026) | **Excluded** (post-listing) |

## 3. Still missing

| Item | Why it matters | Where to look |
|---|---|---|
| **Investment Policy extract (scanned, 13 pages)** (user checked: the HackerEarth page has only the PS PDF, so the package is not released yet) | Exact clause references for the 7 checks | HackerEarth AUreka event page → UC2 resources. Internal; cannot be found online |
| **Capital Market Exposure summary (30-Sep-2026)** | Real limits, utilisation and headroom | Same |
| **Sample IPO Working (.xlsx), sample IC Note (.docx)** | Target format and answer key | Same |
| **Read Me, Detailed Data Document, Detailed Problem Statement** | Mandatory-field list, assumptions, licensing | Same |
| NSE Issue Information page and post-anchor parameters | Market snapshots | nseindia.com → IPO → Tonbo. **Not fetched**: NSE terms of use prohibit automated access. Open the page in a browser and **Save as PDF** into `inputs/public/` (instructions in MORNING_TODO.md) |
| Price-band ads (Financial Express and Jansatta, 12-Oct-2026, scanned) | OCR test (English and Hindi) | Organiser package. Newspaper e-paper sites need sign-in or subscription, so not fetched |
| Rating rationale | Policy check #1 | Organiser package ("use subject to licensing"). **No public CRISIL/ICRA/CARE/India Ratings rationale for Tonbo was found.** Until it arrives, the rule returns MANUAL_REVIEW |
| Chittorgarh / InvestorGain pages | Secondary snapshots | Not fetched automatically (site terms restrict reproduction). The package's "links" can be saved manually |

## 4. Stand-ins used until the real files arrive

All of these are clearly labelled and are swapped out by dropping the real files into `inputs/` and re-running `make ingest && make eval`.

- `policies/ipo_equity_v0_placeholder.yaml`: the 7 checks as worded in the PS, with `clause_ref: "PENDING – policy extract not received"`. Any conclusion is **BLOCKED**.
- `inputs/synthetic/cme_summary_SYNTHETIC.xlsx`: SYNTHETIC limits.
- `templates/`: IPO Working and IC Note templates built from the PS "Required Outputs" table.
- `eval/gold/tonbo.json`: team-labelled from the RHP. **Not the organiser answer key.**
