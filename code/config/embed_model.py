"""Single embedding model for ingest and query (architecture Phase 3)."""

from __future__ import annotations

from typing import Sequence

import numpy as np

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
EXPECTED_DIM = 384

_model = None


def get_model():
    """Load MiniLM once. No other embedding model is used."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer

        _model = SentenceTransformer(MODEL_ID)
        dim_fn = getattr(_model, "get_embedding_dimension", None) or getattr(
            _model, "get_sentence_embedding_dimension"
        )
        dim = int(dim_fn())
        if dim != EXPECTED_DIM:
            raise RuntimeError(
                f"Unexpected embedding size {dim}; {MODEL_ID} must be {EXPECTED_DIM}-d"
            )
    return _model


def embed_texts(texts: Sequence[str], show_progress: bool = False) -> np.ndarray:
    """Embed chunk or query text only. Metadata is never encoded."""
    if not texts:
        return np.zeros((0, EXPECTED_DIM), dtype=np.float32)
    model = get_model()
    vectors = model.encode(
        list(texts),
        convert_to_numpy=True,
        normalize_embeddings=True,
        show_progress_bar=show_progress,
    )
    matrix = np.asarray(vectors, dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[1] != EXPECTED_DIM:
        raise RuntimeError(
            f"Embedding matrix must be (n, {EXPECTED_DIM}); got {matrix.shape}"
        )
    return matrix


def embed_query(text: str) -> np.ndarray:
    """Same model as ingest — one vector for a user question."""
    return embed_texts([text], show_progress=False)[0]
