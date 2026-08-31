"""Phase 3 — Embedding.

Encode each chunk's text with sentence-transformers/all-MiniLM-L6-v2.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CODE_DIR = ROOT / "code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from config.corpus import CORPUS, assert_allowlisted  # noqa: E402
from config.embed_model import EXPECTED_DIM, MODEL_ID, embed_texts  # noqa: E402

CHUNKS_DIR = ROOT / "data" / "chunks"
EMBED_DIR = ROOT / "data" / "embeddings"
BATCH_SIZE = 64


class EmbedError(Exception):
    pass


def read_chunks(fund_id: str) -> list[dict]:
    path = CHUNKS_DIR / f"{fund_id}.jsonl"
    if not path.exists():
        raise EmbedError(
            f"{fund_id}: missing Phase 2 chunks (run code/ingest/chunk.py first)"
        )
    chunks: list[dict] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        chunk = json.loads(line)
        assert_allowlisted(chunk["source_url"])
        if not (chunk.get("text") or "").strip():
            raise EmbedError(f"{chunk.get('chunk_id')}: empty text; cannot embed")
        chunks.append(chunk)
    if not chunks:
        raise EmbedError(f"{fund_id}: no chunks to embed")
    return chunks


def embed_fund_chunks(chunks: list[dict]) -> np.ndarray:
    texts = [chunk["text"] for chunk in chunks]
    parts: list[np.ndarray] = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start : start + BATCH_SIZE]
        parts.append(embed_texts(batch, show_progress=False))
    matrix = np.vstack(parts)
    if matrix.shape != (len(chunks), EXPECTED_DIM):
        raise EmbedError(
            f"expected {(len(chunks), EXPECTED_DIM)} vectors, got {matrix.shape}"
        )
    return matrix


def write_fund_embeddings(fund_id: str, chunks: list[dict], matrix: np.ndarray) -> None:
    EMBED_DIR.mkdir(parents=True, exist_ok=True)
    jsonl_path = EMBED_DIR / f"{fund_id}.jsonl"
    with jsonl_path.open("w", encoding="utf-8") as handle:
        for chunk, vector in zip(chunks, matrix):
            handle.write(
                json.dumps(
                    {
                        "chunk_id": chunk["chunk_id"],
                        "fund_id": chunk["fund_id"],
                        "embedding": vector.astype(float).tolist(),
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )


def run() -> None:
    all_ids: list[str] = []
    all_rows: list[np.ndarray] = []
    fund_counts: dict[str, int] = {}

    for source in CORPUS:
        chunks = read_chunks(source.fund_id)
        matrix = embed_fund_chunks(chunks)
        write_fund_embeddings(source.fund_id, chunks, matrix)
        ids = [chunk["chunk_id"] for chunk in chunks]
        all_ids.extend(ids)
        all_rows.append(matrix)
        fund_counts[source.fund_id] = len(chunks)
        print(
            f"OK {source.fund_id}: {len(chunks)} x {EXPECTED_DIM}  model={MODEL_ID}"
        )

    combined = np.vstack(all_rows).astype(np.float32)
    if combined.shape[0] != len(all_ids):
        raise EmbedError("vector count does not match chunk_id count")
    dims = {int(row.shape[0]) for row in combined}
    if dims != {EXPECTED_DIM}:
        raise EmbedError(f"inconsistent embedding dimensions: {dims}")

    EMBED_DIR.mkdir(parents=True, exist_ok=True)
    np.savez(
        EMBED_DIR / "vectors.npz",
        chunk_ids=np.array(all_ids, dtype=object),
        embeddings=combined,
    )

    manifest = {
        "model_id": MODEL_ID,
        "dimension": EXPECTED_DIM,
        "chunk_count": len(all_ids),
        "vectors_path": "data/embeddings/vectors.npz",
        "funds": [
            {
                "fund_id": source.fund_id,
                "embedding_count": fund_counts[source.fund_id],
                "embeddings_path": f"data/embeddings/{source.fund_id}.jsonl",
            }
            for source in CORPUS
        ],
    }
    (EMBED_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(
        f"Exit criteria: {len(all_ids)} vectors, dimension {EXPECTED_DIM} (consistent)."
    )


if __name__ == "__main__":
    run()
