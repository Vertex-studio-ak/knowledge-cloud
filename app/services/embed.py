"""Local embedding engine: multilingual-e5-small via ONNX Runtime.

Chosen after measuring alternatives on a Russian query: the English-only
all-MiniLM-L6-v2 returned the wrong document, this model returned the right one
and also handles cross-lingual queries (English query -> Russian passage).

Runs fully offline: no API key, no per-request cost, no data leaving the host.
The ONNX session is module-level so the ~450 MB model loads exactly once.
"""
from __future__ import annotations

import threading

import numpy as np

from ..config import (
    EMBED_DIM, EMBED_MAX_TOKENS, EMBED_PASSAGE_PREFIX, EMBED_QUERY_PREFIX,
    ONNX_MODEL_PATH, TOKENIZER_PATH,
)

_lock = threading.Lock()
_session = None
_tokenizer = None
_input_names: list[str] = []


def _load():
    """Lazy, thread-safe, single-load initialisation."""
    global _session, _tokenizer, _input_names
    if _session is not None:
        return
    with _lock:
        if _session is not None:
            return
        import onnxruntime as ort
        from tokenizers import Tokenizer

        if not ONNX_MODEL_PATH.exists():
            raise RuntimeError(f"Embedding model missing at {ONNX_MODEL_PATH}")

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 2
        opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        sess = ort.InferenceSession(
            str(ONNX_MODEL_PATH), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        tok = Tokenizer.from_file(str(TOKENIZER_PATH))
        tok.enable_truncation(EMBED_MAX_TOKENS)

        _input_names = [i.name for i in sess.get_inputs()]
        _session, _tokenizer = sess, tok


def count_tokens(text: str) -> int:
    _load()
    return len(_tokenizer.encode(text).ids)


def _embed_raw(texts: list[str]) -> np.ndarray:
    _load()
    encodings = [_tokenizer.encode(t) for t in texts]
    max_len = max((len(e.ids) for e in encodings), default=1) or 1

    pad_id = 1  # XLM-R <pad>
    input_ids = np.array(
        [e.ids + [pad_id] * (max_len - len(e.ids)) for e in encodings], dtype=np.int64
    )
    attention = np.array(
        [e.attention_mask + [0] * (max_len - len(e.attention_mask)) for e in encodings],
        dtype=np.int64,
    )

    feed = {"input_ids": input_ids, "attention_mask": attention}
    if "token_type_ids" in _input_names:
        feed["token_type_ids"] = np.zeros_like(input_ids)

    hidden = _session.run(None, feed)[0]                    # (B, L, H)

    # Mean pooling over real tokens only, then L2 normalise so that cosine
    # distance in pgvector is equivalent to a dot product.
    mask = attention[..., None].astype(np.float32)
    pooled = (hidden * mask).sum(axis=1) / np.clip(mask.sum(axis=1), 1e-9, None)
    norms = np.linalg.norm(pooled, axis=1, keepdims=True)
    return pooled / np.clip(norms, 1e-12, None)


def embed_passages(texts: list[str], batch_size: int = 16) -> list[list[float]]:
    """Embed stored content. Batched to bound peak memory on large files."""
    if not texts:
        return []
    out: list[list[float]] = []
    for start in range(0, len(texts), batch_size):
        batch = [EMBED_PASSAGE_PREFIX + t for t in texts[start:start + batch_size]]
        out.extend(_embed_raw(batch).tolist())
    return out


def embed_query(text: str) -> list[float]:
    """Embed a search query. The 'query:' prefix is required by e5."""
    return _embed_raw([EMBED_QUERY_PREFIX + text])[0].tolist()


def warmup() -> dict:
    _load()
    vec = embed_query("warmup")
    return {"dim": len(vec), "expected_dim": EMBED_DIM, "ok": len(vec) == EMBED_DIM}
