# Groww HDFC Fund FAQ Bot

A Retrieval-Augmented Generation (RAG) chatbot that answers factual questions about 5 HDFC
mutual funds listed on Groww.in. Built with MiniLM embeddings + ChromaDB + the Mistral API +
a Streamlit UI.

## Features

- Answers facts-only questions about 5 HDFC Direct Growth funds (source-allowlisted to Groww)
- Every answer is grounded in a retrieved chunk and carries a citation
- Pre-retrieval guards reject PII, investment-advice, and return-comparison prompts
- No investment advice, no PII storage, answers capped at 3 sentences

## Run locally

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt

# copy .env.example to .env and paste your MISTRAL_API_KEY

streamlit run code/ui/app.py
# open http://localhost:8501
```

## Deploy to Streamlit Community Cloud (free)

1. Push this repository to GitHub.
2. Go to https://share.streamlit.io and click **"Get started"** -> sign in with GitHub.
3. Click **"New app"** -> select your repo.
4. Set **Main file path** to `code/ui/app.py`.
5. Click **"Advanced settings"** and add a secret environment variable:
   - Name: `MISTRAL_API_KEY`
   - Value: (your Mistral API key)
6. Click **Deploy**. Your app goes live at a public `*.streamlit.app` URL.

No `HF_TOKEN` is required — the MiniLM model downloads automatically on first run.

> Note: the `data/` directory (chunks, embeddings, ChromaDB) is committed because it is
> pre-computed and needed at runtime. `.env` is git-ignored and never committed — the API key
> is provided via the Streamlit Cloud secret.

## Project layout

```
code/
  config/      corpus allowlist, embedding model, ChromaDB settings, env loader
  ingest/      one-time data pipeline: load -> chunk -> embed -> store
  retrieval/   query pipeline: guards -> retrieve -> generate (Mistral)
  ui/          Streamlit app (entry point)
data/
  raw/         fetched Groww pages + extracted text
  chunks/      chunked passages (2,133 total)
  embeddings/  MiniLM embedding vectors
  vector_db/   ChromaDB collection
docs/          PRD + architecture docs
```
