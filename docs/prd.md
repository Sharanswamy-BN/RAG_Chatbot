# PRD: Groww HDFC Mutual Fund FAQ Chatbot (RAG Prototype)

**Status:** Draft  
**Type:** Working prototype / hobby RAG test  
**Owner:** PM  
**Source of truth:** `docs/problemstatement.txt`

---

## 1. Problem

Users looking up HDFC mutual funds on Groww often need a few factual answers (expense ratio, SIP minimum, exit load, lock-in, riskometer, how to download a statement). Today they must scan long fund pages. We want a **facts-only** chatbot that answers from **five official Groww pages only**, with a citation every time.

This is a **prototype to test RAG**, not a production advice product.

---

## 2. Goals

| Goal | Success looks like |
|------|--------------------|
| Answer factual fund FAQs from the 5-page corpus | Correct answer + one Groww citation link |
| Stay facts-only | No buy/sell/portfolio advice |
| Stay transparent | ≤3 sentences; show last-updated from sources |
| Stay safe | No PII stored; no unofficial blogs; no computed returns |
| Prove a simple RAG loop | Ingest → chunk → embed → Chroma → retrieve → Mistral → Streamlit UI |

**Non-goals:** comparison tools, return calculators, live portfolio, login, more AMCs/funds, production hardening.

---

## 3. User & job-to-be-done

**User:** Someone researching HDFC Direct Growth funds on Groww.

**Job:** “Give me the official fact from Groww for this fund question, with a link I can check.”

---

## 4. Scope

### In scope — corpus (only these URLs)

| Category | Fund | URL |
|----------|------|-----|
| Large-cap | HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| Flexi-cap | HDFC Flexi Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| ELSS | HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| Small-cap | HDFC Small Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-small-cap-fund-direct-growth |
| Hybrid | HDFC Balanced Advantage Fund Direct Growth | https://groww.in/mutual-funds/hdfc-balanced-advantage-fund-direct-growth |

**Website:** groww.in · **AMC:** HDFC · **Nothing beyond these five links.**

### In scope — product

- FAQ assistant for factual queries, e.g. expense ratio, ELSS lock-in, minimum SIP, exit load, riskometer/benchmark, how to download a capital-gains statement.
- One clear citation link on every answer.
- Polite refusal for opinionated / portfolio questions, plus a relevant educational link (from the allowed corpus or Groww public help if it is already on those pages; otherwise refuse without extra sources).
- Tiny UI: welcome line, 3 example questions, note: **“Facts-only. No investment advice.”**
- Groww-inspired colors, Streamlit.

### Out of scope

- Any other URL, AMC, fund, blog, or app-backend screenshot.
- PII: PAN, Aadhaar, account numbers, OTPs, emails, phone numbers (do not accept or store).
- Performance claims: do not compute or compare returns; if asked, point to the official factsheet **via the in-scope page**, do not invent numbers.
- Investment advice (“Should I buy/sell?”, “Which fund is best for me?”).

---

## 5. Product requirements

### P0 — Must have

1. **Corpus lock:** ingest only the five URLs above.
2. **Facts-only answers:** ≤3 sentences.
3. **Citation:** every answer includes one Groww source link.
4. **Freshness line:** `Last updated from sources: <date>`.
5. **Advice refusal:** opinion / allocation / buy-sell → polite facts-only message + educational link, no recommendation.
6. **PII refusal:** if the user pastes PAN/Aadhaar/account/OTP/email/phone, do not store; ask them not to share personal data.
7. **Returns refusal:** no computed/compared returns.
8. **UI:** Streamlit, Groww-like colors, welcome + 3 example questions + facts-only disclaimer.

### P1 — Prototype RAG pipeline

| Stage | Choice |
|-------|--------|
| Ingestion | Fetch the 5 Groww pages (public HTML / text) |
| Chunking | Split page text into retrieval chunks |
| Embeddings | `sentence-transformers/all-MiniLM-L6-v2` (Hugging Face, free/lightweight) |
| Vector store | ChromaDB |
| Query | Embed question with the same model → retrieve top chunks |
| LLM | Mistral API |
| Answer | Grounded on retrieved chunks only; cite source URL |

### Example questions (UI chips)

1. What is the expense ratio of HDFC Large Cap Fund Direct Growth?
2. What is the ELSS lock-in for HDFC ELSS Tax Saver?
3. What is the minimum SIP for HDFC Small Cap Fund Direct Growth?

---

## 6. Constraints (non-negotiable)

- **Public sources only.** No app backend screenshots; no third-party blogs.
- **No PII.**
- **No performance claims** (no DIY return math).
- **Clarity:** short answers + source date.
- **Hobby prototype** — keep the stack light (MiniLM + Chroma + Mistral + Streamlit).

---

## 7. Edge cases to test

| Case | Expected behavior |
|------|-------------------|
| Question about a fund **not** in the 5 pages | “I only have facts for these five HDFC funds on Groww” + list them |
| Ambiguous fund (“expense ratio?” with no fund name) | Ask which of the 5 funds |
| Buy/sell / “best fund for me” | Refuse advice; offer facts + educational link |
| Returns / “which performed better” | Do not compute; point to factsheet on the in-scope page |
| PII pasted | Do not store; warn and continue without using that data |
| Question not on the pages (e.g. tax filing steps beyond the page) | Say it’s not in the corpus; cite closest page if any |
| Hallucinated number not in chunks | Must not invent; say data not found on source page |
| Empty / gibberish query | Ask for a factual fund question |
| Citation missing | Fail the test — every answer must have one link |
| Answer > 3 sentences | Fail the test |

---

## 8. UX sketch

```
[ Groww-green header ]

Welcome — Ask factual questions about 5 HDFC Direct Growth funds on Groww.
Facts-only. No investment advice.

[ Example ] Expense ratio — Large Cap
[ Example ] ELSS lock-in
[ Example ] Minimum SIP — Small Cap

[ Chat ]
User: Exit load of HDFC Flexi Cap Direct Growth?
Bot:  … ≤3 sentences …
     Source: https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth
     Last updated from sources: YYYY-MM-DD
```

---

## 9. Success criteria (prototype done)

- [ ] Five pages ingested into Chroma with MiniLM embeddings.
- [ ] Retrieve → Mistral answers grounded in chunks.
- [ ] Streamlit UI with Groww-like colors, welcome, 3 examples, disclaimer.
- [ ] Every happy-path answer: ≤3 sentences, 1 citation, last-updated line.
- [ ] Advice, PII, and returns cases handled as specified.
- [ ] Edge-case checklist above run at least once.

---

## 10. Open questions (optional later)

- How often to re-ingest pages (manual vs scheduled).
- Exact Groww hex colors to copy.
- Whether “educational link” on advice-refusal must still be one of the 5 URLs only (recommended: **yes**, stay inside corpus).
