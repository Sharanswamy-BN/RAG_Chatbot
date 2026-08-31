"""Phase 1 — Data loading.

Fetch the five allowlisted Groww fund pages (public HTTP GET only).
Write raw HTML, page text, and a document record per fund.
"""

from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# code/ingest/load.py -> repo root
ROOT = Path(__file__).resolve().parents[2]
CODE_DIR = ROOT / "code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from config.corpus import CORPUS, FundSource, assert_allowlisted  # noqa: E402

RAW_DIR = ROOT / "data" / "raw"
HTML_DIR = RAW_DIR / "html"
TEXT_DIR = RAW_DIR / "text"
DOC_DIR = RAW_DIR / "documents"

USER_AGENT = (
    "Mozilla/5.0 (compatible; GrowwHdfcFaqIngest/0.1; +local-prototype) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/122.0.0.0 Safari/537.36"
)
FETCH_TIMEOUT_S = 45
MIN_PAGE_TEXT_CHARS = 200

SKIP_TAGS = frozenset(
    {
        "script",
        "style",
        "noscript",
        "svg",
        "path",
        "nav",
        "footer",
        "header",
        "iframe",
    }
)


class FundLoadError(Exception):
    def __init__(self, fund_id: str, message: str) -> None:
        self.fund_id = fund_id
        super().__init__(f"{fund_id}: {message}")


class VisibleTextExtractor(HTMLParser):
    """Strip scripts/nav/footer; keep visible body text."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skip_depth = 0
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in SKIP_TAGS:
            self._skip_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in SKIP_TAGS and self._skip_depth:
            self._skip_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        text = " ".join(data.split())
        if text:
            self._parts.append(text)

    def text(self) -> str:
        return "\n".join(self._parts)


def fetch_html(source_url: str) -> str:
    assert_allowlisted(source_url)
    request = Request(
        source_url,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "en-IN,en;q=0.9",
        },
        method="GET",
    )
    with urlopen(request, timeout=FETCH_TIMEOUT_S) as response:
        final_url = response.geturl()
        if final_url.split("?")[0].rstrip("/") != source_url.rstrip("/"):
            raise ValueError(
                f"Redirect left allowlist ({source_url} -> {final_url}); not substituted"
            )
        charset = response.headers.get_content_charset() or "utf-8"
        return response.read().decode(charset, errors="replace")


def _flatten(value: Any, prefix: str = "") -> list[str]:
    lines: list[str] = []
    if value is None or value == "":
        return lines
    if isinstance(value, dict):
        for key, child in value.items():
            path = f"{prefix}.{key}" if prefix else str(key)
            lines.extend(_flatten(child, path))
        return lines
    if isinstance(value, list):
        for index, child in enumerate(value):
            path = f"{prefix}[{index}]" if prefix else f"[{index}]"
            lines.extend(_flatten(child, path))
        return lines
    if isinstance(value, bool):
        lines.append(f"{prefix}: {value}")
        return lines
    if isinstance(value, (int, float, str)):
        text = str(value).strip()
        if text:
            lines.append(f"{prefix}: {text}")
    return lines


def facts_from_next_data(raw_html: str) -> str:
    """Fund facts live in Groww's public HTML as __NEXT_DATA__ (same page, no extra URLs)."""
    match = re.search(
        r'<script[^>]*id="__NEXT_DATA__"[^>]*>(.*?)</script>',
        raw_html,
        flags=re.DOTALL,
    )
    if not match:
        return ""
    payload = json.loads(match.group(1))
    mf_data = (
        payload.get("props", {})
        .get("pageProps", {})
        .get("mfServerSideData")
    )
    if not isinstance(mf_data, dict):
        return ""
    return "\n".join(_flatten(mf_data))


def visible_html_text(raw_html: str) -> str:
    parser = VisibleTextExtractor()
    parser.feed(raw_html)
    parser.close()
    return parser.text()


def to_page_text(raw_html: str) -> str:
    facts = facts_from_next_data(raw_html)
    visible = visible_html_text(raw_html)
    parts = [block for block in (facts, visible) if block.strip()]
    return "\n\n".join(parts).strip()


def load_fund(source: FundSource, fetched_at: str) -> dict[str, str]:
    assert_allowlisted(source.source_url)
    try:
        raw_html = fetch_html(source.source_url)
    except HTTPError as exc:
        raise FundLoadError(
            source.fund_id, f"HTTP {exc.code} for {source.source_url}"
        ) from exc
    except (URLError, TimeoutError, ValueError, OSError) as exc:
        raise FundLoadError(
            source.fund_id, f"fetch failed for {source.source_url}: {exc}"
        ) from exc

    if not raw_html.strip():
        raise FundLoadError(source.fund_id, "empty HTML; no substitute URL used")

    try:
        page_text = to_page_text(raw_html)
    except json.JSONDecodeError as exc:
        raise FundLoadError(source.fund_id, f"invalid page JSON: {exc}") from exc

    if len(page_text) < MIN_PAGE_TEXT_CHARS:
        raise FundLoadError(
            source.fund_id,
            f"page_text too short ({len(page_text)} chars); ingest failed for this fund",
        )

    return {
        "fund_id": source.fund_id,
        "fund_name": source.fund_name,
        "source_url": source.source_url,
        "raw_html": raw_html,
        "page_text": page_text,
        "fetched_at": fetched_at,
    }


def write_document(doc: dict[str, str]) -> None:
    fund_id = doc["fund_id"]
    HTML_DIR.mkdir(parents=True, exist_ok=True)
    TEXT_DIR.mkdir(parents=True, exist_ok=True)
    DOC_DIR.mkdir(parents=True, exist_ok=True)

    html_path = HTML_DIR / f"{fund_id}.html"
    text_path = TEXT_DIR / f"{fund_id}.txt"
    json_path = DOC_DIR / f"{fund_id}.json"

    html_path.write_text(doc["raw_html"], encoding="utf-8")
    text_path.write_text(doc["page_text"], encoding="utf-8")
    json_path.write_text(
        json.dumps(
            {
                "fund_id": doc["fund_id"],
                "fund_name": doc["fund_name"],
                "source_url": doc["source_url"],
                "fetched_at": doc["fetched_at"],
                "raw_html_path": str(html_path.relative_to(ROOT)).replace("\\", "/"),
                "page_text_path": str(text_path.relative_to(ROOT)).replace("\\", "/"),
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )


def run() -> list[dict[str, str]]:
    fetched_at = datetime.now(timezone.utc).date().isoformat()
    documents: list[dict[str, str]] = []
    failures: list[FundLoadError] = []

    for source in CORPUS:
        try:
            doc = load_fund(source, fetched_at)
            write_document(doc)
            documents.append(doc)
            print(f"OK {source.fund_id} ({len(doc['page_text'])} chars) {source.source_url}")
        except FundLoadError as exc:
            failures.append(exc)
            print(f"FAIL {exc}")

    if failures:
        ids = ", ".join(err.fund_id for err in failures)
        raise SystemExit(
            f"Data loading failed for: {ids}. No substitute URLs were used."
        )

    if len(documents) != len(CORPUS):
        raise SystemExit("Exit criteria not met: expected 5 page_text documents.")

    manifest = {
        "fetched_at": fetched_at,
        "funds": [
            {
                "fund_id": doc["fund_id"],
                "fund_name": doc["fund_name"],
                "source_url": doc["source_url"],
            }
            for doc in documents
        ],
    }
    (RAW_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(f"Last updated from sources: {fetched_at}")
    return documents


if __name__ == "__main__":
    run()
