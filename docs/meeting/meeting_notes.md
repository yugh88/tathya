# Meeting notes: AU Treasury Q&A with participants (14 Dec 2026)

From `transcript_full.md` (local transcription; speakers inferred from the dialogue). Each item has its timestamp and a
short verbatim quote. **MUST** = a stated requirement or constraint; **PREFERRED** = a stated preference or what
"is welcome"; **INFO** = context. Words in [brackets] are mine. "Cloud" in model answers may be "Claude" (see the
transcript's note on mishearings).

No deadline, deck page limit, demo length, Q&A format or repository rule was mentioned on the call.

## Process and scope

| Time | Mark | Item | Quote |
|---|---|---|---|
| 01:35 | INFO | Today a case takes about 4–5 hours | "what we do currently it is you know it's taking almost say four to five hours" |
| 04:27 | INFO | An RHP runs to 500–700 pages and is the main source | "It is almost 500 to 700 pages in the length." |
| 05:49 | INFO | Anchor quality matters for judging demand | "the quality of anchor will also become a very important parameter for us to evaluate" |
| 07:36 | MUST | Board-approved investment policy binds every investment | "we have an investment policy which is approved by the board of director" |
| 07:50 | MUST | The policy's limits cannot be exceeded | "there are always guardrails and constraints which has been mentioned in the investment policy and beyond which you cannot go" |
| 08:13 | MUST | RBI compliance is checked too, not only the internal policy | "we also have RBI because we are a bank, we are RBI regulated." |
| 08:27 | INFO | After compliance, the application is sized | "then probably we would like to size our opportunity" |
| 09:55 | INFO | Their document describes the process technically | "you might also have access to our document which define all this process technically also." |
| 10:12 | MUST | Accuracy is paramount; work is audited | "accuracy is paramount in all the steps which we are performing because we are subject to audit both internal and statutory and RBI audit" |
| 10:28 | MUST | No errors | "We should not have any error in what we are doing." |
| 10:44 | INFO | Volume: 200–300 evaluated a year, about 200 notes | "virtually 200 nodes [notes] we are preparing on a yearly basis" |
| 11:12 | MUST | One template that fits any company | "the idea is to create a template which can fit into, say, any company." |
| 11:19 | MUST | Both large (mainboard) and SME issuers | "One is a large company which is raising money, and there are also tiny companies, we call it SME companies." |
| 11:47 | PREFERRED | Target time: half an hour or 15–20 minutes | "can we conduct this process into say half an hour or 15, 20 minutes kind of process" |
| 11:56 | PREFERRED | Aims: efficiency, accuracy, traceability | "improve our efficiency and accuracy and traceability." |

## Where the effort and errors are

| Time | Mark | Item | Quote |
|---|---|---|---|
| 13:11 | INFO | Hardest part: combining external (public) and internal data | "First point is marrying data of external and internal data. That is the most tedious part." |
| 13:50 | INFO | Time sink: keying RHP and policy data into Excel, then compliance and working | "you need to punch lots of data, extracting from say RHP, some data from your internal policies, and then put it into the Excel" |
| 14:10 | INFO | Business and financial evaluation is now easier with AI tools | "the business and financial evaluation has now become relatively easy with the help of lots of AI tools." |
| 19:10 | MUST | Conflicts: SEBI and the stock exchanges are the first source | "whenever conflict arise, I think the always first source of data goes to the CP [SEBI] and the stock exchanges" |
| 19:38 | MUST | Aggregator sites (e.g. Chittorgarh) conflict; exchange and SEBI data win | "we always refer to the stock exchange and the savings [SEBI] data, which is 100% accurate." |
| 20:21 | MUST | Evaluate at the upper price band | "whenever we evaluate investment is always on the upper price band." |
| 20:27 | INFO | Exchange data is often at the lower band and must be converted by hand | "it's take manual effort to convert those you know working from lower price band to upper price band" |

## Output content

| Time | Mark | Item | Quote |
|---|---|---|---|
| 15:33 | INFO | The bank does not bid as an anchor (lock-in) | "currently we as a bank do not participate as an anchor because the anchor investor has a lock-in of 30 days and 90 days." |
| 16:33 | INFO | A previous live case was shared as the reference | "a previous case which which we have shared with all of you just to give you some reference." |
| 16:42 | PREFERRED | More quality, not more pages | "Idea is to improve the quality of content rather than just increasing the number of pages." |
| 17:00 | PREFERRED | Add short analytical lines (e.g. on anchor quality) | "If you can add two more lines, which can make my investment case more stronger, this is welcome." |
| 17:07 | PREFERRED | Example: characterise anchors, not just list names | "large top 10 domestic mutual funds are the anchor and then large, globally large top five allocator are also part of anchor." |

## Models, tools and data access

| Time | Mark | Item | Quote |
|---|---|---|---|
| 18:08 | MUST | The bank uses only Microsoft Copilot; "Cloud" [Claude or cloud] not permitted on its network | "as a bank we only use the Microsoft co-pilot and we are not permitted to use Cloud." |
| 18:16 | INFO | Such models can only be used standalone, off the bank network | "it will have to be on the standalone basis and we cannot run on the bank network." |
| 18:28 | PREFERRED | Copilot preferred | "But if it is a copilot, then it is a more preferable." |
| 18:35 | PREFERRED | Copilot or an open-source model (the treasury speaker answered "Yes.") | "we should use a like the only copilot or open source model." |
| 25:36 | PREFERRED | Open-source model over the Gemini API | Participant: "what's preferable to use open source model or Gemini API?" Treasury: "Open source model." |
| 25:47 | INFO | Using Claude Code to build the prototype is allowed | Participant: "I can use Cloud Code to build the prototype right?" Treasury: "Yes, yes you can." |
| 25:55 | INFO | A 7–8B open model is acceptable | Participant: "seven eight billion like model is okay or like more advanced" Treasury: "should be okay should be okay" |
| 27:47 | PREFERRED | For the prototype too, the preference stays Copilot; Claude/Gemini are standalone | "at a bank level, we still work with a co-pilot." … "So I think preference would still be co-pilot." |
| 27:50 | INFO | Why: an extra hand-off layer between PCs makes no sense | "we need to create one more layer for us, first to generate some on other PC and transfer the data" |
| 22:47 | INFO | No public NSE API | "API keys you will not get in the public domain" |
| 22:55 | PREFERRED | Download exchange documents manually for now | "we can download it manually." |
| 23:05 | INFO (unclear) | Scraping: the answers conflict | Participant: "we should scrape the data?" Treasury: "If API is not, then yes." Then Participant: "Is it allowed to scrape data?" Treasury: "No, it's script." [unclear] |
| 24:37 | INFO | Documents on the NSE IPO page can be used | "we can just download and then we can use it. I don't think so there's any constraint here to use this data." |
| 24:49 | PREFERRED | Manual first; exchange APIs later, once the solution works | "initially we do it this way and once we find our solution is perfect then we can go one step backward" |

## Evaluation and logistics

| Time | Mark | Item | Quote |
|---|---|---|---|
| 21:27 | INFO | Prototype round: meet 75–80% of the brief, accurately | "if you can just try and attempt to meet, say 75, 80% of it with accuracy, so that will be great." |
| 21:56 | INFO | AWS deployment not required at this stage | Participant: "Should it be deployed on AWS…?" Treasury: "It's a normal prototype will also work with initial." |
| 28:25 | INFO | Further questions go to the hackathon support team; replies in 1–2 days | "you will get our responses in next one or two days time" (address unclear on the recording) |
