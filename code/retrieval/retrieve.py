"""Backend retrieval: MiniLM query embedding -> Chroma top-k (no LLM)."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from config.embed_model import embed_query
from config.vector_store import get_collection
from retrieval.fund_resolve import listed_funds_message, resolve_fund
from retrieval.guards import apply_guards

TOP_K = 5
CANDIDATE_K = 20

FACT_TERMS = (
    "expense_ratio",
    "expense ratio",
    "min_sip_investment",
    "min_investment",
    "exit_load",
    "lock_in",
    "lock-in",
    "riskometer",
    "benchmark",
    "capital gain",
    "sip",
)


def _rerank(question: str, hits: list[Hit], top_k: int) -> list[Hit]:
    q = question.lower()
    terms = [t for t in FACT_TERMS if any(part in q for part in t.replace("_", " ").split())]
    if "expense" in q:
        terms.extend(["expense_ratio", "expense ratio"])
    if "sip" in q:
        terms.extend(["min_sip_investment", "min_sip", "sip"])
    if "lock" in q:
        terms.extend(["lock_in", "lock-in", "lock_in.years"])
    if "exit" in q:
        terms.extend(["exit_load"])
    if "benchmark" in q or "riskometer" in q:
        terms.extend(["benchmark", "riskometer", "nfo_risk"])
    if "capital" in q:
        terms.extend(["capital gain", "capital-gains", "ltcg"])

    seen = []
    for term in terms:
        if term not in seen:
            seen.append(term)

    def score(hit: Hit) -> tuple:
        text = hit.text.lower()
        lexical = sum(1 for term in seen if term in text)
        return (lexical, -hit.distance)

    return sorted(hits, key=score, reverse=True)[:top_k]


@dataclass
class Hit:
    chunk_id: str
    fund_id: str
    fund_name: str
    source_url: str
    fetched_at: str
    text: str
    distance: float


@dataclass
class RetrievalResult:
    status: str
    query: str
    message: str
    fund_id: str | None = None
    hits: list[Hit] = field(default_factory=list)

    def to_dict(self) -> dict:
        payload = asdict(self)
        return payload


def _hits_from_chroma(raw: dict) -> list[Hit]:
    if not raw.get("ids") or not raw["ids"][0]:
        return []
    hits: list[Hit] = []
    ids = raw["ids"][0]
    docs = raw["documents"][0]
    metas = raw["metadatas"][0]
    dists = (raw.get("distances") or [[None] * len(ids)])[0]
    for chunk_id, text, meta, dist in zip(ids, docs, metas, dists):
        meta = meta or {}
        hits.append(
            Hit(
                chunk_id=chunk_id,
                fund_id=meta.get("fund_id", ""),
                fund_name=meta.get("fund_name", ""),
                source_url=meta.get("source_url", ""),
                fetched_at=meta.get("fetched_at", ""),
                text=text or "",
                distance=float(dist) if dist is not None else -1.0,
            )
        )
    return hits


def retrieve(question: str, top_k: int = TOP_K) -> RetrievalResult:
    guard = apply_guards(question)
    if guard:
        status, message = guard
        return RetrievalResult(status=status, query=question, message=message)

    route, fund_id = resolve_fund(question)
    if route == "unknown_fund":
        return RetrievalResult(
            status="unknown_fund",
            query=question,
            message=listed_funds_message(),
        )
    if route == "need_fund":
        return RetrievalResult(
            status="need_fund",
            query=question,
            message=(
                "Which of the five funds do you mean? "
                + listed_funds_message()
            ),
        )

    vector = embed_query(question).astype(float).tolist()
    collection = get_collection()
    kwargs: dict = {
        "query_embeddings": [vector],
        "n_results": max(top_k, CANDIDATE_K),
        "include": ["documents", "metadatas", "distances"],
    }
    if fund_id:
        kwargs["where"] = {"fund_id": fund_id}

    raw = collection.query(**kwargs)
    hits = _rerank(question, _hits_from_chroma(raw), top_k)
    if not hits:
        return RetrievalResult(
            status="not_found",
            query=question,
            fund_id=fund_id,
            message="No matching chunks in the five-page corpus.",
        )

    top = hits[0]
    return RetrievalResult(
        status="ok",
        query=question,
        fund_id=fund_id,
        message=(
            f"Top hit {top.chunk_id} ({top.fund_id}) "
            f"source={top.source_url} last_updated={top.fetched_at}"
        ),
        hits=hits,
    )
