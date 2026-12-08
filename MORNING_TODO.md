# Do these first (in order)

1. **Submit the idea deck on HackerEarth before 9 Dec EOD.**
   Files: `deck/TATHYA_UC2_Deck.pptx` (speaker notes inside) and `deck/TATHYA_UC2_Deck.pdf`.
   It has 18 main slides plus 3 backup slides (hard questions, sources). If the form caps the slide count, delete slides 19–21 first.
2. Open the deck in PowerPoint and look at slide 1. The Devanagari "तथ्य" uses Nirmala UI; if your machine lacks it, any Devanagari font works.
3. **Rotate the Gemini API key** after the hackathon, since it was pasted in chat. It lives only in `.env` (gitignored, chmod 600).
4. The pending team invite from Sanjay Aski (HackerEarth mail): accept or decline it. You chose Solo, so the deck says Solo.
5. When the UC2 data package is released, drop the files into `inputs/` and run `make ingest && make eval`.
   Expected files: the policy extract, the CME summary, the sample Working and IC note, and the NSE pages.
   - The placeholder policy and SYNTHETIC limits are replaced automatically.
   - The deck rebuilds with `cd deck && NODE_PATH=$PWD/node_modules node build.js`; it needs the pptx skill path in `PPTX_SKILL`.
6. **Sign-ins needed (skipped overnight):** Vercel and Render accounts for the free-tier deploy of the prototype. Nothing was deployed.
7. Optional: save the NSE issue pages (price band, lot, subscription) as PDF from your browser into `inputs/public/`. NSE's terms block automated fetching. With these pages, R2/R5 would no longer depend on the post-decision Prospectus.
