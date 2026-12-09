# Do these first (in order)

1. **Submit the idea deck on HackerEarth before 9 Dec EOD.**
   Files: `deck/TATHYA_UC2_Deck.pptx` (speaker notes inside) and `deck/TATHYA_UC2_Deck.pdf`.
   It has 20 main slides plus 3 backup slides (hard questions, sources). If the form caps the slide count, delete the last 3 slides first.
2. Open the deck in PowerPoint and look at slide 1. The Devanagari "तथ्य" uses Nirmala UI; if your machine lacks it, any Devanagari font works.
3. **Rotate the Gemini API key** after the hackathon, since it was pasted in chat. It lives only in `.env` (gitignored, chmod 600).
4. The pending team invite from Sanjay Aski (HackerEarth mail): accept or decline it. You chose Solo, so the deck says Solo.
5. When the UC2 data package is released, drop the files into `inputs/` and run `make ingest && make eval`.
   Expected files: the policy extract, the CME summary, the sample Working and IC note, and the NSE pages.
   - The placeholder policy and SYNTHETIC limits are replaced automatically.
   - The deck rebuilds with `cd deck && NODE_PATH=$PWD/node_modules node build.js`; it needs the pptx skill path in `PPTX_SKILL`.
6. **Sign-ins needed (skipped overnight):** Vercel and Render accounts for the free-tier deploy of the prototype. Nothing was deployed.
7. Optional: save the NSE issue pages (price band, lot, subscription) as PDF from your browser into `inputs/public/`. NSE's terms block automated fetching. With these pages, R2/R5 would no longer depend on the post-decision Prospectus.
8. **CI needs a GitHub repository.** The workflow `.github/workflows/ci.yml` runs tests, pip-audit, npm audit, gitleaks and Semgrep, but this repo has no remote yet. If you want it on GitHub, create a **private** repo and tell me; I won't push anywhere without your OK. (`TATHYA_Claude_Code_Master_Prompt.md` stays untracked because it contains your email.)
9. Optional, for SME coverage: download one SME IPO's RHP PDF by hand from NSE Emerge or BSE SME and drop it into `deals/<name>/inputs/public/`. Those sites block automated download. I'll label it before running, like the other three.
10. **Gemini free tier allows only 20 requests per model per day**, and that cap is used up for today (it resets about 2 hours after 11:25). The TMC model result (19 → 32/105, 0 wrong verified) therefore comes from a partial run. If you want the full number before submitting, tell me after the reset and I'll rerun it (≈ 15 calls), and the deck rebuilds itself. Enabling billing on the key would lift the cap; that's your call.
