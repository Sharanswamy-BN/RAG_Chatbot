"""Map a question to an in-scope fund, unknown fund, or ambiguous fact."""

from __future__ import annotations

import re

from config.corpus import CORPUS

FACT_HINTS = (
    "expense",
    "exit load",
    "sip",
    "lock-in",
    "lock in",
    "lockin",
    "riskometer",
    "benchmark",
    "minimum",
    "min sip",
    "capital gain",
    "capital-gains",
    "factsheet",
    "nav",
    "aum",
)

# Other products/AMCs that must not be treated as our five pages.
OUT_OF_SCOPE = (
    "sbi ",
    "axis ",
    "nippon",
    "icici",
    "kotak",
    "uti ",
    "mirae",
    "parag parikh",
    "ppfas",
    "quant ",
    "motilal",
    "dsp ",
    "tata ",
    "aditya birla",
    "nippon",
    "mid cap",
    "midcap",
    "multi cap",
    "index fund",
    "nifty 50 fund",
    "gold etf",
    "hdfc gold",
    "hdfc mid",
    "hdfc top 100",
)

ALIASES: dict[str, tuple[str, ...]] = {
    "large_cap": (
        "hdfc large cap fund direct growth",
        "hdfc large cap",
        "hdfc large-cap",
        "large cap fund direct",
        "large-cap fund",
    ),
    "flexi_cap": (
        "hdfc flexi cap fund direct growth",
        "hdfc flexi cap",
        "hdfc flexicap",
        "hdfc equity fund",
        "hdfc equity fund direct",
        "flexi cap fund direct",
        "flexi-cap",
    ),
    "elss": (
        "hdfc elss tax saver fund direct plan growth",
        "hdfc elss tax saver",
        "hdfc elss",
        "elss tax saver",
        "tax saver fund",
    ),
    "small_cap": (
        "hdfc small cap fund direct growth",
        "hdfc small cap",
        "hdfc small-cap",
        "small cap fund direct",
    ),
    "hybrid": (
        "hdfc balanced advantage fund direct growth",
        "hdfc balanced advantage",
        "hdfc baf",
        "balanced advantage fund",
    ),
}


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text.lower()).strip()


def listed_funds_message() -> str:
    lines = [
        "I only have facts for these five HDFC funds on Groww:",
    ]
    for item in CORPUS:
        lines.append(f"- {item.fund_name}")
    return "\n".join(lines)


def is_fact_question(question: str) -> bool:
    q = _norm(question)
    return any(hint in q for hint in FACT_HINTS)


def matched_fund_ids(question: str) -> list[str]:
    q = _norm(question)
    hits: list[str] = []
    for fund_id, aliases in ALIASES.items():
        if any(alias in q for alias in aliases):
            hits.append(fund_id)
    return hits


def is_out_of_scope_fund(question: str) -> bool:
    q = _norm(question)
    if matched_fund_ids(question):
        return False
    return any(token in q for token in OUT_OF_SCOPE)


def resolve_fund(question: str) -> tuple[str, str | None]:
    """
    Returns (status, fund_id).
    status: ok | unknown_fund | need_fund
    """
    hits = matched_fund_ids(question)
    if len(hits) == 1:
        return "ok", hits[0]
    if len(hits) > 1:
        return "need_fund", None
    if is_out_of_scope_fund(question):
        return "unknown_fund", None
    if is_fact_question(question):
        return "need_fund", None
    return "ok", None
