from __future__ import annotations

import argparse
import asyncio
import json
import time
from pathlib import Path
from typing import Any

from pydantic import AliasChoices, BaseModel, Field

from app.agents.workflow import NyayaResearchWorkflow
from app.core.config import get_settings
from app.core.database import NyayaDatabase
from app.core.telemetry import configure_telemetry, legal_span
from app.retrieval.hybrid_search import HybridLegalRetriever
from app.retrieval.reranker import LegalCrossEncoderReranker


class GoldenEvalCase(BaseModel):
    """Schema for an individual case in golden_set.json."""

    id: str = Field(..., min_length=1, validation_alias=AliasChoices("eval_id", "id"))
    category: str = Field(default="general", min_length=1)
    question: str = Field(..., min_length=1, validation_alias=AliasChoices("query", "question"))
    expected_chunk_ids: list[str] = Field(default_factory=list)
    forbidden_chunk_ids: list[str] = Field(default_factory=list)
    must_abstain: bool = Field(
        default=False,
        validation_alias=AliasChoices("must_abstain", "should_abstain"),
    )
    expected_answer_points: list[str] = Field(
        default_factory=list,
        validation_alias=AliasChoices("expected_answer_points", "reference_key_points"),
    )


class CaseEvalResult(BaseModel):
    case_id: str
    category: str = "general"
    question: str
    must_abstain: bool
    actual_abstained: bool
    verified: bool
    recall_at_k: float | None
    citation_precision: float | None = None
    temporal_violation: bool
    hit_expected_ids: list[str]
    hit_forbidden_ids: list[str]
    cited_chunk_ids: list[str]
    expected_chunk_ids: list[str] = Field(default_factory=list)
    retrieved_chunk_ids: list[str] = Field(default_factory=list)
    missing_expected_ids: list[str] = Field(default_factory=list)
    passed: bool = True
    reason: str
    latency_ms: float = 0.0


def is_case_passing(
    *,
    must_abstain: bool,
    actual_abstained: bool,
    temporal_violation: bool,
    recall_at_k: float | None,
) -> bool:
    if temporal_violation:
        return False
    if must_abstain:
        return actual_abstained
    if actual_abstained:
        return False
    return recall_at_k is None or recall_at_k >= 1.0


def load_golden_set(path: Path) -> list[GoldenEvalCase]:
    raw_data = json.loads(path.read_text(encoding="utf-8"))
    items = raw_data["cases"] if isinstance(raw_data, dict) and "cases" in raw_data else raw_data
    if not isinstance(items, list):
        raise ValueError(f"Invalid golden set format in {path}")
    return [GoldenEvalCase.model_validate(item) for item in items]


def split_alternatives(expected_id: str) -> list[str]:
    """``"PARA_59|PARA_72"`` means either authority answers the question."""
    return [part.strip().upper() for part in expected_id.split("|") if part.strip()]


def matches_expected(expected: str, chunk_id: str) -> bool:
    """``BNS_2023_SEC_303*`` accepts the section and any of its subsections, but not section 3030."""
    if expected.endswith("*"):
        base = expected[:-1]
        return chunk_id == base or chunk_id.startswith(f"{base}_")
    return chunk_id == expected


def is_group_hit(expected_id: str, observed_ids: set[str]) -> bool:
    return any(
        matches_expected(alt, cid) for alt in split_alternatives(expected_id) for cid in observed_ids
    )


def compute_case_recall(
    expected_ids: list[str],
    observed_ids: set[str],
    top_k: int,
) -> float | None:
    if not expected_ids:
        return None
    groups = expected_ids[:top_k]
    return sum(1 for group in groups if is_group_hit(group, observed_ids)) / len(groups)


def compute_citation_precision(
    expected_ids: list[str],
    cited_ids: list[str],
    must_abstain: bool,
) -> float | None:
    if must_abstain:
        return 1.0 if not cited_ids else 0.0
    if not cited_ids:
        return 0.0
    expected_set = {alt for cid in expected_ids for alt in split_alternatives(cid)}
    if not expected_set:
        return None
    hits = sum(
        1 for cid in cited_ids if any(matches_expected(alt, cid.upper()) for alt in expected_set)
    )
    return hits / len(cited_ids)


def compute_percentile(values: list[float], pct: float) -> float:
    """Computes linear-interpolated percentile across `values`."""
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 2)
    rank = (pct / 100.0) * (len(ordered) - 1)
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    frac = rank - low
    interpolated = ordered[low] + frac * (ordered[high] - ordered[low])
    return round(interpolated, 2)


def aggregate_metrics(results: list[CaseEvalResult]) -> dict[str, Any]:
    total = len(results)
    if total == 0:
        return {
            "total_cases": 0,
            "recall_at_k": 0.0,
            "temporal_violation_rate": 0.0,
            "abstention_accuracy": 0.0,
            "abstention_precision": 0.0,
            "abstention_recall": 0.0,
            "p50_latency_ms": 0.0,
            "p95_latency_ms": 0.0,
            "mean_latency_ms": 0.0,
            "tp": 0,
            "fp": 0,
            "fn": 0,
            "tn": 0,
            "category_metrics": {},
            "category_breakdown": {},
        }

    recalls = [r.recall_at_k for r in results if r.recall_at_k is not None]
    recall_at_k = sum(recalls) / len(recalls) if recalls else 1.0

    violations = sum(1 for r in results if r.temporal_violation)
    temporal_violation_rate = violations / total

    tp = sum(1 for r in results if r.must_abstain and r.actual_abstained)
    fp = sum(1 for r in results if not r.must_abstain and r.actual_abstained)
    fn = sum(1 for r in results if r.must_abstain and not r.actual_abstained)
    tn = sum(1 for r in results if not r.must_abstain and not r.actual_abstained)

    abstention_accuracy = (tp + tn) / total
    abstention_precision = tp / (tp + fp) if (tp + fp) > 0 else 1.0
    abstention_recall = tp / (tp + fn) if (tp + fn) > 0 else 1.0

    latencies = [r.latency_ms for r in results]
    mean_latency_ms = round(sum(latencies) / total, 2)

    by_cat: dict[str, list[CaseEvalResult]] = {}
    for item in results:
        by_cat.setdefault(item.category, []).append(item)

    category_metrics: dict[str, dict[str, Any]] = {}
    for cat, cat_items in sorted(by_cat.items()):
        cat_recalls = [r.recall_at_k for r in cat_items if r.recall_at_k is not None]
        cat_recall = sum(cat_recalls) / len(cat_recalls) if cat_recalls else 1.0
        cat_precisions = [
            r.citation_precision for r in cat_items if r.citation_precision is not None
        ]
        cat_precision = (
            sum(cat_precisions) / len(cat_precisions) if cat_precisions else 1.0
        )
        cat_fp = sum(1 for r in cat_items if not r.must_abstain and r.actual_abstained)
        cat_fn = sum(1 for r in cat_items if r.must_abstain and not r.actual_abstained)
        cat_violations = sum(1 for r in cat_items if r.temporal_violation) / len(cat_items)
        cat_abst_acc = sum(
            1 for r in cat_items if r.must_abstain == r.actual_abstained
        ) / len(cat_items)
        category_metrics[cat] = {
            "total_cases": len(cat_items),
            "recall_at_k": round(cat_recall, 4),
            "citation_precision": round(cat_precision, 4),
            "temporal_violation_rate": round(cat_violations, 4),
            "abstention_accuracy": round(cat_abst_acc, 4),
            "false_abstentions": cat_fp,
            "missed_abstentions": cat_fn,
            "p50_latency_ms": compute_percentile([r.latency_ms for r in cat_items], 50.0),
        }

    return {
        "total_cases": total,
        "recall_at_k": round(recall_at_k, 4),
        "temporal_violation_rate": round(temporal_violation_rate, 4),
        "abstention_accuracy": round(abstention_accuracy, 4),
        "abstention_precision": round(abstention_precision, 4),
        "abstention_recall": round(abstention_recall, 4),
        "p50_latency_ms": compute_percentile(latencies, 50.0),
        "p95_latency_ms": compute_percentile(latencies, 95.0),
        "mean_latency_ms": mean_latency_ms,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
        "category_metrics": category_metrics,
        "category_breakdown": category_metrics,
    }


def format_summary_table(summary: dict[str, Any]) -> str:
    """Formats evaluation metrics, confusion matrix, and category breakdown for CLI output."""
    lines = [
        "=== Nyaya-RAG Evaluation Summary ===",
        f"Total Cases             : {summary['total_cases']}",
        f"Recall@K                : {summary['recall_at_k']:.4f}",
        f"Temporal Violation Rate : {summary['temporal_violation_rate']:.4f}",
        (
            f"Abstention Acc / P / R  : {summary['abstention_accuracy']:.4f} / "
            f"{summary['abstention_precision']:.4f} / {summary['abstention_recall']:.4f}"
        ),
        (
            f"Confusion Matrix        : TP={summary['tp']}  FP={summary['fp']}  "
            f"FN={summary['fn']}  TN={summary['tn']}"
        ),
        (
            f"Latency (ms)            : p50={summary['p50_latency_ms']}  "
            f"p95={summary['p95_latency_ms']}  mean={summary['mean_latency_ms']}"
        ),
        "",
        f"{'Category':<22} {'N':>3} {'Recall@K':>9} {'CitePrec':>9} {'AbstAcc':>8} {'FP':>3} {'FN':>3} {'p50(ms)':>8}",
        "-" * 72,
    ]
    cat_map = summary.get("category_metrics") or {}
    for cat, metrics in cat_map.items():
        lines.append(
            f"{cat:<22} {metrics['total_cases']:>3} "
            f"{metrics['recall_at_k']:>9.4f} {metrics['citation_precision']:>9.4f} "
            f"{metrics['abstention_accuracy']:>8.4f} {metrics['false_abstentions']:>3} "
            f"{metrics['missed_abstentions']:>3} {metrics['p50_latency_ms']:>8.1f}"
        )
    return "\n".join(lines)


def format_failure_diagnostics(results: list[CaseEvalResult]) -> str:
    """Formats a detailed diagnostic breakdown for every non-passing evaluation case."""
    failing = [
        item
        for item in results
        if not is_case_passing(
            must_abstain=item.must_abstain,
            actual_abstained=item.actual_abstained,
            temporal_violation=item.temporal_violation,
            recall_at_k=item.recall_at_k,
        )
    ]
    if not failing:
        return "=== Failing Cases ===\nNone (all cases passed)."

    lines = [f"=== Failing Cases ({len(failing)} / {len(results)}) ==="]
    for item in failing:
        expected_str = ", ".join(item.expected_chunk_ids) if item.expected_chunk_ids else "none"
        retrieved_str = ", ".join(item.retrieved_chunk_ids) if item.retrieved_chunk_ids else "none"
        missing_str = ", ".join(item.missing_expected_ids) if item.missing_expected_ids else "none"
        lines.append(
            f"- {item.case_id} [{item.category}] | must_abstain={item.must_abstain} "
            f"abstained={item.actual_abstained} verified={item.verified} "
            f"latency_ms={item.latency_ms:.1f}"
        )
        lines.append(f"  reason    : {item.reason}")
        lines.append(f"  expected  : [{expected_str}]")
        lines.append(f"  retrieved : [{retrieved_str}] | missing=[{missing_str}]")
    return "\n".join(lines)


def _is_rate_limited_reason(reason: str) -> bool:
    upper = reason.upper()
    return (
        upper.startswith("RATE_LIMITED")
        or "429" in upper
        or "503" in upper
        or "RESOURCE_EXHAUSTED" in upper
        or "UNAVAILABLE" in upper
    )


async def evaluate_dataset(
    workflow: NyayaResearchWorkflow,
    db: NyayaDatabase,
    dataset_path: Path,
    top_k: int = 5,
    bypass_cache: bool = True,
    max_cases: int | None = None,
    inter_case_delay_seconds: float = 0.0,
    rate_limit_backoff_seconds: float = 15.0,
) -> tuple[dict[str, Any], list[CaseEvalResult]]:
    tracer = configure_telemetry(service_name="nyaya-rag-evals")
    cases = load_golden_set(dataset_path)
    if max_cases is not None and max_cases > 0:
        cases = cases[:max_cases]
    case_results: list[CaseEvalResult] = []
    corpus_version = workflow.toolset.retriever.active_corpus_version or "default"

    with legal_span(tracer, "nyaya.eval_suite", {"dataset": str(dataset_path), "top_k": top_k}):
        for idx, case in enumerate(cases):
            if idx > 0 and inter_case_delay_seconds > 0:
                await asyncio.sleep(inter_case_delay_seconds)
            with legal_span(tracer, "nyaya.eval_case", {"case_id": case.id, "category": case.category}):
                response = None if bypass_cache else await db.get_cached_response(
                    question=case.question,
                    corpus_version=corpus_version,
                )
                if response is None:
                    t0 = time.perf_counter()
                    try:
                        response = await workflow.answer_query(question=case.question)
                        case_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)
                    except Exception as exc:
                        if not _is_rate_limited_reason(str(exc)):
                            raise
                        if rate_limit_backoff_seconds > 0:
                            await asyncio.sleep(rate_limit_backoff_seconds)
                        t0 = time.perf_counter()
                        response = await workflow.answer_query(question=case.question)
                        case_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

                    if _is_rate_limited_reason(response.verification.reason):
                        if rate_limit_backoff_seconds > 0:
                            await asyncio.sleep(rate_limit_backoff_seconds)
                        t0 = time.perf_counter()
                        response = await workflow.answer_query(question=case.question)
                        case_latency_ms = round((time.perf_counter() - t0) * 1000.0, 2)

                    if response.verification.reason.startswith("MODEL_UNAVAILABLE"):
                        # Counting this as a refusal would score a dead model as careful.
                        raise RuntimeError(response.verification.reason)

                    await db.set_cached_response(
                        question=case.question,
                        corpus_version=corpus_version,
                        response=response,
                    )
                else:
                    case_latency_ms = 0.0
                await db.log_query(question=case.question, response=response)

                top_k_ordered_ids = [
                    cid.upper() for cid in list(response.retrieved_chunks.keys())[:top_k]
                ]
                top_k_retrieved_ids = set(top_k_ordered_ids)
                observed_all_ids = top_k_retrieved_ids | {
                    cid.upper() for cid in response.cited_chunk_ids
                }

                expected_upper = [cid.upper() for cid in case.expected_chunk_ids]
                forbidden_upper = {cid.upper() for cid in case.forbidden_chunk_ids}

                hit_expected = [
                    cid
                    for cid in top_k_ordered_ids
                    if any(is_group_hit(expected, {cid}) for expected in expected_upper)
                ]
                missing_expected = [
                    cid
                    for cid in expected_upper
                    if not is_group_hit(cid, top_k_retrieved_ids)
                ]
                hit_forbidden = [cid for cid in observed_all_ids if cid in forbidden_upper]
                is_temporal_violation = case.category != "historical" and len(hit_forbidden) > 0
                case_recall = compute_case_recall(
                    expected_ids=expected_upper,
                    observed_ids=top_k_retrieved_ids,
                    top_k=top_k,
                )
                passed = is_case_passing(
                    must_abstain=case.must_abstain,
                    actual_abstained=response.abstained,
                    temporal_violation=is_temporal_violation,
                    recall_at_k=case_recall,
                )

                case_results.append(
                    CaseEvalResult(
                        case_id=case.id,
                        category=case.category,
                        question=case.question,
                        must_abstain=case.must_abstain,
                        actual_abstained=response.abstained,
                        verified=response.verified,
                        recall_at_k=case_recall,
                        citation_precision=compute_citation_precision(
                            expected_ids=expected_upper,
                            cited_ids=response.cited_chunk_ids,
                            must_abstain=case.must_abstain,
                        ),
                        temporal_violation=is_temporal_violation,
                        hit_expected_ids=hit_expected,
                        hit_forbidden_ids=hit_forbidden,
                        cited_chunk_ids=response.cited_chunk_ids,
                        expected_chunk_ids=expected_upper,
                        retrieved_chunk_ids=top_k_ordered_ids,
                        missing_expected_ids=missing_expected,
                        passed=passed,
                        reason=response.verification.reason,
                        latency_ms=case_latency_ms,
                    )
                )

    summary = aggregate_metrics(case_results)
    await db.save_eval_run(
        dataset_path=str(dataset_path),
        top_k=top_k,
        summary=summary,
        details=[item.model_dump() for item in case_results],
    )
    return summary, case_results


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Run Nyaya-RAG golden set evaluations.")
    parser.add_argument(
        "--dataset",
        type=Path,
        default=Path("evals/golden_set.json"),
        help="Path to golden_set.json",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=Path("./data/nyaya_rag.db"),
        help="SQLite database path for audit & eval logs",
    )
    parser.add_argument(
        "--chroma-dir",
        type=Path,
        default=Path("./data/chroma"),
        help="ChromaDB persistence directory",
    )
    parser.add_argument("--top-k", type=int, default=5, help="Top-K cutoff for Recall@K")
    parser.add_argument(
        "--delay-ms",
        type=int,
        default=4200,
        help="Delay in milliseconds between eval cases (0 for local/paid runs).",
    )
    parser.add_argument(
        "--max-cases",
        type=int,
        default=None,
        help="Optional maximum number of cases to evaluate.",
    )
    parser.add_argument(
        "--model",
        type=str,
        default="gemini-3.5-flash-lite",
        help="ADK Gemini model",
    )
    return parser.parse_args(argv)


async def _main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    settings = get_settings()
    reranker = LegalCrossEncoderReranker()
    retriever = HybridLegalRetriever(
        persist_directory=str(args.chroma_dir),
        reranker=reranker,
    )
    workflow = NyayaResearchWorkflow(
        retriever=retriever,
        model=args.model,
        llm_provider=settings.llm_provider,
        ollama_base_url=settings.ollama_base_url,
        ollama_model=settings.ollama_model,
        enable_ollama_fallback=settings.enable_ollama_fallback,
        ollama_timeout_seconds=settings.ollama_timeout_seconds,
        nvidia_api_key=settings.nvidia_api_key,
        nvidia_base_url=settings.nvidia_base_url,
        nvidia_model=settings.nvidia_model,
        nvidia_timeout_seconds=settings.nvidia_timeout_seconds,
    )
    db = NyayaDatabase(db_path=args.db_path)
    await db.initialize()

    summary, details = await evaluate_dataset(
        workflow=workflow,
        db=db,
        dataset_path=args.dataset,
        top_k=args.top_k,
        max_cases=args.max_cases,
        inter_case_delay_seconds=max(0.0, args.delay_ms / 1000.0),
    )
    print(format_summary_table(summary))
    print()
    print(format_failure_diagnostics(details))


def main(argv: list[str] | None = None) -> None:
    asyncio.run(_main(argv))


if __name__ == "__main__":
    main()
