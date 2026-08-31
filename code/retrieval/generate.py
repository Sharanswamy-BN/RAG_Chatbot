"""Phase 5c — Grounded answer from retrieved chunks (Mistral)."""

from __future__ import annotations

import json
import re
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from config.corpus import ALLOWED_URLS, assert_allowlisted
from config.settings import mistral_api_key
from retrieval.retrieve import Hit

MISTRAL_URL = "https://api.mistral.ai/v1/chat/completions"
MISTRAL_MODEL = "mistral-small-latest"
MAX_SENTENCES = 3
MAX_CHUNK_CHARS = 700


def _sentence_trim(text: str, limit: int = MAX_SENTENCES) -> str:
    clean = " ".join(text.replace("\n", " ").split())
    parts = re.split(r"(?<=[.!?])\s+", clean)
    sentences = [p.strip() for p in parts if p.strip()]
    return " ".join(sentences[:limit]).strip()


def _citation(hits: list[Hit]) -> tuple[str, str]:
    if not hits:
        raise ValueError("missing citation")
    source_url = hits[0].source_url
    fetched_at = hits[0].fetched_at
    assert_allowlisted(source_url)
    if source_url not in ALLOWED_URLS or not fetched_at:
        raise ValueError("missing citation")
    return source_url, fetched_at


def _format_answer(body: str, source_url: str, fetched_at: str) -> str:
    body = _sentence_trim(body)
    if not body:
        raise ValueError("empty answer")
    return (
        f"{body}\n\n"
        f"Source: {source_url}\n"
        f"Last updated from sources: {fetched_at}"
    )


def _context_block(hits: list[Hit]) -> str:
    blocks: list[str] = []
    for hit in hits[:5]:
        blocks.append(
            f"[{hit.chunk_id} | {hit.fund_name}]\n{hit.text[:MAX_CHUNK_CHARS]}"
        )
    return "\n\n".join(blocks)


def generate_from_hits(question: str, hits: list[Hit]) -> str:
    source_url, fetched_at = _citation(hits)
    key = mistral_api_key()
    if not key:
        raise RuntimeError("MISTRAL_API_KEY is missing in .env")

    payload = {
        "model": MISTRAL_MODEL,
        "temperature": 0.1,
        "max_tokens": 180,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are a facts-only FAQ helper for five HDFC Direct Growth "
                    "fund pages on Groww. Answer using ONLY the excerpts. "
                    "Lines like expense_ratio: 1.02 or lock_in.years: 3 are official facts. "
                    "At most 3 sentences. No investment advice. Do not compute "
                    "or compare returns. Do not invent numbers. If the excerpts "
                    "do not contain the fact, say it is not on the source page. "
                    "Do not include URLs; the app adds the citation."
                ),
            },
            {
                "role": "user",
                "content": (
                    f"Question: {question}\n\nExcerpts:\n{_context_block(hits)}"
                ),
            },
        ],
    }
    request = Request(
        MISTRAL_URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=45) as response:
            data = json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        raise RuntimeError(f"Mistral HTTP {exc.code}") from exc
    except (URLError, TimeoutError, json.JSONDecodeError) as exc:
        raise RuntimeError("Mistral request failed") from exc

    try:
        body = data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, AttributeError) as exc:
        raise RuntimeError("Mistral returned no answer") from exc

    return _format_answer(body, source_url, fetched_at)
