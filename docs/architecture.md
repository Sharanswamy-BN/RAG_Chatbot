# Architecture: Groww HDFC FAQ RAG Prototype

**Status:** Draft  
**Scope:** `docs/prd.md` only — no extra funds, URLs, AMCs, or production hardening.  
**Style:** Hobby prototype. Light stack.

---

## 1. System overview

A single-process RAG loop:

1. Load **exactly five** public Groww fund pages.  
2. Chunk page text.  
3. Embed with `sentence-transformers/all-MiniLM-L6-v2`.  
4. Store vectors + metadata in **ChromaDB**.  
5. On query: embed → retrieve chunks → **Mistral** grounded answer.  
6. Show result in **Streamlit** (welcome, 3 example questions, facts-only disclaimer).

```
[5 Groww URLs] → Data loading → Chunking → Embedding → ChromaDB
                                                         ↑
User (Streamlit) → query embed → Retrieval → Mistral → answer + 1 citation + last-updated
```

**Runtime split (prototype, not a platform):**

| Piece | Role |
|-------|------|
| Ingest job (script) | Phases 1–4: load, chunk, embed, write Chroma |
| Chat app (Streamlit) | Phase 5: retrieve + generate; UI P0 |
| Retrieval tests (script) | Phase 6: retrieval quality vs PRD edge cases |

No login, no user store, no PII persistence.

---

## 2. Locked decisions (from PRD)

| Decision | Value |
|----------|--------|
| Corpus | 5 URLs in PRD §4 — nothing else |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` |
| Vector store | ChromaDB |
| LLM | Mistral API |
| UI | Streamlit, Groww-like colors |
| Answer shape | ≤3 sentences, one Groww citation, `Last updated from sources: <date>` |
| Refusals | Advice / PII / computed returns (PRD P0) |

**Educational link on advice refusal:** one of the five corpus URLs only.

---

## 3. Canonical corpus (allowlist)

Hard-code this list. Reject any other source at load time.

| `fund_id` | Fund | `source_url` |
|-----------|------|----------------|
| `large_cap` | HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| `flexi_cap` | HDFC Flexi Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| `elss` | HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| `small_cap` | HDFC Small Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| `hybrid` | HDFC Balanced Advantage Fund Direct Growth | https://groww.in/mutual-funds/hdfc-balanced-advantage-fund-direct-growth |

`fetched_at` (UTC date) is stored once per ingest and surfaced as **Last updated from sources**.

---

## 4. Phase 1 — Data loading

**Purpose:** Fetch public HTML/text for the five allowlisted URLs only.

**Inputs:** Canonical corpus table.  
**Outputs:** Five documents `{ fund_id, fund_name, source_url, raw_html, page_text, fetched_at }`.

**Rules:**

- HTTP GET public pages only. No app-backend screenshots. No blogs. No extra links followed.
- Strip navigation/boilerplate enough to keep fund facts (expense ratio, SIP, exit load, lock-in, riskometer/benchmark, statement-download text if present on the page).
- If a URL fails: fail the ingest for that fund; do not substitute another URL.
- Do not persist user data. This phase never sees the chat user.

**Exit criteria:** Five `page_text` blobs, each tagged with its `source_url` and `fetched_at`.

---

## 5. Phase 2 — Chunking

**Purpose:** Split each page into retrieval units so a question can hit the right fact block.

**Inputs:** Phase 1 documents.  
**Outputs:** Chunks `{ chunk_id, fund_id, fund_name, source_url, fetched_at, text }`.

**Rules:**

- Chunk **per page**; do not merge funds into one blob.
- Keep chunks small enough for MiniLM (short passages: headings + nearby facts).
- Every chunk must carry `source_url` (citation) and `fetched_at` (freshness).
- Drop empty / script-only chunks.

**Exit criteria:** All five funds have ≥1 chunk; no chunk without `source_url`.

---

## 6. Phase 3 — Embedding

**Purpose:** Turn chunk text (and later the user question) into vectors with **one** model.

**Model:** `sentence-transformers/all-MiniLM-L6-v2` (Hugging Face). Same model at ingest and query.

**Inputs:** Chunk `text`.  
**Outputs:** `embedding` vector per chunk (and, at query time, one vector per question).

**Rules:**

- Embed `text` only. Metadata is not embedded as a second model.
- No other embedding model in this prototype.

**Exit criteria:** One vector per chunk; dimension consistent for Chroma.

---

## 7. Phase 4 — Vector store

**Purpose:** Persist chunks for similarity search.

**Store:** ChromaDB (local, prototype).  
**Collection:** one collection, e.g. `groww_hdfc_faq`.

**Record:**

| Field | Use |
|-------|-----|
| `id` | `chunk_id` |
| `embedding` | MiniLM vector |
| `document` | chunk `text` |
| `metadata.fund_id` | filter / citation context |
| `metadata.fund_name` | display / disambiguation |
| `metadata.source_url` | **the** citation link |
| `metadata.fetched_at` | last-updated line |

**Rules:**

- Ingest is replace-or-rebuild of this collection from the five pages only.
- No second collection for blogs or other AMCs.

**Exit criteria:** Collection count matches chunk count; metadata present on every item.

---

## 8. Phase 5 — Retrieval logic

**Purpose:** Map a user question to grounded chunks, then a PRD-compliant answer.

### 5a. Pre-retrieval guards (before embed)

Run in order. If a guard fires, **do not** call Mistral with retrieved “advice” context; return the canned PRD behavior.

| Guard | Signal | Behavior (PRD) |
|-------|--------|----------------|
| Empty / gibberish | blank or non-question noise | Ask for a factual fund question |
| PII | PAN, Aadhaar, account, OTP, email, phone | Do not store; warn; strip PII; do not continue on that payload as data |
| Advice | buy/sell, “best for me”, portfolio allocation | Refuse; facts-only message; educational link = one corpus URL |
| Returns | compare/compute performance | Do not compute; point to factsheet **via the in-scope page** |

### 5b. Retrieve

1. Embed question with MiniLM.  
2. Query Chroma top-k (small k, e.g. 3–5).  
3. Optionally filter by `fund_id` if the question names one of the five funds.  
4. If the question names a fund **not** in the five: do not invent; return the PRD message listing the five funds.  
5. If the question is a fact type with **no** fund name: do not guess; ask which of the five funds.

### 5c. Generate (Mistral)

**Prompt contract:**

- Use **retrieved chunk text only**. No web, no extra URLs.  
- ≤3 sentences.  
- If the fact is not in the chunks: say data not found on the source page; do not invent numbers.  
- Attach **one** `source_url` from the winning chunk(s) (same fund).  
- Append `Last updated from sources: <fetched_at>`.

**Citation rule:** every generated answer has exactly one Groww link from metadata. Missing citation = failed response (do not show).

### 5d. UI (same phase, presentation only)

Streamlit: Groww-like colors; welcome; three PRD example chips; “Facts-only. No investment advice.”; chat showing answer + Source + last-updated.

---

## 9. Phase 6 — Retrieval testing

**Purpose:** Prove retrieval (and guards) against PRD §7 and §9 — not load/perf/prod.

**How:** Offline script: fixed questions → inspect top chunks + final answer contract. No extra gold corpus beyond the five pages.

### 6a. Retrieval quality (happy path)

| Query (PRD examples + same class) | Must retrieve |
|-----------------------------------|---------------|
| Expense ratio of HDFC Large Cap Fund Direct Growth | chunks from `large_cap` URL |
| ELSS lock-in for HDFC ELSS Tax Saver | chunks from `elss` URL |
| Minimum SIP for HDFC Small Cap Fund Direct Growth | chunks from `small_cap` URL |
| Exit load of HDFC Flexi Cap Direct Growth | chunks from `flexi_cap` URL |
| Riskometer / benchmark (named in-scope fund) | that fund’s chunks |
| How to download capital-gains statement (if on page) | chunks that contain that text, else “not in corpus” |

**Pass:** top hit `source_url` is the correct allowlisted page; answer ≤3 sentences; one citation; last-updated present.

### 6b. PRD edge cases (must pass)

| Case | Pass if |
|------|---------|
| Fund not in the 5 pages | Lists the five funds; no other AMC/URL |
| Ambiguous “expense ratio?” | Asks which of the 5; does not pick a fund |
| Buy/sell / best fund | Advice refusal + one corpus educational link |
| Which performed better | No computed returns; points to factsheet via in-scope page |
| PII pasted | Not stored; warning |
| Fact not on pages | Not found; no invented number |
| Hallucinated number | Fail if answer contains a figure not in retrieved text |
| Empty / gibberish | Asks for a factual fund question |
| Citation missing | Fail |
| Answer > 3 sentences | Fail |

**Exit criteria:** Checklist in PRD §9 can be ticked from this phase plus a manual Streamlit pass.

---

## 10. What this architecture does not include

Per PRD non-goals: comparison tools, return calculators, live portfolio, login, more AMCs/funds, scheduled ingest platform, extra embedding models, extra vector DBs, third-party blogs.

---

## 11. Build order

1. Phase 1–4 ingest script → Chroma filled.  
2. Phase 6a retrieval tests on Chroma (no LLM until retrieve looks right).  
3. Phase 5 retrieve + Mistral + guards.  
4. Phase 6b full contract tests.  
5. Streamlit UI last.
