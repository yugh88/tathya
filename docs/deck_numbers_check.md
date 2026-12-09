# Deck numbers check

Generated from `deck/TATHYA_UC2_Deck.pdf` against `eval/metrics.json`, `var/runs/latest.json` and `eval/timing_study.json`. Re-run after every rebuild.

| Number | Expected (computed from source) | Source | Found on PDF page(s) | Result |
|---|---|---|---|---|
| Extraction accuracy | `99.2%` | extraction.accuracy | 1, 4 | ✓ |
| Gold fields correct | `128/129` | extraction.correct / n | 1, 6 | ✓ |
| Critical fields | `61/61` | extraction.critical_* | 4 | ✓ |
| Calculations exact | `47/47` | numeric.correct / n | 1, 3, 4, 6, 13 | ✓ |
| Issuer-printed match | `10/10` | numeric.certified_* | 1, 4, 6 | ✓ |
| Excel formulas | `75/75` | numeric.excel | 1, 4 | ✓ |
| Quotes verified | `201/201` | traceability.verbatim_verified / facts | 3, 6 | ✓ |
| Material facts cited | `124/124` | traceability.material_* | 6 | ✓ |
| Policy as expected | `10/10` | policy.correct / evaluated | 1, 4, 6 | ✓ |
| IC note sections | `9/9` | completeness.sections_* | 4, 5, 6 | ✓ |
| IC note items | `101/102` | completeness.items_* | 6 | ✓ |
| RHP pages | `554` | timing.rhp_pages | 2, 3, 4, 10 | ✓ |
| RHP parse time | `6.84 s` | timing.rhp_cold_parse_seconds | 3, 4 | ✓ |
| Pipeline, parse cached (A1 only) | `4.12 s` | timing.pipeline_warm_seconds: full rules-only run, parse cache warm | 3 | ✓ |
| Machine time, first run (slides 3, 12, A1) | `11.0 s` | timing: RHP cold parse 6.84 s + pipeline 4.12 s | 12, 13 | ✓ |
| Manual baseline | `10.3 h` | timing_study.manual + assumed stages | 2, 12 | ✓ |
| Reduction | `91% less` | 1 - (machine + timed review) / manual | 6, 12 | ✓ |
| Hours freed per IPO | `9.4 h` | manual - (machine + review) | 12 | ✓ |
| 50 IPOs | `470 h` | 9.4 h (shown rounded) × 50; unrounded 9.43 × 50 = 472 h | 12 | ✓ (uses the rounded 9.4 h the slide shows) |
| Red-team injections landed | `0/120` | redteam.containment | 11, 13 | ✓ |
| Unseen IPOs wrong | `5 wrong in 420` | generalisation first runs | 9, 13 | ✓ |
| R2 market cap | `₹3,809.26 – ₹4,009.75 cr` (slide 8 card); `₹3,809–4,010 cr` (R2 cell) | run metrics mcap_low / mcap_high | 8 | ✓ |

**22 of 22 headline numbers match their source.**

## Mismatches found and fixed in this revision

- **Machine time.** The deck said 10.8 s. That came from `productivity.machine_hours_measured`, rounded to 0.003 h. The measured value is cold parse 6.84 s + pipeline 4.12 s = 10.96 s, which the deck now shows as 11.0 s everywhere.
- **R2 upper market cap.** The revision brief asked for "₹3,809–4,009 cr", but the run value is ₹4,009.75 cr, so the rounded figure is ₹4,010 cr. The deck shows ₹3,809–4,010 cr.
- **Manual baseline.** Slide 2 rounded it to "~10 h". It now shows ~10.3 h, matching slide 12.

- **Timing labels.** The deck used both 4.12 s ("end-to-end") and 11.0 s. They measure different things: 4.12 s is the pipeline with the parse cached, and 11.0 s is a first run including the cold parse. Slides 3 and 12 and A1 now show 11.0 s labelled "first run". 4.12 s appears only inside A1's breakdown.

## Known limits of the numbers

- **Assumed stages.** The 10.3 h baseline, the 91% reduction and the 9.4 h freed include four stages that are assumed (marked * on slide 12). Only the field search and the review were stopwatch-timed.
- **Token cost.** Model token cost per IPO is not measured, because the scored run used no model, so the deck omits it.

## Text below 12 pt (body) / 10 pt (footnotes)

Slides 4–6 (revision item 4) are at 12 pt or more. Smaller text remains on these slides, mostly table cells, captions, diagram labels and status pills:

- Slide 1: 10 pt ×1, 11 pt ×2, 11.5 pt ×15
- Slide 2: 9 pt ×2, 10 pt ×1, 10.5 pt ×6, 11.5 pt ×16
- Slide 3: 10 pt ×1, 10.5 pt ×14, 11 pt ×48
- Slide 4: 10 pt ×1
- Slide 5: 10 pt ×1, 11 pt ×2
- Slide 6: 10 pt ×1
- Slide 7: 10 pt ×1, 11 pt ×6
- Slide 8: 9.5 pt ×20, 10 pt ×39, 10.5 pt ×32
- Slide 9: 10 pt ×41, 11 pt ×12
- Slide 10: 8 pt ×36, 9 pt ×4, 10 pt ×37, 10.5 pt ×18, 11.5 pt ×18
- Slide 11: 9.5 pt ×24, 10 pt ×51, 11 pt ×2
- Slide 12: 9.5 pt ×6, 10 pt ×10, 10.5 pt ×61, 11 pt ×12
- Slide 13: 10 pt ×1, 10.5 pt ×2
