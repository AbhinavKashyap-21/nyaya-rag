"""Scores the evidence search on its own: no model, no quota, repeatable.

    python -m evals.run_search_eval                       # the tuning questions
    python -m evals.run_search_eval --split final         # the last check, not for tuning
    python -m evals.run_search_eval --dataset evals/golden_set.json --split all

A question passes when every expected authority is among the first five sections or paragraphs the
model would see, or when a question the library can't answer is refused before any search. Passing here doesn't
mean the written answer is right: that needs run_evals.py and a working model.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

from app.agents.workflow import (
    _HISTORICAL_QUERY_RE,
    NyayaResearchWorkflow,
    is_ambiguous,
)
from app.core.config import get_settings
from app.retrieval.hybrid_search import HybridLegalRetriever
from app.retrieval.reranker import LegalCrossEncoderReranker
from app.retrieval.section_index import section_of
from evals.run_evals import compute_case_recall


async def evidence_for(
    workflow: NyayaResearchWorkflow, question: str
) -> tuple[str | None, list[str]]:
    if is_ambiguous(question):
        return "AMBIGUOUS_QUERY", []
    historical = _HISTORICAL_QUERY_RE.search(question) is not None
    year = 2022 if historical else None
    state, token = workflow.toolset.start_request_state(historical, year)
    try:
        gap = workflow.toolset.find_library_gap(question)
        if gap is None:
            await workflow.gather_evidence(question, historical, year)
        return gap, list(state.chunks_by_id)
    finally:
        workflow.toolset.reset_request_state(token)


async def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("--dataset", type=Path, default=Path("evals/accuracy_set.json"))
    parser.add_argument(
        "--split", choices=["tuning", "held_out", "fresh", "final", "all"], default="tuning"
    )
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--part", default="1/1", help="Run one slice, such as 2/4")
    parser.add_argument(
        "--reranker", action="store_true", help="Add the slow cross-encoder step"
    )
    args = parser.parse_args()

    settings = get_settings()
    retriever = HybridLegalRetriever(
        persist_directory=str(settings.nyaya_chroma_dir),
        reranker=LegalCrossEncoderReranker() if args.reranker else None,
    )
    workflow = NyayaResearchWorkflow(retriever=retriever)
    cases: list[dict[str, Any]] = json.loads(args.dataset.read_text(encoding="utf-8"))
    cases = [c for c in cases if args.split == "all" or c.get("notes") == args.split]
    part, parts = (int(n) for n in args.part.split("/"))
    passed: Counter[str] = Counter()
    total: Counter[str] = Counter()
    first: Counter[bool] = Counter()
    started = time.perf_counter()
    for case in cases[part - 1 :: parts]:
        gap, ids = await evidence_for(workflow, case["query"])
        if case.get("should_abstain"):
            ok = gap is not None
        else:
            # Several passages of one section count once, so the test stays the first five sections.
            leading = list(dict.fromkeys(section_of(cid) for cid in ids))[: args.top_k]
            seen = {
                cid
                for cid in ids[: workflow.synthesis_limit]
                if section_of(cid) in leading
            }
            recall = compute_case_recall(case["expected_chunk_ids"], seen, 99)
            ok = gap is None and recall == 1.0
            if case["category"] == "single_statute":
                top = {cid for cid in ids if section_of(cid) == next(iter(leading), "")}
                first[compute_case_recall(case["expected_chunk_ids"], top, 99) == 1.0] += 1
        total[case["category"]] += 1
        passed[case["category"]] += ok
        if not ok:
            print(f"MISS {case['eval_id']} {case['query']}")
            print(
                f"     wanted {case['expected_chunk_ids'] or 'a refusal'}, got {gap or ids[:6]}"
            )
    for category in sorted(total):
        print(f"{category:<20} {passed[category]}/{total[category]}")
    if first:
        print(f"FIRST {first[True]}/{first.total()} have the right section at the top")
    count, seconds = total.total(), time.perf_counter() - started
    print(f"TOTAL {passed.total()}/{count} ({seconds / max(1, count):.2f}s a question)")


if __name__ == "__main__":
    asyncio.run(main())
