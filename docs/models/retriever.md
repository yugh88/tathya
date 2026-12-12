# Model card: page retriever embedder (`models/bge-small-tathya`)

| | |
|---|---|
| Task | Rank the pages of an RHP for a field ("which page holds the Restated P&L / Basis for Offer Price / shareholding of the promoter group?"). The ranked pages are what the model gap fill is shown. The embedder never produces a value. |
| Base model | `BAAI/bge-small-en-v1.5` (MIT licence), 33M parameters, 384-d. |
| Fine-tuning | `scripts/train_retriever.py`, Apple MPS (training only), 2 epochs, MultipleNegativesRankingLoss on (field query, gold page, BM25 hard negative) triplets; max 384 tokens, batch 8, seed 20261212. |
| Training data | `var/train/retrieval_dev.json` (`python -m tathya.eval.retrieval_export`): 847 labelled fields on the 12 **DEV** RHPs, with page text from the public filings. Held-out RHPs are never exported. |
| Deployed form | int8 ONNX, per-channel weights, 32.5 MB (`scripts/export_onnx.py`); loaded by `tathya.locate.embed.OnnxEmbedder` with onnxruntime + tokenizers only (no torch). CPU-only, 2 threads, so it runs on t4g/t3.small. Parity with the PyTorch model on 60 real dev pages: cosine ≥ 0.9926 (mean 0.9962). |
| Distribution | Not in git. Published as the GitHub Release asset `retriever-bge-small-tathya-v1/model.onnx`; the API downloads it at startup in the background (`tathya.locate.embed.ensure_model`) and uses it only if its sha256 equals `card.json`'s. `TATHYA_RETRIEVER_URL` points it at another https copy (the private S3 bucket on AWS). On any failure the log says `retriever: FALLING BACK TO BM25 ONLY: <reason>` and the status shows `bm25 (<reason>)`. |
| Used by | `extract/llm.py` page locator, fused with BM25 by reciprocal-rank fusion inside each section tier. Switch: `config/tathya.yaml` → `retrieval.embedder` (`none` = BM25 only). With no `model.onnx` the locator falls back to BM25. |
| Not used by | The rule extractor, and the ranker's retrieval features (the ranker was trained on BM25 ranks). |

## Measured: 3-fold cross-validation by RHP on dev (`eval/retrieval_finetune.json`)

A model is never scored on an RHP it was trained on. Recall@k is the share of fields whose gold page is among the top k pages, pooled over 847 fields.

| retriever | recall@1 | recall@3 | recall@5 |
|---|---|---|---|
| BM25 (previous default) | 0.740 | 0.939 | 0.956 |
| BM25 + bge-small base | 0.738 | 0.916 | 0.962 |
| **BM25 + bge-small fine-tuned (kept)** | **0.824** | **0.955** | **0.968** |
| BM25 top-10 → MiniLM-L6 cross-encoder base | 0.726 | 0.933 | 0.961 |
| BM25 top-10 → MiniLM-L6 cross-encoder fine-tuned | 0.777 | 0.946 | 0.960 |

Recall@3 per fold:

| fold | BM25 | fine-tuned bge | fine-tuned cross-encoder |
|---|---|---|---|
| svatantra, crystal, monomark, travelstack | 0.956 | 0.963 | 0.952 |
| socialworth, gvf, foodlink, veritas | 0.917 | 0.939 | 0.943 |
| tonbo, sillverton, encube, mahanadi | 0.939 | 0.960 | 0.942 |

**Kept rule:** keep a model only if it beats BM25 recall@3 in cross-validation. The fine-tuned bge-small beat BM25 in every fold, so it is kept. The cross-encoder also beats BM25, but by less, and it costs a model call per candidate page, so it is not kept. The base bge-small was worse than BM25 at @3.

The shipped model is trained on all 12 dev RHPs. Scored on those same RHPs it reaches 0.845 / 0.966 / 0.979 (`eval/retrieval.json`). That figure is **in-sample** and only checks the export; the cross-validated row above is the honest estimate.

## Cost

- Retrieval for all 847 dev fields with the embedder: 317 s CPU across 12 RHPs, about 26 s per RHP, versus about 1 s for BM25 alone (`eval/retrieval.json`; Apple-silicon laptop CPU, 2 threads, not a t4g).
- In the pipeline only the gap fill locates pages: all five field families on one RHP (gvf) took 12.9 s CPU, measured the same way.
- t4g.small timing has not been measured; expect it to be slower.

## Limitations

- Trained on 12 RHPs; the drafting styles of SME and scanned filings are under-represented (1 scanned dev RHP, excluded from retrieval scoring because retrieval reads the text layer).
- The gain is mostly at top-1 (+8.4 points), which matters because the gap fill shows the model only the top 2 pages. At top-5 the gain is 1.2 points.
