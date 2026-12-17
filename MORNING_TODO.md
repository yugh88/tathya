# Do these first (in order)

1. **Submit the idea deck on HackerEarth before 9 Dec EOD.**
   Files: `deck/TATHYA_UC2_Deck.pptx` (speaker notes inside) and `deck/TATHYA_UC2_Deck.pdf`.
   12 slides (no cap on the HackerEarth form; it takes one .pdf/.pptx up to 50 MB). Hard-question answers and sources are in the speaker notes and slide footers.
   Form fields: Title, Description, Theme ("AI-Powered IPO Note and Investment Working Automation"), Presentation.
2. Open the deck in PowerPoint and look at slide 1. The Devanagari "तथ्य" uses Nirmala UI; if your machine lacks it, any Devanagari font works.
3. **Revoke the old Gemini API key** (it was pasted in chat) and delete it from `.env`. The product no longer reads it: no external model API is called (DECISIONS 46).
4. Team: Legit. Yugh Juneja (lead: engine, AI, backend), Hardik Gupta (UI/UX); the deck title slide lists both.
5. When the UC2 data package is released, drop the files into `inputs/` and run `make ingest && make eval`.
   Expected files: the policy extract, the CME summary, the sample Working and IC note, and the NSE pages.
   - The placeholder policy and SYNTHETIC limits are replaced automatically.
   - The deck rebuilds with `cd deck && NODE_PATH=$PWD/node_modules node build.js`; it needs the pptx skill path in `PPTX_SKILL`.
6. **Sign-ins needed (skipped overnight):** Vercel and Render accounts for the free-tier deploy of the prototype. Nothing was deployed.
7. Optional: save the NSE issue pages (price band, lot, subscription) as PDF from your browser into `inputs/public/`. NSE's terms block automated fetching. With these pages, R2/R5 would no longer depend on the post-decision Prospectus.
8. **CI needs a GitHub repository.** The workflow `.github/workflows/ci.yml` runs tests, pip-audit, npm audit, gitleaks and Semgrep, but this repo has no remote yet. If you want it on GitHub, create a **private** repo and tell me; I won't push anywhere without your OK. (`TATHYA_Claude_Code_Master_Prompt.md` stays untracked because it contains your email.)
9. Done: SME RHP (IC Electricals) labelled and run. It's still held-out; tuning rules for SME (₹ lakh, Indian GAAP) would turn it into a dev set.
10. **Gemini free tier allows only 20 requests per model per day**, and that cap is used up for today (it resets about 2 hours after 11:25). The TMC model result (19 → 32/105, 0 wrong verified) therefore comes from a partial run. If you want the full number before submitting, tell me after the reset and I'll rerun it (≈ 15 calls), and the deck rebuilds itself. Enabling billing on the key would lift the cap; that's your call. *(Historical: the external provider was removed on 17 Dec, DECISIONS 46; that partial result stays in the record as it was.)*
