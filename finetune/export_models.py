# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Deliverables from the trained adapter (brief 1.2f). Nothing here is committed: models/ is git-ignored.

  models/tathya-qwen2.5-7b-au-adapter/   MLX adapter (+ PEFT copy + LoRA GGUF)
  models/tathya-qwen2.5-7b-au-mlx/       base + adapter fused, MLX 4-bit (mlx_lm.fuse)
  models/tathya-qwen2.5-7b-au-gguf/      base + adapter merged, GGUF Q4_K_M (llama.cpp export-lora, then quantize)

GGUF path (disk-light: no fp16 copy of the whole model is ever written):
  1. MLX adapter -> PEFT layout. MLX LoRA adds scale * (x @ A) @ B with A (in, r), B (r, out); PEFT adds
     (alpha / r) * x @ A'^T @ B'^T with A' (r, in), B' (out, r). So A' = A^T, B' = B^T and alpha = scale * r.
  2. PEFT -> LoRA GGUF (llama.cpp convert_lora_to_gguf.py, f16).
  3. The official Qwen2.5-7B-Instruct Q4_K_M GGUF (two parts) is merged into one file (llama-gguf-split).
  4. llama-export-lora applies the adapter: the tensors it touches are written F16, the rest stay Q4_K_M.
  5. llama-quantize --allow-requantize brings the file back to Q4_K_M. Intermediates are deleted step by step.
  6. Parity: the same fixed prompts through mlx_lm.server (fused MLX) and llama-server (GGUF); the share of
     identical JSON answers is written to finetune/export_parity.json.

    finetune/.venv/bin/python finetune/export_models.py [mlx|gguf|parity|all]
"""
from __future__ import annotations

import json
import os
import pathlib
import shutil
import subprocess
import sys
import time
import urllib.request

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE_MLX = ROOT / "models/base/qwen2.5-7b-instruct-mlx-4bit"
BASE_GGUF_DIR = ROOT / "models/base/qwen2.5-7b-instruct-gguf"
ADAPTER = ROOT / "models/tathya-qwen2.5-7b-au-adapter"
FUSED = ROOT / "models/tathya-qwen2.5-7b-au-mlx"
GGUF_DIR = ROOT / "models/tathya-qwen2.5-7b-au-gguf"
GGUF = GGUF_DIR / "tathya-qwen2.5-7b-au-q4_k_m.gguf"
LLAMA = ROOT / "finetune/llama.cpp"
PY = sys.executable


def sh(*cmd: str, **kw) -> None:
    print("+", " ".join(cmd), flush=True)
    subprocess.run(cmd, check=True, **kw)


def mlx() -> None:
    if FUSED.exists():
        shutil.rmtree(FUSED)
    sh(PY, "-m", "mlx_lm", "fuse", "--model", str(BASE_MLX), "--adapter-path", str(ADAPTER), "--save-path", str(FUSED))


def to_peft() -> pathlib.Path:
    import mlx.core as mx
    import numpy as np
    from safetensors.numpy import save_file
    cfg = json.loads((ADAPTER / "adapter_config.json").read_text())
    lp = cfg["lora_parameters"]
    w = mx.load(str(ADAPTER / "adapters.safetensors"))
    out, modules = {}, set()
    for k, v in w.items():
        stem, kind = k.rsplit(".", 1)  # model.layers.N.self_attn.q_proj . lora_a|lora_b
        a = np.array(v.astype(mx.float32)).T.astype(np.float16)
        name = "lora_A" if kind == "lora_a" else "lora_B"
        out[f"base_model.model.{stem}.{name}.weight"] = np.ascontiguousarray(a)
        modules.add(stem.rsplit(".", 1)[1])
    peft = ADAPTER / "peft"
    peft.mkdir(exist_ok=True)
    save_file(out, str(peft / "adapter_model.safetensors"))
    (peft / "adapter_config.json").write_text(json.dumps({
        "peft_type": "LORA", "task_type": "CAUSAL_LM", "base_model_name_or_path": "Qwen/Qwen2.5-7B-Instruct",
        "r": lp["rank"], "lora_alpha": lp["scale"] * lp["rank"], "lora_dropout": 0.0, "bias": "none",
        "target_modules": sorted(modules), "fan_in_fan_out": False}, indent=1))
    return peft


def _drop_split_keys(path: pathlib.Path, env: dict) -> None:
    """llama-gguf-split --merge keeps split.count = 0, and llama-export-lora refuses any file with that key
    ("split model is not yet supported"). Rewrite the merged file once without the split.* keys."""
    sys.path.insert(0, str(LLAMA / "gguf-py"))
    from gguf import GGUFReader

    keys = [k for k in GGUFReader(str(path)).fields if k.startswith("split.")]
    if not keys:
        return
    tmp = path.with_suffix(".nosplit.gguf")
    rm = [a for k in keys for a in ("--remove-metadata", k)]
    sh(PY, str(LLAMA / "gguf-py/gguf/scripts/gguf_new_metadata.py"), *rm, "--force", str(path), str(tmp), env=env)
    tmp.replace(path)


def gguf() -> None:
    bin_ = LLAMA / "build/bin"
    peft = to_peft()
    lora_gguf = ADAPTER / "tathya-au-lora-f16.gguf"
    env = {**os.environ, "PYTHONPATH": str(LLAMA / "gguf-py")}
    sh(PY, str(LLAMA / "convert_lora_to_gguf.py"), "--base", str(BASE_MLX), "--outtype", "f16",
       "--outfile", str(lora_gguf), str(peft), env=env)
    parts = sorted(BASE_GGUF_DIR.glob("*-0000?-of-0000?.gguf"))
    base = BASE_GGUF_DIR / "qwen2.5-7b-instruct-q4_k_m.gguf"
    if parts and not base.exists():
        sh("llama-gguf-split", "--merge", str(parts[0]), str(base))
        for p in parts:
            p.unlink()
    _drop_split_keys(base, env)
    GGUF_DIR.mkdir(parents=True, exist_ok=True)
    mixed = GGUF_DIR / "merged-mixed.gguf"
    sh(str(bin_ / "llama-export-lora"), "-m", str(base), "--lora", str(lora_gguf), "-o", str(mixed))
    sh("llama-quantize", "--allow-requantize", str(mixed), str(GGUF), "Q4_K_M")
    mixed.unlink()


def _serve(cmd: list[str], port: int) -> subprocess.Popen:
    p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(300):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{port}/v1/models", timeout=2)
            return p
        except Exception:  # noqa: BLE001
            time.sleep(1)
    p.terminate()
    raise RuntimeError("server did not start")


def _ask(port: int, system: str, user: str) -> str:
    body = {"model": "default_model", "temperature": 0, "max_tokens": 1500,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": user}]}
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read())["choices"][0]["message"]["content"]


def _canon(text: str) -> str:
    try:
        t = text.strip().removeprefix("```json").removesuffix("```").strip()
        return json.dumps(json.loads(t), sort_keys=True, ensure_ascii=False)
    except Exception:  # noqa: BLE001
        return "UNPARSEABLE:" + text.strip()[:200]


def parity(n: int = 40) -> None:
    rows = [json.loads(x) for x in (ROOT / "finetune/data/eval_heldout.jsonl").read_text().splitlines()]
    rows += [json.loads(x) for x in (ROOT / "finetune/data/eval_anchor.jsonl").read_text().splitlines()]
    probes = [(r["messages"][0]["content"], r["messages"][1]["content"]) for r in rows[:n]]
    targets = [_canon(r["messages"][2]["content"]) for r in rows[:n]]
    base_gguf = BASE_GGUF_DIR / "qwen2.5-7b-instruct-q4_k_m.gguf"
    res = {}
    # base_gguf is the reference: the merged GGUF should score like the fused MLX model and unlike the plain base
    for name, cmd, port in (
            ("mlx", [PY, "-m", "mlx_lm", "server", "--model", str(FUSED), "--host", "127.0.0.1", "--port", "8093"], 8093),
            ("gguf", ["llama-server", "-m", str(GGUF), "--host", "127.0.0.1", "--port", "8094", "-c", "8192",
                      "-ngl", "99", "--temp", "0"], 8094),
            ("base_gguf", ["llama-server", "-m", str(base_gguf), "--host", "127.0.0.1", "--port", "8095", "-c", "8192",
                           "-ngl", "99", "--temp", "0"], 8095)):
        p = _serve(cmd, port)
        try:
            res[name] = [_canon(_ask(port, s, u)) for s, u in probes]
        finally:
            p.terminate()
            p.wait(timeout=60)
    same = sum(a == b for a, b in zip(res["mlx"], res["gguf"], strict=True))
    match = {k: sum(a == t for a, t in zip(v, targets, strict=True)) for k, v in res.items()}
    out = {"probes": len(probes), "identical_json": same, "share": round(same / len(probes), 3),
           "exact_match_with_target": match,
           "unparseable": {k: sum(a.startswith("UNPARSEABLE:") for a in v) for k, v in res.items()},
           "note": "temperature 0; the MLX model is 4-bit MLX quantisation, the GGUF is Q4_K_M, so small differences "
                   "in wording are expected; values are re-checked against the page by code either way",
           "differences": [{"i": i, "mlx": a[:300], "gguf": b[:300]} for i, (a, b) in
                           enumerate(zip(res["mlx"], res["gguf"], strict=True)) if a != b][:10]}
    (ROOT / "finetune/export_parity.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print({k: out[k] for k in ("probes", "identical_json", "share", "exact_match_with_target", "unparseable")})


if __name__ == "__main__":
    what = sys.argv[1] if len(sys.argv) > 1 else "all"
    if what in ("gguf", "all"):
        gguf()
    if what in ("mlx", "all"):
        mlx()
    if what in ("parity", "all"):
        parity()
