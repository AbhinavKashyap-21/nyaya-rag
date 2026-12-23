"""Asks "What is the punishment for X?" for every offence whose punishment has its own subsection.

    python -m evals.run_punishment_check

The questions come straight from the section titles, so nobody chose them. A question passes when
the passages the model would see include one from that section that says how it is punished.
"""

from __future__ import annotations

import argparse
import asyncio
import re

from app.agents.workflow import NyayaResearchWorkflow
from app.core.config import get_settings
from app.retrieval.hybrid_search import HybridLegalRetriever
from app.retrieval.section_index import chunk_body, section_of
from evals.run_search_eval import evidence_for

_PUNISHED_RE = re.compile(
    r"\bshall(?: also)? be (?:punished|punishable|liable)", re.IGNORECASE
)


async def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--part", default="1/1", help="Run one slice, such as 2/4")
    part, parts = (int(n) for n in parser.parse_args().part.split("/"))
    retriever = HybridLegalRetriever(
        persist_directory=str(get_settings().nyaya_chroma_dir)
    )
    workflow = NyayaResearchWorkflow(retriever=retriever)
    sections: dict[str, tuple[str, dict[str, bool]]] = {}
    for chunk_id, title, text in retriever.active_statute_chunks():
        if chunk_id.startswith("BNS_") and "SCHEDULE" not in chunk_id:
            passages = sections.setdefault(section_of(chunk_id), (title, {}))[1]
            passages[chunk_id] = _PUNISHED_RE.search(chunk_body(text)) is not None
    cases = [
        (title, {cid for cid, punished in passages.items() if punished})
        for title, passages in sections.values()
        if len(set(passages.values())) == 2
        and not title.lower().startswith("punishment")
    ]
    passed = 0
    shown = cases[part - 1 :: parts]
    for title, wanted in shown:
        question = f"What is the punishment for {title.rstrip('.').lower()}?"
        _, ids = await evidence_for(workflow, question)
        seen = ids[: workflow.synthesis_limit]
        if wanted & set(seen):
            passed += 1
        else:
            print(f"MISS {question}\n     wanted {sorted(wanted)[:3]}, got {seen}")
    print(f"TOTAL {passed}/{len(shown)}")


if __name__ == "__main__":
    asyncio.run(main())
