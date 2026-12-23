"""Writes everyday-language questions for every section in force, using a local Ollama model.

    python -m app.ingestion.write_everyday_questions

Statutes are written in statutory language and people ask in their own. Indexing a few plain
questions beside each section lets the search match one to the other. The questions are only ever
searched: they are never shown to a reader or passed to the model as law. Safe to stop and rerun.

Memory: Ollama's model server keeps a copy of every prompt it has read, up to 8 GB of main memory.
Nothing here repeats a prompt, so the model is unloaded after each batch to give that back. The
search index and embedding model run in a short-lived process, so they aren't held while writing.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from typing import TypeVar

import httpx

from app.core.config import get_settings
from app.retrieval.everyday_questions import QUESTIONS_PATH as OUTPUT
from app.retrieval.everyday_questions import save_vectors
from app.retrieval.section_index import chunk_body, section_of

_PART_CHARS = 1800
_BATCH_SECTIONS = 20
_T = TypeVar("_T")
_PROMPT = """Below is one section of an Indian statute. Write 6 short things an ordinary person or \
law student might type into a search box when this section is the answer. Use everyday words and \
real-life situations, not the statute's wording. Mix questions and short scenarios. Do not mention \
section numbers or the name of the Act. One per line, no numbering, nothing else.

{title}
{text}"""


def ask_model(base_url: str, model: str, title: str, text: str) -> list[str]:
    response = httpx.post(
        f"{base_url.rstrip('/')}/api/chat",
        timeout=180,
        json={
            "model": model,
            "stream": False,
            "options": {"temperature": 0.4, "num_predict": 200, "num_ctx": 2048, "seed": 7},
            "messages": [{"role": "user", "content": _PROMPT.format(title=title, text=text)}],
        },
    )
    response.raise_for_status()
    lines = response.json()["message"]["content"].splitlines()
    cleaned = (re.sub(r'^[\s\-*\d.)"]+|["\s]+$', "", line) for line in lines)
    return [line for line in cleaned if 8 < len(line) < 200 and not line.endswith(":")]


def unload_model(base_url: str, model: str) -> None:
    httpx.post(
        f"{base_url.rstrip('/')}/api/generate", timeout=60, json={"model": model, "keep_alive": 0}
    ).raise_for_status()


def read_sections() -> dict[str, tuple[str, str]]:
    """The title and full text of every section in force."""
    from app.retrieval.hybrid_search import HybridLegalRetriever

    retriever = HybridLegalRetriever(persist_directory=str(get_settings().nyaya_chroma_dir))
    sections: dict[str, tuple[str, str]] = {}
    for chunk_id, title, text in retriever.active_statute_chunks():
        section = section_of(chunk_id)
        if "SCHEDULE" in chunk_id or "HEADER" in chunk_id:
            continue
        known = sections.get(section, (title, ""))
        sections[section] = (known[0] or title, f"{known[1]}\n{chunk_body(text)}".strip())
    return sections


def embed_questions() -> int:
    from app.retrieval.hybrid_search import HybridLegalRetriever

    retriever = HybridLegalRetriever(persist_directory=str(get_settings().nyaya_chroma_dir))
    return save_vectors(lambda texts: retriever._dense_encoder.embed(texts, batch_size=32))


def in_own_process(work: Callable[[], _T]) -> _T:
    """Runs the work in a process that then exits, which returns all of its memory."""
    with ProcessPoolExecutor(max_workers=1) as pool:
        return pool.submit(work).result()


def main() -> None:
    settings = get_settings()
    base_url, model = settings.ollama_base_url, settings.ollama_model
    sections = in_own_process(read_sections)
    done: dict[str, list[str]] = (
        json.loads(OUTPUT.read_text(encoding="utf-8")) if OUTPUT.exists() else {}
    )
    todo = [s for s in sections if s not in done]
    print(f"{len(sections)} sections, {len(todo)} to write", flush=True)
    started = time.perf_counter()
    for n, section in enumerate(todo, start=1):
        title, text = sections[section]
        parts = [text[i : i + _PART_CHARS] for i in range(0, len(text), _PART_CHARS)][:4]
        questions: list[str] = []
        for part in parts:
            questions += ask_model(base_url, model, title, part)
        done[section] = list(dict.fromkeys(questions))
        if n % _BATCH_SECTIONS == 0 or n == len(todo):
            # Written beside the file and swapped in, so stopping mid-save can't damage it.
            partial = OUTPUT.with_suffix(".tmp")
            partial.write_text(
                json.dumps(done, ensure_ascii=False, indent=0, sort_keys=True), encoding="utf-8"
            )
            partial.replace(OUTPUT)
            unload_model(base_url, model)
            print(f"{n}/{len(todo)} after {time.perf_counter() - started:.0f}s", flush=True)
    print(f"{in_own_process(embed_questions)} question vectors saved", flush=True)


if __name__ == "__main__":
    main()
