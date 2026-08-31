"""CLI to test backend retrieval (Phase 6a — no LLM).

  C:\\Users\\Sharan\\anaconda3\\python.exe code\\retrieval\\cli.py "your question"
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CODE_DIR = ROOT / "code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from retrieval.retrieve import retrieve  # noqa: E402

PREVIEW = 280


def print_result(result) -> None:
    print(f"status:    {result.status}")
    print(f"fund_id:   {result.fund_id}")
    print(f"message:   {result.message}")
    if not result.hits:
        return
    print(f"hits:      {len(result.hits)}")
    for index, hit in enumerate(result.hits, start=1):
        preview = " ".join(hit.text.split())[:PREVIEW]
        print(f"\n[{index}] {hit.chunk_id}  dist={hit.distance:.4f}")
        print(f"    fund:   {hit.fund_name} ({hit.fund_id})")
        print(f"    source: {hit.source_url}")
        print(f"    updated:{hit.fetched_at}")
        print(f"    text:   {preview}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Query groww_hdfc_faq Chroma store")
    parser.add_argument("question", nargs="+", help="factual fund question")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("-k", type=int, default=5, help="top-k (default 5)")
    args = parser.parse_args()
    question = " ".join(args.question)
    result = retrieve(question, top_k=args.k)
    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
        return
    print_result(result)


if __name__ == "__main__":
    main()
