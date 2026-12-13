# TATHYA (c) 2026 Yugh Juneja. All rights reserved. Source: https://github.com/yugh88/tathya
"""CPU page embedder for the retriever: the fine-tuned bge-small, int8 ONNX (models/bge-small-tathya).

Only onnxruntime + tokenizers (no torch), so it runs on the t4g/t3.small server. It exposes the two methods the
Retriever calls (`embed`, `query_embed`), each yielding L2-normalised 384-d vectors. Pooling (CLS), truncation (384
tokens) and the query prefix match how the model was trained (scripts/train_retriever.py).
"""
from __future__ import annotations

import hashlib
import json
import logging
import os
import pathlib
import urllib.request
from collections.abc import Iterable, Iterator
from functools import lru_cache

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
DEFAULT = ROOT / "models" / "bge-small-tathya"
log = logging.getLogger("tathya.retriever")
STATUS: dict[str, str] = {"retriever": "unknown"}  # shown on /health: "fine-tuned" or "bm25 (<reason>)"


def _sha256(p: pathlib.Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_model(path: pathlib.Path | str = DEFAULT, timeout: float = 120.0) -> bool:
    """Make sure the fine-tuned weights are present and intact. The 32.5 MB model.onnx is not in git: it is
    downloaded from card.json's "url" (or TATHYA_RETRIEVER_URL: a GitHub Release asset or the private S3 bucket)
    and accepted only if its sha256 equals card.json's. Any failure leaves retrieval on BM25 alone, logged."""
    d = pathlib.Path(path)
    card = json.loads((d / "card.json").read_text()) if (d / "card.json").exists() else {}
    want, target = card.get("sha256"), d / "model.onnx"
    if not want:
        return _fallback("no card.json with a sha256")
    if target.exists():
        if _sha256(target) == want:
            STATUS["retriever"] = "fine-tuned"
            return True
        target.unlink()  # a corrupt or different file is never used
        log.warning("retriever: model.onnx checksum mismatch; removed, downloading again")
    url = os.environ.get("TATHYA_RETRIEVER_URL") or card.get("url")
    if not url or not url.startswith("https://"):
        return _fallback("no https download URL configured")
    part = target.with_suffix(".part")
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r, part.open("wb") as f:  # noqa: S310 - https only
            while chunk := r.read(1 << 20):
                f.write(chunk)
    except Exception as e:  # noqa: BLE001 - any download failure means BM25 only
        part.unlink(missing_ok=True)
        return _fallback(f"download failed ({type(e).__name__})")
    if _sha256(part) != want:
        part.unlink()
        return _fallback("downloaded file failed the sha256 check")
    part.rename(target)
    _load.cache_clear()
    configured.cache_clear()
    STATUS["retriever"] = "fine-tuned"
    log.info("retriever: fine-tuned model downloaded and verified (sha256 %s…)", want[:12])
    return True


def _fallback(reason: str) -> bool:
    STATUS["retriever"] = f"bm25 ({reason})"
    log.warning("retriever: FALLING BACK TO BM25 ONLY: %s", reason)
    return False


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
    if OnnxEmbedder.available(path):
        STATUS["retriever"] = STATUS["retriever"] if STATUS["retriever"] != "unknown" else "fine-tuned"
        return OnnxEmbedder(path)
    _fallback(f"{path.name}/model.onnx not present")
    return None
