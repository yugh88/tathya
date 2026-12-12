# Model card: candidate ranker (`models/ranker.json`)

| | |
|---|---|
| Task | Decide whether an extracted value is **auto-accepted** (VERIFIED) or sent to **NEEDS REVIEW**. It never changes or creates a value. |
| Model | L2 logistic regression (scikit-learn), stored as plain JSON coefficients. Inference is a dot product: CPU-only, microseconds per value. |
| Features | 24, none of which look at the value itself: citation verified, consistency checks passed/failed, extractor, a second extractor agreed or disagreed, cited page inside the SEBI section the field belongs to, retrieval rank of the cited page (top-1, top-3), per-period field, RHP vs other document, field group. List: `FEATURES` in `backend/tathya/rank/ranker.py`. |
| Training data | Every stored engine run on the 12 **DEV** RHPs (all engine versions, plus the frozen first runs in `eval/generalisation/first_runs/`), de-duplicated per candidate and labelled with the dev gold. 918 candidates, 31 wrong. Held-out RHPs are refused in code (`splits.assert_dev_all`). |
| Threshold | The lowest score at which leave-one-deal-out (out-of-fold) precision is ≥ 99%. |
| Retrain | `cd backend && .venv/bin/python -m tathya.rank.ranker train` |

## Measured (dev, leave-one-deal-out; `eval/ranker_compare.json`, `models/ranker.json`)

| model | ROC AUC | precision of auto-accepted | share auto-accepted |
|---|---|---|---|
| no ranker (accept every verified value) | n/a | 96.6% (887/918) | 100% |
| **logistic (kept)** | 0.570 | 99.3% | 32.5% |
| LightGBM, CPU (200 trees, 8 leaves) | 0.551 | 99.0% | 22.3% |

LightGBM was tried as the prompt asked. It would replace the logistic model only if it auto-accepted more than 5 points more at the same 99% precision. It auto-accepted less, so the simpler model is kept. Run the comparison with `python -m tathya.rank.ranker compare`.

## Limitations

- **Weak separation.** An AUC near 0.57 means the features barely tell right values from wrong ones. The ranker reaches 99% precision only by sending about two thirds of the values to a reviewer. That trade is deliberate: precision first, with human time as the cost.
- **Only 31 wrong examples**, all from the rule extractor. The model-path features (`llm`, `llm_only`) had no training examples and carry weight 0.
- **Bug found by the held-out run, fixed.** As first written, `apply_ranker` could promote a value the engine had sent to review, including model-only values, to VERIFIED. In the held-out run it did so for wrongly scaled Matangi figures. The ranker can now only keep or withdraw the engine's VERIFIED, never grant it (`test_ranker_never_promotes_a_value_the_engine_sent_to_review`).
- **Pooled threshold.** The threshold is chosen on the same out-of-fold scores it is reported on, so dev precision at the threshold is optimistic.
- **Held-out, the target is missed.** On the 7 held-out RHPs (with the fix above and corrected gold, `eval/run_eval_heldout_corrected.json`), auto-verified precision is 97.8% at 20.2% auto-verified recall, against 95.5% / 37.8% without the ranker. It trades recall for precision as designed but does not reach 99% on unseen RHPs.
- Not enabled by default in the pipeline. `eval/run_eval.py --modes ranker` scores it.
