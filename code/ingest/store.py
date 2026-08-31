"""Phase 4 — Vector store.

Rebuild one ChromaDB collection from MiniLM embeddings + chunk text.
Five allowlisted pages only. No second collection.
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CODE_DIR = ROOT / "code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from config.corpus import ALLOWED_FUND_IDS, CORPUS, assert_allowlisted  # noqa: E402
from config.embed_model import EXPECTED_DIM, MODEL_ID  # noqa: E402
from config.vector_store import (  # noqa: E402
    COLLECTION_NAME,
    METADATA_KEYS,
    PrecomputedMiniLM,
    VECTOR_DB_DIR,
)

CHUNKS_DIR = ROOT / "data" / "chunks"
EMBED_DIR = ROOT / "data" / "embeddings"
ADD_BATCH = 200


class StoreError(Exception):
    pass


def load_joined_records() -> tuple[list[str], list[str], list[list[float]], list[dict]]:
    npz_path = EMBED_DIR / "vectors.npz"
    if not npz_path.exists():
        raise StoreError("missing data/embeddings/vectors.npz (run code/ingest/embed.py)")

    packed = np.load(npz_path, allow_pickle=True)
    chunk_ids = [str(item) for item in packed["chunk_ids"].tolist()]
    matrix = np.asarray(packed["embeddings"], dtype=np.float32)
    if matrix.ndim != 2 or matrix.shape[1] != EXPECTED_DIM:
        raise StoreError(f"embeddings must be (n, {EXPECTED_DIM}); got {matrix.shape}")
    if matrix.shape[0] != len(chunk_ids):
        raise StoreError("embedding rows do not match chunk_ids")

    by_id: dict[str, dict] = {}
    for source in CORPUS:
        path = CHUNKS_DIR / f"{source.fund_id}.jsonl"
        if not path.exists():
            raise StoreError(f"missing chunks for {source.fund_id}")
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            chunk = json.loads(line)
            if chunk["fund_id"] not in ALLOWED_FUND_IDS:
                raise StoreError(f"rejected fund_id: {chunk['fund_id']}")
            assert_allowlisted(chunk["source_url"])
            by_id[chunk["chunk_id"]] = chunk

    ids: list[str] = []
    documents: list[str] = []
    embeddings: list[list[float]] = []
    metadatas: list[dict] = []

    for chunk_id, vector in zip(chunk_ids, matrix):
        chunk = by_id.get(chunk_id)
        if chunk is None:
            raise StoreError(f"{chunk_id}: embedding without chunk text")
        ids.append(chunk_id)
        documents.append(chunk["text"])
        embeddings.append(vector.astype(float).tolist())
        metadatas.append(
            {
                "fund_id": chunk["fund_id"],
                "fund_name": chunk["fund_name"],
                "source_url": chunk["source_url"],
                "fetched_at": chunk["fetched_at"],
            }
        )

    extra = set(by_id) - set(chunk_ids)
    if extra:
        raise StoreError(f"{len(extra)} chunks have no embedding")
    return ids, documents, embeddings, metadatas


def rebuild_collection() -> int:
    import chromadb

    if VECTOR_DB_DIR.exists():
        shutil.rmtree(VECTOR_DB_DIR)
    VECTOR_DB_DIR.mkdir(parents=True, exist_ok=True)

    ids, documents, embeddings, metadatas = load_joined_records()
    client = chromadb.PersistentClient(path=str(VECTOR_DB_DIR))

    existing = [item.name for item in client.list_collections()]
    if existing:
        raise StoreError(f"expected empty store after rebuild, found {existing}")

    collection = client.create_collection(
        name=COLLECTION_NAME,
        embedding_function=PrecomputedMiniLM(),
        metadata={"hnsw:space": "cosine", "model_id": MODEL_ID},
    )

    for start in range(0, len(ids), ADD_BATCH):
        end = start + ADD_BATCH
        collection.add(
            ids=ids[start:end],
            documents=documents[start:end],
            embeddings=embeddings[start:end],
            metadatas=metadatas[start:end],
        )

    names = [item.name for item in client.list_collections()]
    if names != [COLLECTION_NAME]:
        raise StoreError(f"must have exactly one collection; found {names}")

    count = collection.count()
    if count != len(ids):
        raise StoreError(
            f"exit criteria failed: collection count {count} != chunk count {len(ids)}"
        )

    sample = collection.get(ids=ids[:1], include=["metadatas", "documents", "embeddings"])
    meta = (sample.get("metadatas") or [None])[0] or {}
    missing = [key for key in METADATA_KEYS if not meta.get(key)]
    if missing:
        raise StoreError(f"sample record missing metadata: {missing}")
    if not (sample.get("documents") or [None])[0]:
        raise StoreError("sample record missing document text")

    return count


def run() -> None:
    count = rebuild_collection()
    manifest = {
        "collection": COLLECTION_NAME,
        "persist_path": "data/vector_db",
        "model_id": MODEL_ID,
        "count": count,
        "metadata_keys": list(METADATA_KEYS),
    }
    (VECTOR_DB_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(f"OK collection={COLLECTION_NAME} count={count} path=data/vector_db")
    print("Exit criteria: count matches chunks; metadata present on records.")


if __name__ == "__main__":
    run()
