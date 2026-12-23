from __future__ import annotations

import logging
import os
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from evals.run_evals import CaseEvalResult, evaluate_dataset
from fastapi import FastAPI, HTTPException, Query, Request, Response, status
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.agents.quoted_law import LawSection, quote_the_law
from app.agents.workflow import NyayaResearchWorkflow, ResponseMode
from app.core.config import get_settings
from app.core.database import NyayaDatabase
from app.core.security import (
    InMemoryRateLimiter,
    extract_client_ip,
    parse_rate_limit,
    sanitize_user_question,
    verify_admin_api_key,
)
from app.core.telemetry import configure_telemetry, legal_span
from app.feedback import router as feedback_router
from app.ingestion.crosswalk import load_crosswalk_rows
from app.ingestion.schemas import CorpusStatsResponse, LegalStatus
from app.ingestion.statute_parser import _format_crosswalk_ref
from app.question_language import NOT_TRANSLATED, NOT_TRANSLATED_ANSWER, in_english, needs_english
from app.retrieval.hybrid_search import HybridLegalRetriever
from app.retrieval.reranker import LegalCrossEncoderReranker
from app.study import router as study_router


@dataclass
class AppServices:
    """Container for initialized application singletons stored on app.state."""

    db: NyayaDatabase
    retriever: HybridLegalRetriever
    workflow: NyayaResearchWorkflow
    default_eval_dataset: Path
    default_top_k: int
    rate_limiter: InMemoryRateLimiter = field(default_factory=InMemoryRateLimiter)
    admin_api_key: str | None = None
    max_request_bytes: int = 65536


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=4000)
    user_id: str = Field(default="api_user", min_length=1, max_length=128)
    bypass_cache: bool = False
    include_repealed: bool = False
    as_of_year: int | None = Field(default=None, ge=1800, le=2100)
    response_mode: ResponseMode = "research"

    @field_validator("question", mode="before")
    @classmethod
    def sanitize_question(cls, value: Any) -> Any:
        if isinstance(value, str):
            return sanitize_user_question(value)
        return value


class ErrorResponse(BaseModel):
    error: str
    status_code: int
    detail: Any
    request_id: str


class CrosswalkEntry(BaseModel):
    legacy_chunk_id: str
    legacy_ref: str
    active_chunk_id: str
    active_ref: str
    title: str = ""
    sample_question: str


class DroppedProvision(BaseModel):
    """A repealed provision the 2023 codes did not carry forward."""

    legacy_chunk_id: str
    legacy_ref: str
    title: str


class CrosswalkListResponse(BaseModel):
    count: int
    entries: list[CrosswalkEntry]
    dropped: list[DroppedProvision] = Field(default_factory=list)


class CrosswalkBadge(BaseModel):
    chunk_id: str
    status: str
    supersedes: list[str] = Field(default_factory=list)
    superseded_by: list[str] = Field(default_factory=list)
    summary: str


class QueryResponse(BaseModel):
    answer: str
    abstained: bool
    verified: bool
    cited_chunk_ids: list[str]
    verification_reason: str
    repealed_excluded: bool = True
    crosswalks: list[CrosswalkBadge] = Field(default_factory=list)
    llm_provider_used: str = "gemini"
    # The sections found, word for word. Empty when an AI answer passed its checks.
    law: list[LawSection] = Field(default_factory=list)
    # What was searched for, when the question was not in English.
    english_question: str | None = None


class EvalRunRequest(BaseModel):
    dataset_path: str | None = Field(default=None)
    top_k: int = Field(default=5, ge=1, le=20)
    bypass_cache: bool = True
    max_cases: int | None = Field(default=None, ge=1, le=100)


class EvalRunResponse(BaseModel):
    summary: dict[str, Any]
    cases: list[CaseEvalResult]


class EvalRunHistoryItem(BaseModel):
    id: int
    created_at: str
    dataset_path: str
    top_k: int
    total_cases: int
    recall_at_k: float
    temporal_violation_rate: float
    abstention_accuracy: float
    abstention_precision: float
    abstention_recall: float
    p50_latency_ms: float
    p95_latency_ms: float
    mean_latency_ms: float = 0.0
    tp: int
    fp: int
    fn: int
    tn: int
    category_metrics: dict[str, Any] = Field(default_factory=dict)
    category_breakdown: dict[str, Any] = Field(default_factory=dict)


class EvalHistoryResponse(BaseModel):
    count: int
    runs: list[EvalRunHistoryItem]


class HealthResponse(BaseModel):
    status: str
    service: str
    database_ready: bool
    corpus_indexed_preview: int
    dense_count: int
    sparse_count: int
    active_corpus_version: str | None = None
    corpus_stats: CorpusStatsResponse | None = None


class ChunkDetailResponse(BaseModel):
    chunk_id: str
    doc_type: str
    status: str
    act_or_citation: str
    section_or_para: str
    parent_heading: str | None
    year: int
    court: str | None
    superseded_by: list[str]
    supersedes: list[str]
    text: str


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Initializes storage, hybrid search, ADK workflow, and OpenTelemetry on startup."""
    settings = get_settings()
    max_req, window_secs = parse_rate_limit(settings.nyaya_query_rate_limit)

    configure_telemetry(
        service_name="nyaya-rag-api",
        otlp_endpoint=settings.otel_exporter_otlp_endpoint or None,
    )

    db = NyayaDatabase(db_path=settings.nyaya_db_path)
    await db.initialize()

    reranker: LegalCrossEncoderReranker | None = None
    if settings.nyaya_enable_reranker:
        try:
            reranker = LegalCrossEncoderReranker()
        except Exception as exc:  # noqa: BLE001
            logging.getLogger(__name__).warning(
                "Cross-encoder reranker unavailable (%s); falling back to RRF ranking only.",
                exc,
            )
    else:
        logging.getLogger(__name__).info(
            "Cross-encoder reranker disabled via NYAYA_ENABLE_RERANKER=false; using RRF ranking."
        )
    retriever = HybridLegalRetriever(
        persist_directory=str(settings.nyaya_chroma_dir),
        reranker=reranker,
        # More threads spin while they wait, which eats the small CPU share of a free host.
        encoder_threads=1,
    )
    workflow = NyayaResearchWorkflow(
        retriever=retriever,
        model=settings.effective_research_model,
        verifier_model=settings.effective_verifier_model,
        step_timeout_seconds=settings.nyaya_step_timeout_seconds,
        synthesis_timeout_seconds=settings.nyaya_synthesis_timeout_s,
        max_synthesis_chunks=settings.nyaya_max_synthesis_chunks,
        max_retries=settings.nyaya_max_retries,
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

    app.state.services = AppServices(
        db=db,
        retriever=retriever,
        workflow=workflow,
        default_eval_dataset=settings.nyaya_eval_dataset,
        default_top_k=settings.nyaya_default_top_k,
        rate_limiter=InMemoryRateLimiter(max_requests=max_req, window_seconds=window_secs),
        admin_api_key=settings.nyaya_admin_api_key or None,
        max_request_bytes=settings.nyaya_max_request_bytes,
    )
    yield


def _get_services(request: Request) -> AppServices:
    services = getattr(request.app.state, "services", None)
    if not isinstance(services, AppServices):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Application services are not initialized.",
        )
    return services


app = FastAPI(
    title="Nyaya-RAG API",
    version="0.1.0",
    description="Citation-Grounded Indian Case Law & Statute Research Agent",
    lifespan=lifespan,
)

try:
    _startup_settings = get_settings()
    _cors_origins = _startup_settings.cors_origin_list
except Exception:  # noqa: BLE001
    _raw_cors_origins = os.getenv(
        "NYAYA_CORS_ORIGINS",
        "http://localhost:5173,http://127.0.0.1:5173",
    )
    _cors_origins = [origin.strip() for origin in _raw_cors_origins.split(",") if origin.strip()]

app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization", "X-Admin-Key", "X-Request-ID"],
    expose_headers=["X-Request-ID", "Retry-After"],
)


app.include_router(feedback_router)
app.include_router(study_router)


def _get_request_id(request: Request) -> str:
    req_id = getattr(request.state, "request_id", None)
    if isinstance(req_id, str) and req_id:
        return req_id
    generated = uuid.uuid4().hex
    request.state.request_id = generated
    return generated


def _resolve_max_request_bytes(request: Request) -> int:
    services = getattr(request.app.state, "services", None)
    if isinstance(services, AppServices):
        return services.max_request_bytes
    raw_limit = os.getenv("NYAYA_MAX_REQUEST_BYTES", "65536").strip()
    try:
        parsed = int(raw_limit)
        return parsed if parsed > 0 else 65536
    except ValueError:
        return 65536


@app.middleware("http")
async def limit_request_body_size(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    if request.method in {"POST", "PUT", "PATCH"}:
        max_bytes = _resolve_max_request_bytes(request)
        content_length = request.headers.get("content-length")
        too_large = False
        if content_length is not None:
            try:
                too_large = int(content_length) > max_bytes
            except ValueError:
                too_large = False
        if not too_large:
            body = await request.body()
            too_large = len(body) > max_bytes
        if too_large:
            request_id = _get_request_id(request)
            payload = ErrorResponse(
                error="payload_too_large",
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                detail=f"Request body exceeds maximum allowed size of {max_bytes} bytes.",
                request_id=request_id,
            )
            return JSONResponse(
                status_code=status.HTTP_413_CONTENT_TOO_LARGE,
                content=payload.model_dump(),
                headers={"X-Request-ID": request_id},
            )
    return await call_next(request)


@app.middleware("http")
async def attach_request_id(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    incoming_id = sanitize_user_question(request.headers.get("x-request-id", ""))
    request_id = incoming_id[:64] if incoming_id else uuid.uuid4().hex
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = request_id
    return response


_STATUS_ERROR_CODES: dict[int, str] = {
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    413: "payload_too_large",
    422: "validation_error",
    429: "rate_limit_exceeded",
    503: "service_unavailable",
    504: "gateway_timeout",
}


@app.exception_handler(StarletteHTTPException)
async def http_exception_handler(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    request_id = _get_request_id(request)
    headers = dict(exc.headers) if exc.headers else {}
    headers["X-Request-ID"] = request_id
    body = ErrorResponse(
        error=_STATUS_ERROR_CODES.get(exc.status_code, "http_error"),
        status_code=exc.status_code,
        detail=exc.detail,
        request_id=request_id,
    )
    return JSONResponse(status_code=exc.status_code, content=body.model_dump(), headers=headers)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    request_id = _get_request_id(request)
    body = ErrorResponse(
        error="validation_error",
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=exc.errors(),
        request_id=request_id,
    )
    return JSONResponse(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        content=body.model_dump(),
        headers={"X-Request-ID": request_id},
    )


@app.exception_handler(TimeoutError)
async def timeout_exception_handler(request: Request, exc: TimeoutError) -> JSONResponse:
    request_id = _get_request_id(request)
    body = ErrorResponse(
        error="gateway_timeout",
        status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        detail=str(exc) or "Upstream operation timed out.",
        request_id=request_id,
    )
    return JSONResponse(
        status_code=status.HTTP_504_GATEWAY_TIMEOUT,
        content=body.model_dump(),
        headers={"X-Request-ID": request_id},
    )


@app.get("/health", response_model=HealthResponse)
async def health(request: Request) -> HealthResponse:
    services = _get_services(request)
    dense_count = services.retriever.indexed_dense_count
    sparse_count = services.retriever.indexed_sparse_count
    stats = CorpusStatsResponse.model_validate(services.retriever.get_corpus_stats())
    return HealthResponse(
        status="ok",
        service="nyaya-rag-api",
        database_ready=services.db.db_path.exists(),
        corpus_indexed_preview=max(sparse_count, dense_count),
        dense_count=dense_count,
        sparse_count=sparse_count,
        active_corpus_version=services.retriever.active_corpus_version,
        corpus_stats=stats,
    )


@app.get("/corpus/stats", response_model=CorpusStatsResponse)
async def corpus_stats(request: Request) -> CorpusStatsResponse:
    services = _get_services(request)
    return CorpusStatsResponse.model_validate(services.retriever.get_corpus_stats())


@app.get("/crosswalk", response_model=CrosswalkListResponse)
async def list_crosswalk_mappings(
    q: str | None = Query(default=None, max_length=120),
) -> CrosswalkListResponse:
    """Returns deduplicated legacy (IPC/CrPC/IEA) to current (BNS/BNSS/BSA) crosswalks."""
    needle = q.strip().lower() if q else ""
    entries: list[CrosswalkEntry] = []
    dropped: list[DroppedProvision] = []

    for row in load_crosswalk_rows():
        legacy_ref = _format_crosswalk_ref(row.legacy_id)
        active_ref = _format_crosswalk_ref(row.current_id) if row.current_id is not None else ""
        haystack = f"{legacy_ref} {active_ref} {row.legacy_id} {row.current_id} {row.title}".lower()
        if needle and needle not in haystack:
            continue
        if row.current_id is None:
            dropped.append(
                DroppedProvision(
                    legacy_chunk_id=row.legacy_id, legacy_ref=legacy_ref, title=row.title
                )
            )
            continue
        entries.append(
            CrosswalkEntry(
                legacy_chunk_id=row.legacy_id,
                legacy_ref=legacy_ref,
                active_chunk_id=row.current_id,
                active_ref=active_ref,
                title=row.title,
                sample_question=(
                    f"What replaced {legacy_ref} under current law ({active_ref}), "
                    "and what are the key statutory requirements?"
                ),
            )
        )
    return CrosswalkListResponse(count=len(entries), entries=entries, dropped=dropped)


@app.get("/chunks/{chunk_id}", response_model=ChunkDetailResponse)
async def get_chunk_detail(
    chunk_id: str,
    request: Request,
    whole_section: bool = False,
) -> ChunkDetailResponse:
    """Returns one chunk, or with ``whole_section`` the full text of a section ID."""
    services = _get_services(request)
    parts = services.retriever.get_section_chunks(chunk_id) if whole_section else []
    chunk = parts[0] if parts else services.retriever.get_chunk(chunk_id)
    if chunk is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Chunk '{chunk_id.strip().upper()}' not found in corpus.",
        )

    meta = chunk.metadata
    # Every chunk repeats a "[Act | Section | Status]" header; keep only the first.
    text = " ".join([chunk.text, *(part.text.partition("] ")[2] for part in parts[1:])])
    return ChunkDetailResponse(
        chunk_id=chunk_id.strip().upper() if parts else chunk.chunk_id,
        doc_type=meta.doc_type.value,
        status=meta.status.value,
        act_or_citation=meta.act_or_citation,
        section_or_para=meta.section_or_para,
        parent_heading=meta.parent_heading,
        year=meta.year,
        court=meta.court,
        superseded_by=meta.superseded_by,
        supersedes=meta.supersedes,
        text=text,
    )


@app.post("/query", response_model=QueryResponse)
async def query_legal_agent(payload: QueryRequest, request: Request) -> QueryResponse:
    services = _get_services(request)
    client_ip = extract_client_ip(request)
    allowed, retry_after = services.rate_limiter.check(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Query rate limit exceeded. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )

    tracer = configure_telemetry(service_name="nyaya-rag-api")

    question = payload.question
    if needs_english(question):
        english = await in_english(services.workflow, question)
        if english is None:
            return QueryResponse(
                answer=NOT_TRANSLATED_ANSWER,
                abstained=True,
                verified=False,
                cited_chunk_ids=[],
                verification_reason=NOT_TRANSLATED,
                llm_provider_used="none",
            )
        question = english

    with legal_span(tracer, "nyaya.api.query", {"user_id": payload.user_id}):
        corpus_version = services.retriever.active_corpus_version or "default"
        result = (
            None
            if payload.bypass_cache
            else await services.db.get_cached_response(
                question=question,
                corpus_version=corpus_version,
                include_repealed=payload.include_repealed,
                as_of_year=payload.as_of_year,
                response_mode=payload.response_mode,
            )
        )
        if result is None:
            try:
                result = await services.workflow.answer_query(
                    question=question,
                    user_id=payload.user_id,
                    include_repealed=payload.include_repealed,
                    as_of_year=payload.as_of_year,
                    response_mode=payload.response_mode,
                )
            except Exception as exc:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail=f"Workflow execution failed: {exc}",
                ) from exc
            if not result.verification.reason.startswith(
                ("SYNTHESIS_TIMEOUT", "EMPTY_DRAFT", "RATE_LIMITED", "MODEL_UNAVAILABLE")
            ):
                await services.db.set_cached_response(
                    question=question,
                    corpus_version=corpus_version,
                    response=result,
                    include_repealed=payload.include_repealed,
                    as_of_year=payload.as_of_year,
                    response_mode=payload.response_mode,
                )
        await services.db.log_query(question=payload.question, response=result)

    repealed_excluded = not any(
        chunk.metadata.status == LegalStatus.REPEALED
        for chunk in result.retrieved_chunks.values()
    )

    crosswalks: list[CrosswalkBadge] = []
    seen_cw: set[str] = set()
    for cid in result.cited_chunk_ids:
        chunk = result.retrieved_chunks.get(cid)
        if chunk is None or cid in seen_cw:
            continue
        meta = chunk.metadata
        if not meta.supersedes and not meta.superseded_by:
            continue
        seen_cw.add(cid)
        if meta.status == LegalStatus.REPEALED and meta.superseded_by:
            summary = f"Repealed · Replaced by {', '.join(meta.superseded_by)}"
        elif meta.supersedes:
            summary = f"Replaces {', '.join(meta.supersedes)}"
        else:
            summary = f"Replaced by {', '.join(meta.superseded_by)}"
        crosswalks.append(
            CrosswalkBadge(
                chunk_id=cid,
                status=meta.status.value,
                supersedes=meta.supersedes,
                superseded_by=meta.superseded_by,
                summary=summary,
            )
        )

    return QueryResponse(
        english_question=question if question != payload.question else None,
        answer=result.answer,
        abstained=result.abstained,
        verified=result.verified,
        cited_chunk_ids=result.cited_chunk_ids,
        verification_reason=result.verification.reason,
        repealed_excluded=repealed_excluded,
        crosswalks=crosswalks,
        llm_provider_used=result.llm_provider_used,
        law=quote_the_law(
            question,
            list(result.retrieved_chunks.values())[: services.workflow.synthesis_limit],
        )
        if result.abstained or payload.response_mode == "law"
        else [],
    )


@app.post("/evals", response_model=EvalRunResponse)
async def run_evaluations(payload: EvalRunRequest, request: Request) -> EvalRunResponse:
    services = _get_services(request)
    verify_admin_api_key(request, services.admin_api_key)
    target_dataset = (
        Path(payload.dataset_path) if payload.dataset_path else services.default_eval_dataset
    )
    if not target_dataset.exists():
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Evaluation dataset not found at: {target_dataset}",
        )

    try:
        summary, details = await evaluate_dataset(
            workflow=services.workflow,
            db=services.db,
            dataset_path=target_dataset,
            top_k=payload.top_k,
            bypass_cache=payload.bypass_cache,
            max_cases=payload.max_cases,
            inter_case_delay_seconds=float(os.getenv("NYAYA_EVAL_CASE_DELAY_SECONDS", "0.0")),
        )
    except Exception as exc:
        msg = str(exc)
        is_quota = "429" in msg or "RESOURCE_EXHAUSTED" in msg.upper()
        raise HTTPException(
            status_code=(
                status.HTTP_429_TOO_MANY_REQUESTS
                if is_quota
                else status.HTTP_500_INTERNAL_SERVER_ERROR
            ),
            detail=f"Evaluation failed: {exc}",
        ) from exc
    return EvalRunResponse(summary=summary, cases=details)


@app.get("/evals/history", response_model=EvalHistoryResponse)
async def get_eval_history(
    request: Request,
    limit: int = Query(default=20, ge=1, le=100),
) -> EvalHistoryResponse:
    services = _get_services(request)
    raw_runs = await services.db.get_eval_runs(limit=limit)
    items = [EvalRunHistoryItem.model_validate(item) for item in raw_runs]
    return EvalHistoryResponse(count=len(items), runs=items)