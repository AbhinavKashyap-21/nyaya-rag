# Development guide

The [README](../README.md) has the short version: how to start the API and the app.

## Settings

Set these in `.env` at the root of the repository, for example:

```env
GOOGLE_API_KEY=your-gemini-api-key
NYAYA_CHROMA_DIR=./data/chroma
NYAYA_DB_PATH=./data/nyaya_rag.db
# Optional local fallback:
ENABLE_OLLAMA_FALLBACK=true
OLLAMA_MODEL=llama3.2:latest
```

`LLM_PROVIDER` is `gemini` (the default), `nvidia` or `ollama`. For questions in English, the law itself needs no model and no key. Questions in Hindi or Hinglish need a model to put them into English.

A first visit to the app plays the intro (`frontend/public/intro.html`, one file with no build step); the footer links back to it. Vite proxies `/query`, `/evals`, `/health`, `/corpus`, `/chunks`, `/crosswalk`, `/study`, `/feedback` and `/judgments` to `http://127.0.0.1:8000`.

## Ingesting the law

Place PDFs under `data/pdfs/` (`active/`, `repealed_statutes/`, `judgements/` — see [data/pdfs/README.md](../data/pdfs/README.md)) and run:

```bash
# Dry-run parser & coverage check
python -m backend.app.ingest_corpus --active-statutes-dir data/pdfs/active --repealed-statutes-dir data/pdfs/repealed_statutes --judgments-dir data/pdfs/judgements --corpus-version v2026.12 --dry-run

# Live indexing into ChromaDB + SQLite FTS5
python -m backend.app.ingest_corpus --active-statutes-dir data/pdfs/active --repealed-statutes-dir data/pdfs/repealed_statutes --judgments-dir data/pdfs/judgements --corpus-version v2026.12
```

The report warns about any sections an Act should have but the PDF didn't yield; add `--require-complete` to stop before indexing. Use a new `--corpus-version` each time you re-index, or add `--persist-dir` to build into a fresh folder and swap it in once checked.

Judgments from before neutral citations are listed in `backend/app/ingestion/older_judgments.py` and matched by file name: `1996_SCR_284.pdf` is D.K. Basu, `1973_SCR_1.pdf` is Kesavananda Bharati. They are cited by PDF page, with the judge's name where the bench split. Kesavananda is searched only when a question names it or the basic structure doctrine, so its 1,787 passages don't crowd out questions about crimes. The text comes from official copies: [CrPC](https://i4c.mha.gov.in/theme/resources/actRule/The%20Code%20of%20Criminal%20Procedure,%201973.pdf), [IPC](https://cdnbbsr.s3waas.gov.in/s3ec03a36b598abb934e4528412e5a2127/uploads/2023/09/2023091276.pdf), [D.K. Basu](https://api.sci.gov.in/jonew/judis/14580.pdf), [Kesavananda](https://api.sci.gov.in/jonew/judis/29981.pdf).

The old-to-new section mapping is read from the comparison tables printed in the BNS, BNSS and BSA PDFs. Regenerate it only when those PDFs change:

```bash
cd backend
python -m app.ingestion.build_crosswalk --active-dir ../data/pdfs/active --frontend-json ../frontend/src/lib/crosswalkData.json
```

---

## How search and answers work

- **Temporal Legal Awareness & Crosswalk Explorer**
  - Excludes `REPEALED` provisions (`IPC 1860`, `CrPC 1973`, `IEA 1872`) from active-law answers by default, while supporting explicit historical queries (`Law as of [Year]`) and an interactive **Include repealed** toggle.
  - Built-in **Criminal Law Crosswalk Explorer** mapping legacy sections to active BNS/BNSS/BSA provisions (`GET /crosswalk`).
- **Hybrid Retrieval (section-level fusion of meaning, words and titles)**
  - Combines FastEmbed dense embeddings in ChromaDB, two SQLite FTS5 keyword searches (exact section numbers and stemmed words) and section-title similarity. Every passage votes for its section, everyday words are matched to statutory ones ("cheated me" → cheating), and the top sections bring their other subsections, so the punishment arrives with the definition. A cross-encoder reranker is available with `NYAYA_ENABLE_RERANKER=true`; it is off by default because it is slow and didn't improve the scores.
- **Questions in Hindi and Hinglish**
  - `backend/app/question_language.py` spots a question that isn't in English and asks the model for an English version. It rejects one that adds a section number or loses a number. The reader sees the English (`english_question` in the response), and if there is none, nothing is searched.
- **Fail-closed citation verification**
  - Every response runs through `CitationVerifier`: unretrieved IDs, missing `[CHUNK_ID]` citations, or unentailed claims trigger a structured abstention (`NO_CORPUS_MATCH`, `MISSING_CITATIONS`, `ENTAILMENT_GUARD`, `AMBIGUOUS_QUERY`, `SYNTHESIS_TIMEOUT`, or `RATE_LIMITED`) instead of fabricating law.
- **Primary Gemini + Optional Local Ollama Fallback**
  - Uses Google Gemini (`gemini-3.5-flash-lite`) by default and can automatically fall back to local Ollama (`llama3.2:latest` via `/api/chat`) on `429` / `RESOURCE_EXHAUSTED` (or when `LLM_PROVIDER=ollama`), while keeping `CitationVerifier` fail-closed. The local model fills in a fixed form that only accepts sections search found, so it can't cite anything else.
- **Golden-Set Evaluation Suite**
  - 28 curated benchmarks across 5 categories (`single_statute`, `temporal_transition`, `multi_hop`, `historical`, `abstention`), tracking Authority Retrieval (`Recall@K`), Repealed Law Leaks, Guardrail Discipline, 2×2 Citation & Abstention Audit (`TP/FP/FN/TN`), and `p50`/`p95` latencies.

---

## Map of the code

```text
frontend/ (React 19 + TypeScript + Vite)
  ├── Composer             ──▶ POST /query (Answer | IRAC brief | Moot pack) + law-by-year timeline
  ├── AnswerPanel          ──▶ Inline clickable citations, read aloud, export, print
  ├── SourceList           ──▶ Verbatim source text + pinpoint copy (bottom sheet on phones)
  ├── ConvertView          ──▶ Old ↔ new section lookup with a word-level comparison
  ├── DrillView            ──▶ Quiz on the new section numbers, with spaced revision
  ├── StudyView            ──▶ Ingredients, problem coach, case briefs, moot opponent
  ├── CasebookView         ──▶ Saved authorities + notes, exported as a table of authorities
  ├── CommandPalette       ──▶ Ctrl/Cmd+K search across sections, history and casebook
  └── EvalModal            ──▶ Golden-Set Benchmark runner & run history

backend/app/ (FastAPI + Pydantic v2 + Google ADK)
  ├── ingestion/           ──▶ StatuteParser, JudgmentParser, ingest_corpus.py
  ├── retrieval/           ──▶ HybridLegalRetriever (ChromaDB + SQLite FTS5 + RRF + Reranker)
  ├── agents/              ──▶ NyayaResearchWorkflow, LegalResearchToolset, CitationVerifier
  ├── core/                ──▶ Settings (BaseSettings), NyayaDatabase (SQLite), security, telemetry
  └── main.py              ──▶ /query, /health, /corpus/stats, /chunks/{id}, /crosswalk, /evals, /study, /feedback, /judgments
```

---

## Checks

```bash
# Backend lint, strict type-check, and unit tests
cd backend
ruff check app tests ../evals ../scripts
mypy --config-file pyproject.toml --strict app tests ../evals/run_evals.py ../scripts/smoke_test.py ../scripts/backup_sqlite.py
pytest

# Frontend type-check & production build
cd ../frontend
npm run build

# Online SQLite backup (WAL-safe)
cd ..
python scripts/backup_sqlite.py
```
