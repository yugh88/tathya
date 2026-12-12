"""CPU page embedder for the retriever: the fine-tuned bge-small, int8 ONNX (models/bge-small-tathya).

Only onnxruntime + tokenizers (no torch), so it runs on the t4g/t3.small server. It exposes the two methods the
Retriever calls (`embed`, `query_embed`), each yielding L2-normalised 384-d vectors. Pooling (CLS), truncation (384
tokens) and the query prefix match how the model was trained (scripts/train_retriever.py).
"""
from __future__ import annotations

import json
import pathlib
from collections.abc import Iterable, Iterator
from functools import lru_cache

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
DEFAULT = ROOT / "models" / "bge-small-tathya"


@lru_cache(maxsize=2)
def _load(path: str) -> tuple:
    import onnxruntime as ort
    from tokenizers import Tokenizer
    d = pathlib.Path(path)
    card = json.loads((d / "card.json").read_text()) if (d / "card.json").exists() else {}
    tok = Tokenizer.from_file(str(d / "tokenizer.json"))
    tok.enable_truncation(int(card.get("max_len", 384)))
    tok.enable_padding()
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2  # the server has 2 vCPUs
    sess = ort.InferenceSession(str(d / "model.onnx"), opts, providers=["CPUExecutionProvider"])
    return tok, sess, card


def encode(path: pathlib.Path | str, texts: list[str], batch: int = 16) -> np.ndarray:
    tok, sess, _ = _load(str(path))
    out = []
    for i in range(0, len(texts), batch):
        enc = tok.encode_batch(texts[i:i + batch])
        ids = np.array([e.ids for e in enc], dtype=np.int64)
        mask = np.array([e.attention_mask for e in enc], dtype=np.int64)
        h = sess.run(None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)})[0]
        cls = h[:, 0, :]
        out.append(cls / np.linalg.norm(cls, axis=1, keepdims=True))
    return np.vstack(out) if out else np.zeros((0, 384), dtype=np.float32)


class OnnxEmbedder:
    def __init__(self, path: pathlib.Path | str = DEFAULT) -> None:
        self.path = str(path)
        self.prefix = _load(self.path)[2].get("query_prefix", "")

    def embed(self, texts: Iterable[str]) -> Iterator[np.ndarray]:
        yield from encode(self.path, list(texts))

    def query_embed(self, queries: Iterable[str]) -> Iterator[np.ndarray]:
        yield from encode(self.path, [self.prefix + q for q in queries])

    @staticmethod
    def available(path: pathlib.Path | str = DEFAULT) -> bool:
        return (pathlib.Path(path) / "model.onnx").exists()


@lru_cache(maxsize=1)
def configured() -> OnnxEmbedder | None:
    """The embedder named by config/tathya.yaml `retrieval.embedder` (a model folder, or "none"); None when it is
    off or the model file is absent, so retrieval falls back to BM25 alone."""
    import yaml
    cfg = yaml.safe_load((ROOT / "config" / "tathya.yaml").read_text()) or {}
    name = str((cfg.get("retrieval") or {}).get("embedder", "none"))
    if name.lower() in ("", "none"):
        return None
    path = pathlib.Path(name) if pathlib.Path(name).is_absolute() else ROOT / name
    return OnnxEmbedder(path) if OnnxEmbedder.available(path) else None
