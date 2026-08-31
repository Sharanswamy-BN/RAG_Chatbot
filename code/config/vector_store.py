"""Chroma settings — one collection, five-page corpus only."""

from pathlib import Path

from config.embed_model import MODEL_ID

ROOT = Path(__file__).resolve().parents[2]
VECTOR_DB_DIR = ROOT / "data" / "vector_db"
COLLECTION_NAME = "groww_hdfc_faq"
METADATA_KEYS = ("fund_id", "fund_name", "source_url", "fetched_at")


class PrecomputedMiniLM:
    """Chroma must not download a second embedding model."""

    def name(self) -> str:
        return MODEL_ID

    def __call__(self, input):  # noqa: A002
        raise RuntimeError(
            "Use precomputed MiniLM vectors (or config.embed_model at query time)"
        )


def get_collection():
    import chromadb

    client = chromadb.PersistentClient(path=str(VECTOR_DB_DIR))
    return client.get_collection(
        COLLECTION_NAME,
        embedding_function=PrecomputedMiniLM(),
    )
