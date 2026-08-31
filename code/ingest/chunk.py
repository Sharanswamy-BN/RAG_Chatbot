"""Phase 2 — Chunking.

Split each Phase 1 page into MiniLM-sized passages.
Never merge funds. Every chunk keeps source_url and fetched_at.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE_DIR = ROOT / "code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from config.corpus import CORPUS, ALLOWED_FUND_IDS, assert_allowlisted  # noqa: E402

DOC_DIR = ROOT / "data" / "raw" / "documents"
TEXT_DIR = ROOT / "data" / "raw" / "text"
CHUNKS_DIR = ROOT / "data" / "chunks"

# all-MiniLM-L6-v2 max is 256 tokens; short passages stay well under that.
MAX_CHUNK_CHARS = 900
MIN_CHUNK_CHARS = 40
OVERLAP_CHARS = 120

FACT_LINE_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_\[\].]*:\s")
SECTION_RE = re.compile(r"^([A-Za-z_][A-Za-z0-9_]*)")
SCRIPT_HINTS = (
    "<script",
    "</script",
    "function(",
    "window.",
    "document.",
    "typeof ",
    "webpack",
)


class ChunkError(Exception):
    pass


def load_phase1_document(fund_id: str) -> dict[str, str]:
    meta_path = DOC_DIR / f"{fund_id}.json"
    text_path = TEXT_DIR / f"{fund_id}.txt"
    if not meta_path.exists() or not text_path.exists():
        raise ChunkError(
            f"{fund_id}: missing Phase 1 outputs (run code/ingest/load.py first)"
        )
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    source_url = meta.get("source_url") or ""
    assert_allowlisted(source_url)
    page_text = text_path.read_text(encoding="utf-8")
    return {
        "fund_id": meta["fund_id"],
        "fund_name": meta["fund_name"],
        "source_url": source_url,
        "fetched_at": meta["fetched_at"],
        "page_text": page_text,
    }


def top_section(line: str) -> str:
    key = line.split(":", 1)[0]
    match = SECTION_RE.match(key)
    return match.group(1) if match else "facts"


def is_script_or_empty(text: str) -> bool:
    stripped = text.strip()
    if len(stripped) < MIN_CHUNK_CHARS:
        return True
    lower = stripped.lower()
    return any(hint in lower for hint in SCRIPT_HINTS)


def pack_text(text: str, max_chars: int, overlap: int) -> list[str]:
    text = text.strip()
    if not text:
        return []
    if len(text) <= max_chars:
        return [text]

    pieces: list[str] = []
    start = 0
    while start < len(text):
        end = min(start + max_chars, len(text))
        if end < len(text):
            cut = text.rfind("\n", start, end)
            if cut <= start:
                cut = text.rfind(" ", start, end)
            if cut > start:
                end = cut
        piece = text[start:end].strip()
        if piece:
            pieces.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return pieces


def merge_nearby_facts(
    sections: list[tuple[str, str]], max_chars: int
) -> list[tuple[str, str]]:
    """Keep headings with nearby facts; only split when a block is too large for MiniLM."""
    merged: list[tuple[str, str]] = []
    buffer_parts: list[str] = []
    buffer_len = 0

    def flush_buffer() -> None:
        nonlocal buffer_parts, buffer_len
        if buffer_parts:
            merged.append(("fund_facts", "\n".join(buffer_parts)))
        buffer_parts = []
        buffer_len = 0

    for name, body in sections:
        body = body.strip()
        if not body:
            continue
        if len(body) > max_chars // 2:
            flush_buffer()
            merged.append((name, body))
            continue
        extra = len(body) + 1
        if buffer_parts and buffer_len + extra > max_chars:
            flush_buffer()
        buffer_parts.append(body)
        buffer_len += extra
    flush_buffer()
    return merged


def split_page_sections(page_text: str) -> list[tuple[str, str]]:
    """Group flattened facts by top-level key; leftover lines are page prose."""
    sections: list[tuple[str, list[str]]] = []
    current_name = ""
    current_lines: list[str] = []
    prose_lines: list[str] = []

    def flush_facts() -> None:
        nonlocal current_name, current_lines
        if current_lines:
            sections.append((current_name or "facts", current_lines))
        current_name = ""
        current_lines = []

    for raw_line in page_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if FACT_LINE_RE.match(line):
            name = top_section(line)
            if current_lines and name != current_name:
                flush_facts()
            current_name = name
            current_lines.append(line)
        else:
            if current_lines:
                flush_facts()
            prose_lines.append(line)

    flush_facts()
    if prose_lines:
        sections.append(("page_text", prose_lines))
    grouped = [(name, "\n".join(lines)) for name, lines in sections]
    return merge_nearby_facts(grouped, MAX_CHUNK_CHARS)


def heading(fund_name: str, section: str) -> str:
    label = section.replace("_", " ")
    return f"{fund_name}\n{label}"


def chunk_page(doc: dict[str, str]) -> list[dict[str, str]]:
    fund_id = doc["fund_id"]
    if fund_id not in ALLOWED_FUND_IDS:
        raise ChunkError(f"rejected fund_id (not in corpus): {fund_id}")
    assert_allowlisted(doc["source_url"])

    chunks: list[dict[str, str]] = []
    seq = 0
    for section, body in split_page_sections(doc["page_text"]):
        prefix = heading(doc["fund_name"], section)
        budget = max(MAX_CHUNK_CHARS - len(prefix) - 2, MIN_CHUNK_CHARS)
        for piece in pack_text(body, budget, OVERLAP_CHARS):
            text = f"{prefix}\n{piece}".strip()
            if is_script_or_empty(text):
                continue
            seq += 1
            chunks.append(
                {
                    "chunk_id": f"{fund_id}_{seq:04d}",
                    "fund_id": fund_id,
                    "fund_name": doc["fund_name"],
                    "source_url": doc["source_url"],
                    "fetched_at": doc["fetched_at"],
                    "text": text,
                }
            )
    return chunks


def write_chunks(fund_id: str, chunks: list[dict[str, str]]) -> Path:
    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    path = CHUNKS_DIR / f"{fund_id}.jsonl"
    with path.open("w", encoding="utf-8") as handle:
        for chunk in chunks:
            handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")
    return path


def validate(all_chunks: dict[str, list[dict[str, str]]]) -> None:
    missing = [item.fund_id for item in CORPUS if not all_chunks.get(item.fund_id)]
    if missing:
        raise ChunkError(
            f"Exit criteria failed: funds with no chunks: {', '.join(missing)}"
        )
    for fund_id, chunks in all_chunks.items():
        for chunk in chunks:
            if not chunk.get("source_url"):
                raise ChunkError(f"{chunk.get('chunk_id')}: missing source_url")
            assert_allowlisted(chunk["source_url"])
            if chunk["fund_id"] != fund_id:
                raise ChunkError(f"{chunk['chunk_id']}: merged across funds")
            if not chunk.get("fetched_at"):
                raise ChunkError(f"{chunk['chunk_id']}: missing fetched_at")


def run() -> dict[str, list[dict[str, str]]]:
    by_fund: dict[str, list[dict[str, str]]] = {}
    combined: list[dict[str, str]] = []

    for source in CORPUS:
        doc = load_phase1_document(source.fund_id)
        chunks = chunk_page(doc)
        write_chunks(source.fund_id, chunks)
        by_fund[source.fund_id] = chunks
        combined.extend(chunks)
        print(
            f"OK {source.fund_id}: {len(chunks)} chunks from {source.source_url}"
        )

    validate(by_fund)

    CHUNKS_DIR.mkdir(parents=True, exist_ok=True)
    all_path = CHUNKS_DIR / "all.jsonl"
    with all_path.open("w", encoding="utf-8") as handle:
        for chunk in combined:
            handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    manifest = {
        "chunk_count": len(combined),
        "max_chunk_chars": MAX_CHUNK_CHARS,
        "funds": [
            {
                "fund_id": source.fund_id,
                "source_url": source.source_url,
                "chunk_count": len(by_fund[source.fund_id]),
                "chunks_path": f"data/chunks/{source.fund_id}.jsonl",
            }
            for source in CORPUS
        ],
    }
    (CHUNKS_DIR / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(f"Total chunks: {len(combined)}")
    print("Exit criteria: all five funds have >=1 chunk; every chunk has source_url.")
    return by_fund


if __name__ == "__main__":
    run()
