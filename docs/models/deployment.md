# Deploying the TATHYA model (deployment note, brief 1.2f)

<!-- TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya -->

How AU would run the fine-tuned model. Measured figures (latency, memory) are in `eval/model_eval.json` and the model
card; this note does not repeat them, so it cannot drift from them.

## What there is

| Artifact | Where | Format | Use |
|---|---|---|---|
| Base model | `models/base/qwen2.5-7b-instruct-mlx-4bit/` | MLX 4-bit | training, and serving with the adapter |
| AU adapter | `models/tathya-qwen2.5-7b-au-adapter/` | LoRA safetensors (46 MB) | the fine-tuning itself; small enough to version and review |
| Fused MLX model | `models/tathya-qwen2.5-7b-au-mlx/` (`make export-models`) | MLX 4-bit | `make serve-local` on Apple silicon |
| GGUF Q4_K_M | `models/tathya-qwen2.5-7b-au-gguf/tathya-qwen2.5-7b-au-q4_k_m.gguf` (`make export-models`) | llama.cpp | Linux/x86 or GPU servers through `llama-server` |

No weights are in git (`.gitignore`). Base model licence: Apache-2.0 (Qwen2.5-7B-Instruct); the adapter is ours. Publishing
the weights anywhere needs the owner's approval first.

## How TATHYA reaches it

The API talks to the model only through `backend/tathya/llm/gateway.py`, provider `local`:

- `TATHYA_LLM_PROVIDER=local` turns the model path on; without it, extraction is rules-only and model features say so.
- `TATHYA_LOCAL_URL` must be a loopback address (`127.0.0.1`, `localhost`, `[::1]`); the gateway refuses anything else, so
  the model must run on the same host as the API. No document text leaves the host.
- `TATHYA_LOCAL_CONFIDENTIAL=on` lets the model read Internal and Confidential documents. Restricted documents (the
  investment policy, the CME summary) never reach it, whatever the setting.
- Every model value goes through the verbatim-quote check and lands as NEEDS REVIEW; the model never computes, decides
  or changes a verified value.

## Running it

- **Apple silicon (prototype):** `make export-models` once, then `make serve-local` (mlx_lm server on 127.0.0.1:8081).
- **AU server (PoC):** `llama-server -m tathya-qwen2.5-7b-au-q4_k_m.gguf --host 127.0.0.1 --port 8081` on the API host
  or a sidecar sharing its network namespace. Size the host from the measured server memory in `eval/model_eval.json`
  (`server_peak_rss_mb`, on Apple silicon); GPU and CPU-only speeds on Linux have not been measured. `make export-models` also compares the GGUF with the MLX model (`finetune/export_parity.json`:
  identical JSON on 20 of 40 prompts; exact match with the target 12 GGUF, 11 MLX, 7 plain base).
- The hosted demo (one small CPU host) runs with the model path off; the rules engine does all of its work.

## Updating the model

1. Rebuild the data (`make finetune-data`) and train (`make finetune`); the run keeps the checkpoint with the lowest dev loss.
2. `make eval-model` scores rules, base and fine-tuned on held-out deals. A new adapter replaces the old one only if it is
   no worse on wrong values and on injected values verified (both must stay at or near zero).
3. `make export-models`, then restart the model server. The adapter's file hash goes in the release note.
