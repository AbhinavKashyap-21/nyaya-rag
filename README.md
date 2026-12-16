# Nyaya-RAG

**Citation-Grounded Indian Case Law & Statute Research Workbench**

Nyaya-RAG is a production-hardened legal research assistant for Indian statutory transitions (**IPC 1860 / CrPC 1973 / IEA 1872** → **BNS / BNSS / BSA 2023**) and **Supreme Court of India** precedent. Every generated claim is anchored to retrieved source chunks, checked for temporal validity (post-July 1, 2024 vs. historical/repealed law), and verified fail-closed against the retrieved text before reaching the user.

---

## Live App & Demo Video

- **Live Workbench (Vercel + Render):** [nyaya-rag.vercel.app](https://nyaya-rag.vercel.app)
- **Highlight Demo (51.5s, 1080p):** [Watch / Download `nyaya-rag-live-demo.mp4`](https://github.com/AbhinavKashyap-21/nyaya-rag/releases/download/demo-v1/nyaya-rag-live-demo.mp4)
- **Full Narrated Walkthrough (5m07s, 1080p):** [Watch / Download `nyaya-rag-walkthrough-1080p.mp4`](https://github.com/AbhinavKashyap-21/nyaya-rag/releases/download/demo-v1/nyaya-rag-walkthrough-1080p.mp4)
- **Verified Benchmarks & Quality:** `3,202`-chunk corpus (`2,953` statutory + `249` Supreme Court judgment chunks) · `24/24` deterministic retrieval & temporal pass · `91.7%` Recall@5 · `91.7%` abstention accuracy · `0.0%` repealed-law leaks (`FN = 0`) · `54` passing `pytest` tests & `mypy --strict` clean.

---

## Key Capabilities

- **Temporal Legal Awareness & Crosswalk Explorer**
  - Excludes `REPEALED` provisions (`IPC 1860`, `CrPC 1973`, `IEA 1872`) from active-law answers by default, while supporting explicit historical queries (`Law as of [Year]`) and an interactive **Include repealed** toggle.
  - Built-in **Criminal Law Crosswalk Explorer** mapping legacy sections to active BNS/BNSS/BSA provisions (`GET /crosswalk`).
- **Hybrid Retrieval (Dense + SQLite FTS5 + Cross-Encoder Reranking)**
  - Combines FastEmbed dense embeddings in ChromaDB with a persistent SQLite FTS5 lexical index (with `search_aliases` for exact section numbers like `63(4)` and neutral citations like `2020:INSC:453`), fused via Reciprocal Rank Fusion (RRF) and cross-encoder reranking.
- **Fail-Closed Citation Verification & Zero-Hallucination Guard**
  - Every response runs through `CitationVerifier`: unretrieved IDs, missing `[CHUNK_ID]` citations, or unentailed claims trigger a structured abstention (`NO_CORPUS_MATCH`, `MISSING_CITATIONS`, `ENTAILMENT_GUARD`, `AMBIGUOUS_QUERY`, `SYNTHESIS_TIMEOUT`, or `RATE_LIMITED`) instead of fabricating law.
- **Law-Student Workbench & Study Modes**
  - **Three output modes:** `Research`, `IRAC Brief`, and `Moot Pack`.
  - **Clean legal citation pills:** Renders readable citations (`BNSS s. 35(1)`, `IPC s. 420 (Repealed)`, `2020 INSC 453, ¶ 73`) with click-to-inspect verbatim source drawers, one-click pinpoint citation copy, and Markdown brief export.
- **Primary Gemini + Optional Local Ollama Fallback**
  - Uses Google Gemini (`gemini-3.5-flash-lite`) by default and can automatically fall back to local Ollama (`llama3.2:latest` via `/api/chat`) on `429` / `RESOURCE_EXHAUSTED` (or when `LLM_PROVIDER=ollama`), while keeping `CitationVerifier` fail-closed.
- **Golden-Set Evaluation Suite**
  - 24 curated benchmarks across 5 categories (`single_statute`, `temporal_transition`, `multi_hop`, `historical`, `abstention`), tracking Authority Retrieval (`Recall@K`), Repealed Law Leaks, Guardrail Discipline, 2×2 Citation & Abstention Audit (`TP/FP/FN/TN`), and `p50`/`p95` latencies.

---

## Architecture

```text
frontend/ (React 18 + TypeScript + Vite)
  ├── QueryWorkbench       ──▶ POST /query (Research | IRAC Brief | Moot Pack)
  ├── AnswerPanel          ──▶ Inline clickable citations + Export Brief
  ├── ChunkInspector       ──▶ Authorities (verbatim text + pinpoint copy) & Trace
  ├── CrosswalkModal       ──▶ Legacy ↔ Active Criminal Law Crosswalk Explorer
  └── EvalModal            ──▶ Golden-Set Benchmark runner & run history

backend/app/ (FastAPI + Pydantic v2 + Google ADK)
  ├── ingestion/           ──▶ StatuteParser, JudgmentParser, ingest_corpus.py
  ├── retrieval/           ──▶ HybridLegalRetriever (ChromaDB + SQLite FTS5 + RRF + Reranker)
  ├── agents/              ──▶ NyayaResearchWorkflow, LegalResearchToolset, CitationVerifier
  ├── core/                ──▶ Settings (BaseSettings), NyayaDatabase (SQLite), security, telemetry
  └── main.py              ──▶ /query, /health, /corpus/stats, /chunks/{id}, /crosswalk, /evals
```

---

## Quick Start (Local Development)

### 1. Backend Setup

```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
# macOS/Linux:
# source .venv/bin/activate

pip install -e ".[dev]"
```

Set environment variables (for example in `.env` at the repo root):

```env
GOOGLE_API_KEY=your-gemini-api-key
NYAYA_CHROMA_DIR=./data/chroma
NYAYA_DB_PATH=./data/nyaya_rag.db
# Optional local fallback:
ENABLE_OLLAMA_FALLBACK=true
OLLAMA_MODEL=llama3.2:latest
```

Start the FastAPI server from the repository root:

```bash
uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000 --reload
```

### 2. Frontend Setup

```bash
cd frontend
npm install
npm run dev -- --port 5173
```

Open `http://localhost:5173`. Vite proxies `/query`, `/evals`, `/health`, `/corpus`, `/chunks`, and `/crosswalk` to `http://127.0.0.1:8000`.

### 3. Ingesting Bare Acts & Supreme Court Judgments

Place PDFs under `data/pdfs/` (`active/`, `repealed_statutes/`, `judgements/` — see [data/pdfs/README.md](data/pdfs/README.md)) and run:

```bash
# Dry-run parser & coverage check
python -m backend.app.ingest_corpus --active-statutes-dir data/pdfs/active --repealed-statutes-dir data/pdfs/repealed_statutes --judgments-dir data/pdfs/judgements --corpus-version v2026.12 --dry-run

# Live indexing into ChromaDB + SQLite FTS5
python -m backend.app.ingest_corpus --active-statutes-dir data/pdfs/active --repealed-statutes-dir data/pdfs/repealed_statutes --judgments-dir data/pdfs/judgements --corpus-version v2026.12
```

---

## Verification & Quality Checks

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

---

## Disclaimer

Nyaya-RAG is an AI-assisted legal research and citation-grounding workbench built for informational and academic study purposes. It does not constitute formal legal advice.

Created by **Abhinav Kashyap**.
