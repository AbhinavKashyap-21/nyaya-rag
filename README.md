# Nyaya-RAG

**Citation-Grounded Indian Case Law & Statute Research Workbench**

Nyaya-RAG is a production-hardened legal research assistant for Indian statutory transitions (**IPC 1860 / CrPC 1973 / IEA 1872** → **BNS / BNSS / BSA 2023**) and **Supreme Court of India** precedent. Every generated claim is anchored to retrieved source chunks, checked for temporal validity (post-July 1, 2024 vs. historical/repealed law), and verified fail-closed against the retrieved text before reaching the user.

---

## Live App & Demo Video

- **Live Workbench (Vercel + Render):** [nyaya-rag.vercel.app](https://nyaya-rag.vercel.app)
- **Demo film (66 seconds):** [Watch `nyaya-rag-film.mp4`](https://github.com/AbhinavKashyap-21/nyaya-rag/releases/download/demo-v2/nyaya-rag-film.mp4)
- **Narrated walkthrough of the first version (5 minutes):** [Watch `nyaya-rag-walkthrough-1080p.mp4`](https://github.com/AbhinavKashyap-21/nyaya-rag/releases/download/demo-v1/nyaya-rag-walkthrough-1080p.mp4). The app has changed a lot since.
- **Verified Benchmarks & Quality:** `6,715`-chunk corpus (`4,632` statutory + `2,083` Supreme Court judgment chunks) · search puts the right section in the first five for `73` of 100 everyday questions it had never seen ([details](#search-accuracy)) · `115` passing `pytest` tests & `mypy --strict` clean.

---

## Key Capabilities

- **Temporal Legal Awareness & Crosswalk Explorer**
  - Excludes `REPEALED` provisions (`IPC 1860`, `CrPC 1973`, `IEA 1872`) from active-law answers by default, while supporting explicit historical queries (`Law as of [Year]`) and an interactive **Include repealed** toggle.
  - Built-in **Criminal Law Crosswalk Explorer** mapping legacy sections to active BNS/BNSS/BSA provisions (`GET /crosswalk`).
- **Hybrid Retrieval (section-level fusion of meaning, words and titles)**
  - Combines FastEmbed dense embeddings in ChromaDB, two SQLite FTS5 keyword searches (exact section numbers and stemmed words) and section-title similarity. Every passage votes for its section, everyday words are matched to statutory ones ("cheated me" → cheating), and the top sections bring their other subsections, so the punishment arrives with the definition. A cross-encoder reranker is available with `NYAYA_ENABLE_RERANKER=true`; it is off by default because it is slow and didn't improve the scores.
- **Fail-Closed Citation Verification & Zero-Hallucination Guard**
  - Every response runs through `CitationVerifier`: unretrieved IDs, missing `[CHUNK_ID]` citations, or unentailed claims trigger a structured abstention (`NO_CORPUS_MATCH`, `MISSING_CITATIONS`, `ENTAILMENT_GUARD`, `AMBIGUOUS_QUERY`, `SYNTHESIS_TIMEOUT`, or `RATE_LIMITED`) instead of fabricating law.
- **Law-Student Workbench & Study Modes**
  - **The law, without AI (default):** the five closest sections, word for word, usually in under a second. Needs no model or API key.
  - **Optional AI modes:** `Explain`, `IRAC` and `Moot`. If the model is down, slow, or its answer fails the citation check, the law is shown instead.
  - **Clean legal citation pills:** Renders readable citations (`BNSS s. 35(1)`, `IPC s. 420 (Repealed)`, `2020 INSC 453, ¶ 73`) with click-to-inspect verbatim source drawers, one-click pinpoint citation copy, and Markdown brief export.
- **Study tools (`#study`)**
  - **Ingredients:** 34 offences and rules as checklists, with lookalikes side by side (theft and extortion, murder and culpable homicide).
  - **Problems:** answer in IRAC form; an instant key-word check ticks the points it finds, and the student confirms each one against the marking points. No AI is involved.
  - **Briefs:** two prepared case briefs plus a builder, every line linked to its paragraph.
  - **Moot:** an opponent that argues only from library sources. Paragraphs without a valid citation are dropped.
  - **Languages and revision:** explanations in 11 Indian languages beside the English text, and a Drill that brings sections back after 1, 3, 7, 16, 35 and 90 days.
- **Primary Gemini + Optional Local Ollama Fallback**
  - Uses Google Gemini (`gemini-3.5-flash-lite`) by default and can automatically fall back to local Ollama (`llama3.2:latest` via `/api/chat`) on `429` / `RESOURCE_EXHAUSTED` (or when `LLM_PROVIDER=ollama`), while keeping `CitationVerifier` fail-closed. The local model fills in a fixed form that only accepts sections search found, so it can't cite anything else.
- **Golden-Set Evaluation Suite**
  - 24 curated benchmarks across 5 categories (`single_statute`, `temporal_transition`, `multi_hop`, `historical`, `abstention`), tracking Authority Retrieval (`Recall@K`), Repealed Law Leaks, Guardrail Discipline, 2×2 Citation & Abstention Audit (`TP/FP/FN/TN`), and `p50`/`p95` latencies.

---

## Architecture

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

Open `http://localhost:5173`. A first visit plays the intro (`frontend/public/intro.html`, one file with no build step); the footer links back to it. Vite proxies `/query`, `/evals`, `/health`, `/corpus`, `/chunks`, `/crosswalk`, `/study`, `/feedback` and `/judgments` to `http://127.0.0.1:8000`.

### 3. Ingesting Bare Acts & Supreme Court Judgments

Place PDFs under `data/pdfs/` (`active/`, `repealed_statutes/`, `judgements/` — see [data/pdfs/README.md](data/pdfs/README.md)) and run:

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

## Search accuracy

A question passes when every authority it needs is among the first five sections found, or when a question the library can't answer is refused. This measures the search only, not whether the written answer is right.

| Questions | Passed | What it shows |
| :--- | :--- | :--- |
| Final check, never used before | 73/100 | Best estimate for new questions |
| Earlier check, since used for tuning | 91/106 (85.8%) | 88/106 when it was new |
| Held out, since used for tuning | 111/116 (95.7%) | 104/116 when it was new |
| Tuning set | 231/234 (98.7%) | Not evidence of accuracy: the search was adjusted on these |
| Golden set | 27/28 | The miss needs a judgment paragraph on electronic certificates |
| "What is the punishment for…" | 40/40 | The punishment is found with the offence |

The final check was run once, on 23 December 2026 and before the fuller CrPC, IPC and two older judgments were added, on 100 questions written before the last change to the search. That change (weighing how close each match is, not only its rank) moved the right section into the first five for 73 questions, up from 69. The right section came first for 45, the same as before. The app therefore lists all five and asks the reader to pick.

These questions score lower than earlier sets because they are phrased the way people talk, such as "paid online for a laptop and the seller sent a brick" (cheating). The same author wrote every set, so questions from real students may score differently.

### Questions from readers

Under the law it shows, the app asks which section was right. If the reader agrees to share, `POST /feedback` saves the question (emails and long numbers removed), the sections shown, the pick, the day and the library version. `GET /feedback` returns them to the owner and stays closed until `NYAYA_ADMIN_API_KEY` is set. Picks are kept in the SQLite file at `NYAYA_DB_PATH`, so on a host without a permanent disk, copy them out before each deploy.

To repeat it from the repository root: `python -m evals.run_search_eval --split final`.

---

## Disclaimer

Nyaya-RAG is an AI-assisted legal research and citation-grounding workbench built for informational and academic study purposes. It does not constitute formal legal advice.

Created by **Abhinav Kashyap**.
