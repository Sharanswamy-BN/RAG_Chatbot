"""Chat pipeline: guards/retrieve then grounded Mistral answer."""

from __future__ import annotations

from retrieval.generate import generate_from_hits
from retrieval.retrieve import RetrievalResult, retrieve


def _with_source_line(result: RetrievalResult) -> str:
    text = result.message.strip()
    if result.status in {"advice", "returns"} and "http" in text:
        return text
    return text


def answer_question(question: str) -> dict:
    result = retrieve(question)
    if result.status != "ok":
        return {
            "ok": True,
            "status": result.status,
            "answer": _with_source_line(result),
        }
    try:
        answer = generate_from_hits(question, result.hits)
    except ValueError:
        return {
            "ok": False,
            "status": "no_citation",
            "answer": "I could not attach a Groww citation, so this answer is not shown.",
        }
    except RuntimeError as exc:
        return {
            "ok": False,
            "status": "generate_error",
            "answer": str(exc),
        }
    return {"ok": True, "status": "ok", "answer": answer}
