# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""Export the fine-tuned bge-small (var/train/bge-small-tathya, from scripts/train_retriever.py --export-only) to an
int8 ONNX model for the CPU-only server: models/bge-small-tathya/{model.onnx, tokenizer.json, card.json}.

Run in the training venv (needs torch + onnx + onnxruntime):
    trainenv/bin/python scripts/export_onnx.py
It checks the exported model against the PyTorch one on a few page texts before writing card.json.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import shutil

import numpy as np
import onnxruntime as ort
import torch
from onnxruntime.quantization import QuantType, quantize_dynamic
from sentence_transformers import SentenceTransformer
from transformers import AutoModel, AutoTokenizer

ROOT = pathlib.Path(__file__).resolve().parents[1]
SRC = ROOT / "var" / "train" / "bge-small-tathya"
DST = ROOT / "models" / "bge-small-tathya"
MAXLEN = 384


def main() -> None:
    DST.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(SRC)
    enc = AutoModel.from_pretrained(SRC).eval()
    sample = tok(["Restated Statement of Assets and Liabilities", "Basis for Offer Price"], padding=True,
                 return_tensors="pt")
    fp32 = DST / "model_fp32.onnx"
    torch.onnx.export(enc, (sample["input_ids"], sample["attention_mask"], sample["token_type_ids"]), str(fp32),
                      input_names=["input_ids", "attention_mask", "token_type_ids"], output_names=["last_hidden_state"],
                      dynamic_axes={k: {0: "batch", 1: "seq"} for k in ("input_ids", "attention_mask", "token_type_ids",
                                                                         "last_hidden_state")},
                      opset_version=17, dynamo=False)
    # per-channel int8 (32 MB): per-tensor int8 drifted to cosine ~0.965 vs fp32; per-channel stays >= 0.99
    quantize_dynamic(str(fp32), str(DST / "model.onnx"), weight_type=QuantType.QInt8, per_channel=True)
    fp32.unlink()
    shutil.copy(SRC / "tokenizer.json", DST / "tokenizer.json")

    # parity: ONNX int8 vs the sentence-transformers model on 60 real dev RHP pages
    data = json.loads((ROOT / "var/train/retrieval_dev.json").read_text())["pages"]
    texts = [t for d in sorted(data)[:3] for t in list(data[d].values())[:20]]
    st = SentenceTransformer(str(SRC), device="cpu")
    st.max_seq_length = MAXLEN
    ref = st.encode(texts, normalize_embeddings=True)
    from tathya_onnx_check import encode
    got = encode(DST, texts)
    cos = [float(np.dot(a, b)) for a, b in zip(ref, got, strict=True)]
    cos = [min(cos), sum(cos) / len(cos)]
    card = {"base": "BAAI/bge-small-en-v1.5", "fine_tuned_on": "12 DEV RHPs (scripts/train_retriever.py)",
            "format": "ONNX, dynamic int8 weights (per channel)", "pooling": "cls + L2 normalise", "max_len": MAXLEN,
            "query_prefix": "Represent this sentence for searching relevant passages: ",
            "sha256": hashlib.sha256((DST / "model.onnx").read_bytes()).hexdigest(),
            "bytes": (DST / "model.onnx").stat().st_size,
            "parity_vs_pytorch_on_60_dev_pages": {"min_cosine": round(cos[0], 4), "mean_cosine": round(cos[1], 4)}}
    (DST / "card.json").write_text(json.dumps(card, indent=1))
    print(json.dumps(card, indent=1))
    assert cos[0] > 0.99, "int8 export drifted from the trained model"
    _ = ort  # imported so a missing onnxruntime fails before the slow export


if __name__ == "__main__":
    import sys
    sys.path.insert(0, str(ROOT / "backend"))
    sys.modules["tathya_onnx_check"] = __import__("tathya.locate.embed", fromlist=["encode"])
    main()
