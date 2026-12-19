# Video changes since the first submission video

<!-- TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya -->

The first video (youtu.be/M-j5u20_Upk) was recorded before the 14 December session with the AU Treasury team. This
note lists what in it is now out of date and what to add, scene by scene, so the next recording matches the product.
Every figure to show comes from a run or an eval file; do not read numbers from this note.

## Must change (the old video now says something untrue)

| Scene in the old video | What it shows or says | Change to |
|---|---|---|
| Hosting, title card, end card | `tathya-red.vercel.app` | The AWS deployment in Mumbai: the URL on the deck's title slide (`/status` shows the environment "AWS ap-south-1") |
| Evidence workspace, narration | "only Public documents ever reach the external model" | "No external model is called. The fine-tuned model runs on the same host; Restricted documents never reach it." (DECISIONS 46) |
| Any mention of Gemini | Gemini as the second-opinion extractor | Qwen2.5-7B fine-tuned for AU (QLoRA), served locally with `make serve-local` |
| Price band | Any figure computed at the lower band | Upper band first everywhere (workstream 4): show the Calculations tab with the band label |
| Policy tab, narration | "10 tiles", "all ten policy tests" | 14 checks today: the bank's 10 rules plus 4 RBI rules (SFB capital-market exposure caps, BR Act s.19(2)). Say "all fourteen policy checks run" |

## Add (new since the first video)

1. **Ask TATHYA (about 15 s).** Open the drawer from the top bar; ask "What is the upper price band?"; the answer cites its record and the citation opens the Evidence screen. Then ask "Add up revenue for all three years" to show a refusal ("Ask TATHYA does not calculate…"). Record this with `make serve-local` running; on the hosted demo the drawer says the model is off.
2. **Time to IC-ready and the pipeline (about 10 s).** Home: the pipeline board. Overview: the deal clock with machine time and active review time.
3. **Batch upload (about 5 s).** Analyse a new RHP: select two files; one runs, one queues.
4. **The fine-tuned model (about 10 s, deck or overlay).** The slide "Fine-tuned for AU, measured on deals it never saw": base vs fine-tuned on held-out deals, and "0 model values auto-verified".
5. **Microsoft 365 Copilot (optional, about 5 s).** The package in `m365/` (manifest, plugin, OpenAPI) validated against Microsoft's schemas. It is not installed in a tenant, so show the files and the validation result, never a Teams screen.

## Keep

Ingestion, conflicts, calculations, policy (BLOCKED when unsure), the IC note, maker-checker approval and the audit chain
are unchanged in behaviour. Re-record them only if the screens changed visibly.

## Before recording

- Run `make eval` and rebuild the deck, so the scorecard numbers in the video match `eval/metrics.json`.
- Use the demo accounts only (fictional names, public and SYNTHETIC data). No personal screens, phone notifications or browser tabs in frame.
