# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""QLoRA training of the TATHYA adapter on MLX (brief 1.2d): a short sweep, then the final run, early-stopped on dev.

  sweep   each config trains SWEEP_ITERS steps on the 4-bit base and is scored by validation loss on the three dev
          deals held out for validation (finetune/data/valid.jsonl, chosen by a seeded draw in build_dataset.py);
  final   the best config trains FINAL_ITERS steps, saving an adapter every EVAL_EVERY steps with its validation loss;
          the adapter kept is the one with the lowest validation loss (early stopping).

Logs: finetune/runs/<name>/train.log (not in git); summary: finetune/sweep.json (in git).
    finetune/.venv/bin/python finetune/train.py sweep | final | all
"""
from __future__ import annotations

import json
import pathlib
import re
import shutil
import subprocess
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[1]
BASE = ROOT / "models" / "base" / "qwen2.5-7b-instruct-mlx-4bit"
SRC = ROOT / "finetune" / "data"
DATA = SRC / "fit"  # train/valid with every example inside max_seq_length (written by fit_to_length)
RUNS = ROOT / "finetune" / "runs"
SUMMARY = ROOT / "finetune" / "sweep.json"
ADAPTER = ROOT / "models" / "tathya-qwen2.5-7b-au-adapter"

COMMON = {"fine_tune_type": "lora", "mask_prompt": True, "batch_size": 1, "grad_accumulation_steps": 4,
          "max_seq_length": 4096, "grad_checkpoint": True, "num_layers": 16, "seed": 20261217,
          "optimizer": "adamw", "val_batches": -1, "steps_per_report": 10}
SWEEP = [  # (name, rank, learning rate)
    ("r8_lr1e-4", 8, 1e-4),
    ("r16_lr1e-4", 16, 1e-4),
    ("r16_lr2e-4", 16, 2e-4),
]
SWEEP_ITERS = 150
FINAL_ITERS = 900
EVAL_EVERY = 100


def run(name: str, rank: int, lr: float, iters: int, save_every: int) -> dict:
    out = RUNS / name
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    cfg = {**COMMON, "model": str(BASE), "train": True, "data": str(DATA), "adapter_path": str(out / "adapter"),
           "iters": iters, "learning_rate": lr, "steps_per_eval": save_every, "save_every": save_every,
           "lora_parameters": {"rank": rank, "scale": 2.0 * 16 / rank, "dropout": 0.05,
                               "keys": ["self_attn.q_proj", "self_attn.k_proj", "self_attn.v_proj",
                                        "self_attn.o_proj", "mlp.gate_proj", "mlp.up_proj", "mlp.down_proj"]}}
    (out / "config.yaml").write_text(json.dumps(cfg, indent=1))  # JSON is valid YAML
    t0 = time.time()
    with (out / "train.log").open("w") as log:
        p = subprocess.run([sys.executable, "-m", "mlx_lm", "lora", "-c", str(out / "config.yaml")],
                           check=False, stdout=log, stderr=subprocess.STDOUT)
    val, train, peak, tps = parse_log(out / "train.log")
    return {"name": name, "rank": rank, "learning_rate": lr, "iters": iters, "exit": p.returncode,
            "val_loss": val, "train_loss": train[-5:], "peak_mem_gb": max(peak) if peak else None,
            "answer_tokens_per_sec": round(sum(tps) / len(tps), 1) if tps else None,
            "wall_minutes": round((time.time() - t0) / 60, 1)}


ANSI = re.compile(r"\x1b\[[0-9;]*m")


def parse_log(path: pathlib.Path) -> tuple[list, list, list, list]:
    """mlx-lm 0.32 table log: '<iter> val <loss> <secs>s' and '<iter> <train loss> [▼▲] <tok/s> <tokens>' rows
    (tok/s counts trained answer tokens only: prompts are masked). Older 'Iter N: Val loss' lines also parse."""
    text = ANSI.sub("", path.read_text()) if path.exists() else ""
    val = [(int(i), float(v)) for i, v in re.findall(r"(?m)^\s*(\d+)\s+val\s+([\d.]+)", text)]
    val += [(int(i), float(v)) for i, v in re.findall(r"Iter (\d+): Val loss ([\d.]+)", text)]
    train = [(int(i), float(v)) for i, v in re.findall(r"(?m)^\s*(\d+)\s+([\d.]+)\s*[▼▲=]?\s+\d+\s+[\d.]+k?\s*$", text)]
    tps = [float(x) for x in re.findall(r"(?m)^\s*\d+\s+[\d.]+\s*[▼▲=]?\s+(\d+)\s+[\d.]+k?\s*$", text)]
    peak = [float(x) for x in re.findall(r"[Pp]eak mem(?:ory)?[:\s]+([\d.]+)\s*GB", text)]
    return val, train, peak, tps


def reparse() -> None:
    """Rebuild the sweep summary's losses from the run logs (after a log-format change)."""
    s = load()
    for r in s.get("sweep", []) + ([s["final"]] if s.get("final") else []):
        val, train, peak, tps = parse_log(RUNS / r["name"] / "train.log")
        r.update({"val_loss": val, "train_loss": train[-5:], "peak_mem_gb": max(peak) if peak else None,
                  "answer_tokens_per_sec": round(sum(tps) / len(tps), 1) if tps else None})
        r.pop("tokens_per_sec", None)
    SUMMARY.write_text(json.dumps(s, indent=1))


def fit_to_length(limit: int) -> dict:
    """Drop (never truncate: mlx-lm would cut the answer off) any example longer than `limit` tokens."""
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(str(BASE))
    DATA.mkdir(parents=True, exist_ok=True)
    report = {}
    for name in ("train", "valid"):
        rows = (SRC / f"{name}.jsonl").read_text().splitlines()
        keep = [r for r in rows if len(tok.encode(tok.apply_chat_template(json.loads(r)["messages"], tokenize=False)))
                <= limit]
        (DATA / f"{name}.jsonl").write_text("\n".join(keep) + "\n")
        report[name] = {"examples": len(rows), "kept": len(keep), "dropped_over_limit": len(rows) - len(keep)}
    return report


def load() -> dict:
    return json.loads(SUMMARY.read_text()) if SUMMARY.exists() else {"sweep": [], "final": None}


def main(what: str) -> None:
    s = load()
    s["data"] = fit_to_length(COMMON["max_seq_length"])
    SUMMARY.write_text(json.dumps(s, indent=1))
    if what in ("sweep", "all"):
        s["sweep"] = []
        for name, rank, lr in SWEEP:
            r = run(name, rank, lr, SWEEP_ITERS, SWEEP_ITERS)
            s["sweep"].append(r)
            SUMMARY.write_text(json.dumps(s, indent=1))
            print(name, r["val_loss"][-1:] if r["val_loss"] else r, flush=True)
    if what in ("final", "all"):
        ok = [r for r in s["sweep"] if r["exit"] == 0 and r["val_loss"]]
        best = min(ok, key=lambda r: r["val_loss"][-1][1])
        r = run("final", best["rank"], best["learning_rate"], FINAL_ITERS, EVAL_EVERY)
        it, loss = min(((i, v) for i, v in r["val_loss"] if i > 0), key=lambda x: x[1])
        src = RUNS / "final" / "adapter" / f"{it:07d}_adapters.safetensors"
        if not src.exists():  # the last step is saved as adapters.safetensors
            src = RUNS / "final" / "adapter" / "adapters.safetensors"
        ADAPTER.mkdir(parents=True, exist_ok=True)
        shutil.copy(src, ADAPTER / "adapters.safetensors")
        shutil.copy(RUNS / "final" / "adapter" / "adapter_config.json", ADAPTER / "adapter_config.json")
        r["chosen"] = {"config": best["name"], "iteration": it, "val_loss": loss, "file": src.name}
        s["final"] = r
        SUMMARY.write_text(json.dumps(s, indent=1))
        print("final", r["chosen"], flush=True)


if __name__ == "__main__":
    if sys.argv[1:] == ["reparse"]:
        reparse()
    else:
        main(sys.argv[1] if len(sys.argv) > 1 else "all")
