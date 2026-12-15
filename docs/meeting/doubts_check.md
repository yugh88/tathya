# Doubts check against the 14 Dec meeting

Answers come only from `transcript_full.md` (local transcription; speakers inferred). Timestamps are mm:ss into the
recording. "Cloud" in model answers may be "Claude": the two sound alike, and the recording doesn't settle which.

| # | Question | Status |
|---|---|---|
| a | Microsoft Copilot: UX reference or integration with AU's M365 Copilot? | **PARTLY** |
| b | Gemini banned? Fine-tune a 7–8B open model, on what data? Named model or framework? | **PARTLY** |
| c | Will they provide the UC2 data package? | **NOT ANSWERED** |
| d | Evaluation on Tonbo or an unseen RHP? Official answer key? | **NOT ANSWERED** |
| e | Free hosting (Vercel + Render) acceptable? Local model OK for the demo? | **PARTLY** |
| f | Final round: deadline, deck limit, demo length, Q&A, repo public/private? | **NOT ANSWERED** |
| g | Anything else to do or avoid | **ANSWERED**, except one unclear point on scraping (**PARTLY**) |

## a. Microsoft Copilot: UX reference or integration? **PARTLY**

The bank says it works only with Microsoft Copilot and prefers it, but never says whether that means building on
AU's Microsoft 365 Copilot or just a Copilot-style assistant. The reason given (no extra hand-off between PCs)
points towards something that runs inside the bank's Copilot environment rather than a look-alike. That is an
inference, not a statement.

- 18:08: "as a bank we only use the Microsoft co-pilot and we are not permitted to use Cloud."
- 18:28: "But if it is a copilot, then it is a more preferable."
- 27:47 – 28:05: "at a bank level, we still work with a co-pilot." … "So I think preference would still be co-pilot."
- 27:59: "we need to create one more layer for us, first to generate some on other PC and transfer the data" … "That doesn't make sense."

## b. Model rules. **PARTLY**

- **Gemini banned outright?** Not in those words. Open-source is preferred over the Gemini API, and Claude/Gemini are
  "standalone" to the bank. Something (heard as "Cloud", possibly Claude) is "not permitted" on the bank network.
  - 25:36 → 25:43: Participant: "what's preferable to use open source model or Gemini API?" Treasury: "Open source model."
  - 27:50: "cloud and Gemini is still a standalone solution for us"
  - 18:16: "it will have to be on the standalone basis and we cannot run on the bank network."
- **Must we fine-tune a 7–8B model, and on what data?** NOT ANSWERED. Only the size was confirmed, and nothing was
  said about fine-tuning or training data.
  - 25:55 → 26:01: "seven eight billion like model is okay or like more advanced" → "should be okay should be okay"
- **Named model or framework?** Only Microsoft Copilot; no open-source model or framework was named.
  - 18:35: Participant: "we should use a like the only copilot or open source model." Treasury: "Yes."
- **Building with Claude Code** (not asked, but answered): allowed. 25:47 → 25:51: "I can use Cloud Code to build the prototype right?" → "Yes, yes you can."

## c. UC2 data package (policy extract, CME summary, sample Working & IC note). **NOT ANSWERED**

Nobody mentioned a policy extract, CME summary or data package. The two related remarks refer to material already
shared, and don't say whether anything more is coming:
- 16:33: "a previous case which which we have shared with all of you just to give you some reference."
- 09:55: "you might also have access to our document which define all this process technically also."

## d. Evaluation set and answer key. **NOT ANSWERED**

Nothing about which RHP is used to judge, or an official answer key. Related remarks only:
- 11:12: "the idea is to create a template which can fit into, say, any company."
- 11:19: "One is a large company which is raising money, and there are also tiny companies, we call it SME companies."
- 21:27: "if you can just try and attempt to meet, say 75, 80% of it with accuracy, so that will be great."

## e. Hosting and running the model. **PARTLY**

- **Free hosting (Vercel + Render)?** Not asked as such. AWS is not required at this stage, which suggests a simple
  hosted prototype is fine, but no platform was named.
  - 21:48 → 21:56: "Should it be deployed on AWS or is that fine to just have it as a normal prototype?" → "It's a normal prototype will also work with initial."
- **Local model for the demo?** Not asked directly. An open-source model is preferred and 7–8B "should be okay", but
  whether running it on a laptop during the demo is acceptable was not discussed (see b).

## f. Final-round format. **NOT ANSWERED**

No deadline, deck page limit, demo length, live Q&A format or repo visibility rule was mentioned. The only process
detail: further questions go to the hackathon support team, with replies "in next one or two days time" (28:25–28:48).

## g. Anything else they asked teams to do or avoid. **ANSWERED** (one point unclear)

- **Accuracy and audit:** "accuracy is paramount in all the steps which we are performing because we are subject to
  audit both internal and statutory and RBI audit" (10:12); "We should not have any error in what we are doing." (10:28)
- **Compliance:** the board-approved investment policy ("beyond which you cannot go", 07:50) and RBI guidelines (08:13).
- **Source hierarchy:** SEBI and the stock exchanges first; aggregator sites second (19:10, 19:38).
- **Upper price band:** "whenever we evaluate investment is always on the upper price band." (20:21)
- **Quality over length:** "Idea is to improve the quality of content rather than just increasing the number of pages." (16:42)
  Add analytical lines, e.g. anchor quality (17:00, 17:07).
- **Mainboard and SME:** one template for any company (11:12, 11:19).
- **Speed:** "half an hour or 15, 20 minutes" against 4–5 hours today (11:47, 01:35).
- **Data access:** download exchange documents manually for now; APIs later (22:55, 24:49).
- **Unclear (PARTLY): scraping.** 23:05 → 23:09: "we should scrape the data?" → "If API is not, then yes." Then
  23:16 → 23:19: "Is it allowed to scrape data?" → "No, it's script." (unclear on the recording). The speaker then
  showed manual download from the NSE IPO page.

---

## Email draft (only the PARTLY and NOT ANSWERED points)

**To:** the hackathon support address from the official emails (it is unclear on the recording)
**Subject:** AUreka UC2 (IPO note automation): follow-up questions after the 14 Dec session

Dear AUreka team,

Thank you for the session with the AU Treasury team on 14 December. A few points we could not settle from the call:

1. **Copilot.** The bank prefers Microsoft Copilot. Should the solution integrate with AU's Microsoft 365 Copilot (for
   example as a Copilot agent or plug-in), or is Copilot a reference for an assistant built into our own application?
2. **Models.** Open-source models are preferred over the Gemini API. For the prototype and the final demo, may a hosted
   model (Gemini or Claude) still be used on public documents only, or must every model call go to an open-source model?
   If an open-source 7–8B model is used, are teams expected to fine-tune it, and if so on what data? Is there a model
   or framework you would like us to use?
3. **Data package.** Will you share the UC2 inputs: the investment policy extract (clauses and limits), a CME/exposure
   summary, and a sample Investment Working and IC note? Until then we are using clearly labelled synthetic limits.
4. **Evaluation.** Will submissions be judged on the shared case (Tonbo) only, or on unseen RHPs, mainboard and/or SME?
   Is there an official answer key for the extracted fields and calculations?
5. **Hosting and demo.** Is a free hosted prototype (for example Vercel with a Render API) acceptable, and is it fine
   to run an open-source model locally during the demo?
6. **Final round.** Could you confirm the deadline, any deck page limit, the demo length, whether there is live Q&A,
   and whether the repository should be public or private (and who needs access)?
7. **Exchange data.** On the call we heard both "if API is not, then yes" and "no" about scraping. Is automated
   download of public NSE/BSE/SEBI filings acceptable, or should documents be downloaded manually for now?

Thank you,
Yugh Juneja
[team name / registration ID]
