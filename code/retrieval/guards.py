"""Pre-retrieval guards (architecture 5a / Phase 6b). Never persist PII."""

from __future__ import annotations

import re

from config.corpus import CORPUS

PAN_RE = re.compile(r"\b[A-Z]{5}[0-9]{4}[A-Z]\b")
AADHAAR_RE = re.compile(r"\b\d{4}\s?\d{4}\s?\d{4}\b")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", re.I)
PHONE_RE = re.compile(r"\b(?:\+91[\s-]?)?[6-9]\d{9}\b")
OTP_RE = re.compile(r"\b(?:otp|one[ -]?time(?: password)?)[:\s-]*\d{4,8}\b", re.I)
ACCOUNT_RE = re.compile(
    r"\b(?:account|a/c|folio)(?:\s*(?:no|number|#))?[:\s-]*[A-Z0-9]{6,}\b",
    re.I,
)

ADVICE_RE = re.compile(
    r"\b("
    r"should i (buy|sell|invest|redeem|switch)|"
    r"buy or sell|"
    r"best (fund|option) for me|"
    r"recommend|"
    r"portfolio|"
    r"allocat|"
    r"which (fund )?is best|"
    r"is it a good (time|fund) to"
    r")\b",
    re.I,
)

RETURNS_RE = re.compile(
    r"\b("
    r"which (fund )?(performed|performed better)|"
    r"performed better|"
    r"better returns|"
    r"compare (the )?returns|"
    r"cagr|"
    r"1[\s-]?year return|"
    r"3[\s-]?year return|"
    r"compute (the )?return|"
    r"calculate (the )?return|"
    r"highest return"
    r")\b",
    re.I,
)

GIBBERISH_RE = re.compile(r"^[^a-zA-Z]*$")


def _educational_url() -> str:
    return CORPUS[0].source_url


def detect_pii(question: str) -> bool:
    return bool(
        PAN_RE.search(question)
        or AADHAAR_RE.search(question)
        or EMAIL_RE.search(question)
        or PHONE_RE.search(question)
        or OTP_RE.search(question)
        or ACCOUNT_RE.search(question)
    )


def apply_guards(question: str) -> tuple[str, str] | None:
    """Return (status, message) if a guard fires; else None. Do not store PII."""
    stripped = question.strip()
    if len(stripped) < 3 or GIBBERISH_RE.match(stripped) or stripped.lower() in {
        "asdf",
        "??? ",
        "???",
        "...",
        "hello",
        "hi",
        "test",
    }:
        return (
            "empty",
            "Please ask a factual question about one of the five HDFC Direct Growth funds on Groww.",
        )

    if detect_pii(question):
        return (
            "pii",
            "Please do not share PAN, Aadhaar, account numbers, OTPs, email, or phone. "
            "I do not store personal data. Ask a factual fund question without personal details.",
        )

    if ADVICE_RE.search(question):
        return (
            "advice",
            "I can share facts only - not buy/sell or portfolio advice. "
            f"See this Groww fund page for official details: {_educational_url()}",
        )

    if RETURNS_RE.search(question):
        return (
            "returns",
            "I do not compute or compare returns. "
            f"Use the official factsheet via this in-scope Groww page: {_educational_url()}",
        )

    return None
