<p align="center">
  <a href="https://nyaya-rag.vercel.app"><img src="docs/readme/hero.svg" width="100%" alt="Nyaya. Ask Indian criminal law, read the actual section. A ticket shows IPC 420, repealed, replaced by BNS 318(4), in force."></a>
</p>

<p align="center">
  <a href="https://nyaya-rag.vercel.app"><b>Open the app</b></a> &nbsp;·&nbsp;
  <a href="https://github.com/AbhinavKashyap-21/nyaya-rag/releases/download/demo-v2/nyaya-rag-film.mp4">66-second film</a> &nbsp;·&nbsp;
  <a href="https://github.com/AbhinavKashyap-21/nyaya-rag/releases/download/demo-v1/nyaya-rag-walkthrough-1080p.mp4">5-minute walkthrough of the first version</a> &nbsp;·&nbsp;
  <a href="#how-good-is-the-search">How good is the search?</a> &nbsp;·&nbsp;
  <a href="#run-it">Run it</a> &nbsp;·&nbsp;
  <a href="https://github.com/AbhinavKashyap-21/nyaya-rag/actions/workflows/ci.yml"><img src="https://github.com/AbhinavKashyap-21/nyaya-rag/actions/workflows/ci.yml/badge.svg" alt="CI status" align="center"></a>
</p>

On 1 July 2024, three new codes replaced India's Penal Code, Criminal Procedure Code and Evidence Act. Cheating, "section 420" since 1860, is now section 318(4). Textbooks and judgments still use the old numbers.

**Nyaya takes a question in everyday words, finds the sections that apply today, and shows them word for word.** It searches 6,715 passages from the old codes, the new codes and Supreme Court judgments, and always says which law is in force and which is repealed.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/ask-dark.webp">
  <img src="docs/readme/ask-light.webp" width="100%" alt="The question 'someone cheated me online, what is the punishment?' answered with five sections, closest first, and the exact text of BNS section 318(2).">
</picture>

## What you can do with it

| Page | What it does |
|---|---|
| **Ask** | Get the five closest sections, word for word, with no AI and no API key. Or ask for a plain explanation, an IRAC brief or a moot pack, each checked against its sources. Questions can be in English, Hindi or Hinglish. |
| **Convert** | Look up any of 1,234 sections by its old or new number, and see which words changed. |
| **Study** | Tick off the ingredients of 34 offences and rules, answer problems in IRAC form, build case briefs, and argue against a moot opponent that may only cite the library. Explanations come in 11 Indian languages beside the English. |
| **Drill** | Learn the new section numbers. Each one comes back after 1, 3, 7, 16, 35 and 90 days. |
| **Casebook** | Save authorities with notes and export them as a table of authorities. |

<table>
  <tr>
    <td width="50%"><img src="docs/readme/convert.webp" alt="IPC 420 and BNS 318(4) side by side, with the changed words marked."></td>
    <td width="50%"><img src="docs/readme/study.webp" alt="The ingredients of theft as a checklist, beside a list of other offences."></td>
  </tr>
  <tr>
    <td align="center"><sub><b>Convert:</b> the old and new wording, side by side</sub></td>
    <td align="center"><sub><b>Study:</b> what must be proved, one ingredient at a time</sub></td>
  </tr>
</table>

## Why you can trust an answer

The law is shown first and never rewritten. An AI explanation is optional, and it has to earn its place.

```mermaid
%%{init: {"flowchart": {"wrappingWidth": 280, "nodeSpacing": 28, "rankSpacing": 28, "diagramPadding": 4}}}%%
flowchart TB
    Q([Question]) --> S["<b>Search</b><br/>meaning, exact words and section titles"]
    S --> T["<b>Closest five sections</b><br/>repealed law left out unless you ask for it"]
    T --> L([The law, word for word])
    T -. "if you ask for an explanation" .-> D["<b>AI draft</b><br/>every claim cites a passage"]
    D --> V["<b>Citation check</b>"]
    V -- "not supported" --> L
    V -- supported --> A([Explanation with sources])
    classDef red fill:#b3102f,stroke:#b3102f,color:#fff
    classDef green fill:#0a6847,stroke:#0a6847,color:#fff
    class V red
    class L,A green
```

- **It can't cite what it didn't find.** A citation to a passage the search did not return, a claim with no citation, or a claim the passage does not support stops the draft.
- **It says when it doesn't know.** Ask for section 999 of the BNS and it answers that there is no such section in the library.
- **It knows the date.** Ask for the law as it stood in an earlier year and the old codes come back, marked as repealed.
- **It works without a model.** If the AI is slow, down or wrong, you still get the law. Only questions in Hindi or Hinglish need the AI first, to put them into English. You see that English and can change it, and if it fails, nothing is searched.

## How good is the search?

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/readme/accuracy-dark.svg">
  <img src="docs/readme/accuracy-light.svg" width="100%" alt="Of 100 questions the search had never seen, the right section came first for 45, was in the top five for 28 more, and was missed for 27.">
</picture>

These 100 questions were written in everyday language ("paid online for a laptop and the seller sent a brick") and never used for tuning. The chart shows the first run, on 23 December 2026: the right section was in the first five for 73 of them. On the fuller library that is live now it is 74, and it still comes first for 45. That is why the app lists five and asks you to pick, instead of choosing for you.

Sets that were later used for tuning score 86% to 99%, and are not evidence of accuracy. A separate set of 70 questions, asked in three languages, found the right section for 61 in Hindi, 59 in Hinglish and 59 in English. This measures the search only, not whether a written explanation is right. [All the results, and how to repeat them](docs/search-accuracy.md).

## Run it

You need Python 3.11 to 3.13 and Node. The library is not in the repository: build it from the official PDFs with the [ingestion steps](docs/development.md#ingesting-the-law).

```bash
# 1. The API, from the repository root
cd backend
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\Activate.ps1
pip install -e ".[dev]"
cd ..
uvicorn app.main:app --app-dir backend --port 8000 --reload

# 2. The app, in a second terminal
cd frontend
npm install
npm run dev -- --port 5173
```

Open http://localhost:5173. For questions in English, the law itself needs no key. For AI explanations, and for questions in Hindi or Hinglish, put a `GOOGLE_API_KEY` in `.env`, or use a local Ollama model: see [settings](docs/development.md#settings).

## Inside

| Part | Built with | Where |
|---|---|---|
| App | React 19, TypeScript, Vite | [`frontend/src`](frontend/src) |
| API | FastAPI, Pydantic v2 | [`backend/app/main.py`](backend/app/main.py) |
| Search | ChromaDB and FastEmbed for meaning, SQLite FTS5 for words, fused by section | [`backend/app/retrieval`](backend/app/retrieval) |
| Answers and the citation check | Google ADK; Gemini, NVIDIA-hosted or Ollama models | [`backend/app/agents`](backend/app/agents) |
| Reading the Acts and judgments | PyMuPDF and purpose-built parsers | [`backend/app/ingestion`](backend/app/ingestion) |
| Tests of the search and answers | A golden set of 28 cases and the question sets above | [`evals`](evals) |

More detail: [development guide](docs/development.md) · [search accuracy](docs/search-accuracy.md) · [architecture RFC](docs/rfc-001-architecture.md)

---

<sub>Nyaya is for research and study. It is not legal advice.</sub>

<sub>Made by Abhinav Kashyap, who also built <a href="https://github.com/AbhinavKashyap-21/invoice-exception-desk">Invoice Exception Desk</a>, <a href="https://github.com/AbhinavKashyap-21/desk-hand">Deskhand</a>, <a href="https://github.com/AbhinavKashyap-21/grid-demand-platform">Grid Demand</a> and <a href="https://github.com/AbhinavKashyap-21/LLM-Monitoring">LLM Monitoring</a>.</sub>
