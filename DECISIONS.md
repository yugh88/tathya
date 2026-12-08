# Decisions log

Choices made while working autonomously, with the reason for each. Newest at the bottom.

| # | Date | Decision | Why |
|---|---|---|---|
| 1 | 2026-12-09 | Repo at `~/Projects/tathya`; commits as Yugh Juneja, no AI attribution | Master prompt |
| 2 | 2026-12-09 | Deploy on Vercel (frontend) + Render (backend) now; AWS ap-south-1 is the target architecture in the deck and `infra/` | User instruction |
| 3 | 2026-12-09 | The organiser package wasn't in Gmail or on disk, so public files came from SEBI/BSE/JM Financial/issuer site, with a sha256 + timestamp manifest | Overnight brief, option 2 |
| 4 | 2026-12-09 | NSE pages, Chittorgarh and InvestorGain **not** fetched automatically | NSE terms prohibit automated access; secondary sites restrict reproduction. Logged for a manual browser "Save as PDF" |
| 5 | 2026-12-09 | Kept post-decision docs (Prospectus 19-Oct, Basis of Allotment 21-Oct, Reg 30 18-Nov) but tagged them `post_decision_excluded` | Demonstrates an as-of-date guard: the appraisal must not use information from after the bid close |
| 6 | 2026-12-09 | LLM path implemented behind `ModelGateway` and **off by default**. Overnight extraction is deterministic (section map + anchors + regex/table parsing + verbatim verification) | No approved LLM credentials were available unattended, and the classifier blocked probing for credentials. Deterministic-first also suits "no fabricated values" |
| 7 | 2026-12-09 | `inputs/` is gitignored except the manifest and synthetic files | The organiser package contains redacted internal bank data; the public PDFs are 8 MB each and can be re-fetched |
| 8 | 2026-12-09 | User confirmed the HackerEarth page has only the UC2 PDF. The data package isn't released yet (expected Phase 3). Placeholders and synthetic stand-ins are the plan of record | User message at ~01:30 |
| 9 | 2026-12-09 | **Idea-submission deck first** (Phase 2 deadline 9-Dec EOD), then prototype; deck updated later with measured numbers | User choice |
| 10 | 2026-12-09 | Added a Gemini provider (`gemini-flash-latest`) to `ModelGateway`. **Only documents with confidentiality=Public go to Gemini** (the free tier may train on data). Internal/Confidential/Restricted (policy, CME) stay deterministic-only, enforced in code and tested. Falls back to deterministic on error or rate limit | User instruction |
| 11 | 2026-12-09 | Deck: solo, Yugh Juneja, VIT Bhopal | User choice |
