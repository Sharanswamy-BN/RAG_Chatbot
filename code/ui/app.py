"""Streamlit FAQ UI (architecture 5d). Query via chat; retrieval + grounded answer."""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
CODE_DIR = ROOT / "code"
if str(CODE_DIR) not in sys.path:
    sys.path.insert(0, str(CODE_DIR))

from config.settings import load_env  # noqa: E402

load_env()

EXAMPLES = [
    (
        "Expense ratio — Large Cap",
        "What is the expense ratio of HDFC Large Cap Fund Direct Growth?",
    ),
    (
        "ELSS lock-in",
        "What is the ELSS lock-in for HDFC ELSS Tax Saver?",
    ),
    (
        "Minimum SIP — Small Cap",
        "What is the minimum SIP for HDFC Small Cap Fund Direct Growth?",
    ),
]

GROWW_GREEN = "#00B852"
GROWW_DARK = "#1B1B1B"
GROWW_BG = "#F6F8F6"


def _inject_css() -> None:
    st.markdown(
        f"""
<style>
    .stApp {{ background-color: {GROWW_BG}; }}
    .groww-header {{
        background: {GROWW_GREEN};
        color: #fff;
        padding: 1rem 1.25rem;
        border-radius: 12px;
        margin-bottom: 0.75rem;
        font-weight: 700;
        font-size: 1.35rem;
        letter-spacing: 0.02em;
    }}
    .welcome {{
        color: {GROWW_DARK};
        font-size: 1.05rem;
        margin-bottom: 0.25rem;
    }}
    .disclaimer {{
        color: #0B6E4F;
        font-weight: 600;
        margin-bottom: 0.75rem;
    }}
    div.stButton > button {{
        background-color: #E8FFF3;
        color: {GROWW_DARK};
        border: 1px solid {GROWW_GREEN};
        border-radius: 20px;
    }}
    div.stButton > button:hover {{
        background-color: {GROWW_GREEN};
        color: #fff;
    }}
</style>
""",
        unsafe_allow_html=True,
    )


@st.cache_resource(show_spinner="Loading retrieval index...")
def _warm_stack():
    from config.embed_model import get_model
    from config.vector_store import get_collection

    get_model()
    get_collection()
    return True


def _run_query(question: str) -> str:
    from retrieval.answer import answer_question

    payload = answer_question(question)
    return payload["answer"]


def main() -> None:
    st.set_page_config(page_title="Groww HDFC FAQ", page_icon="G", layout="centered")
    _inject_css()
    _warm_stack()

    st.markdown('<div class="groww-header">Groww · HDFC fund FAQ</div>', unsafe_allow_html=True)
    st.markdown(
        '<p class="welcome">Welcome — Ask factual questions about 5 HDFC Direct Growth funds on Groww.</p>',
        unsafe_allow_html=True,
    )
    st.markdown(
        '<p class="disclaimer">Facts-only. No investment advice.</p>',
        unsafe_allow_html=True,
    )

    if "messages" not in st.session_state:
        st.session_state.messages = []
    if "pending" not in st.session_state:
        st.session_state.pending = None

    cols = st.columns(3)
    for col, (label, question) in zip(cols, EXAMPLES):
        if col.button(label, use_container_width=True):
            st.session_state.pending = question

    for item in st.session_state.messages:
        with st.chat_message(item["role"]):
            st.markdown(item["content"])

    typed = st.chat_input("Ask a factual fund question...")
    question = st.session_state.pending or typed
    if st.session_state.pending:
        st.session_state.pending = None

    if question:
        st.session_state.messages.append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        with st.chat_message("assistant"):
            with st.spinner("Looking up Groww fund facts..."):
                answer = _run_query(question)
            st.markdown(answer)
        st.session_state.messages.append({"role": "assistant", "content": answer})


if __name__ == "__main__":
    main()
