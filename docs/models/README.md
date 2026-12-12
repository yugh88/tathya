# Models in TATHYA

No large language model is trained or fine-tuned. Small models are trained only on **DEV** RHPs, and deployed inference is CPU-only (t4g/t3.small).

| model | role | kept? | card |
|---|---|---|---|
| bge-small-en-v1.5, fine-tuned, int8 ONNX | page retrieval for the model gap fill | **yes**: CV recall@3 0.955 vs BM25 0.939; recall@1 0.824 vs 0.740 | [retriever.md](retriever.md) |
| ms-marco-MiniLM-L-6-v2 cross-encoder, fine-tuned | re-rank the BM25 top 10 | no: CV recall@3 0.946, below the fine-tuned bi-encoder, and costlier per page | [retriever.md](retriever.md) |
| logistic regression (scikit-learn, JSON coefficients) | candidate ranker: auto-accept vs NEEDS REVIEW | trained and measured; not on by default | [ranker.md](ranker.md) |
| LightGBM (CPU) | candidate ranker alternative | no: 22.3% auto-accepted at 99% precision vs 32.5% for logistic | [ranker.md](ranker.md) |
| layout classifier (page type from page image) | optional in the plan | **skipped** (see below) | — |
| Qwen2.5-7B-Instruct 4-bit (MLX, local) | drafting gold labels for human review; dev experiments | dev only, never deployed, never in a scored run | — |
| Gemini (API, free tier) | model gap fill for fields the rules did not find (Public documents only) | runtime provider for the prototype; OpenAI provider built and mock-tested | `backend/tathya/llm/gateway.py` |

## Layout classifier: skipped

The plan made it optional and asked to skip it if the gain is under 5 points. The ceiling is lower than that on dev:

- Section location is already near its ceiling there. Retrieval recall@5 is 0.968 (CV), so a page-type classifier could add at most about 3 points of recall@5.
- Statement tables already read 97.6% of gold cells by text lines (`eval/tables.json`, vs 85.9% for pdfplumber).
- On the scanned dev copy, most recall is lost to OCR wrapping column headers. A page-type label would not fix that.
- Licences and footprint: LayoutLMv3 weights are CC BY-NC-SA 4.0 (non-commercial, so unusable for a bank); DiT (MIT-licensed unilm repository) is usable but, like LayoutLMv3, would add torch to the CPU server.

## Training environment

- Training runs on Apple MPS in a separate virtualenv: torch, sentence-transformers 5.7, `datasets<4`, accelerate, `huggingface-hub<1.0`, onnx, onnxruntime.
- The server needs only onnxruntime and tokenizers, both already in `backend` through fastembed.
- No Colab notebook was needed. Training took 28 minutes for the 3-fold CV and 7 minutes for the final model, on a laptop.
