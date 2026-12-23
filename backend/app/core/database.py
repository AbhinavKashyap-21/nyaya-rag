from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import aiosqlite

from app.agents.workflow import NyayaResearchResponse

SCHEMA_SQL = """
PRAGMA journal_mode=WAL;

CREATE TABLE IF NOT EXISTS query_audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    abstained INTEGER NOT NULL,
    verified INTEGER NOT NULL,
    cited_chunk_ids_json TEXT NOT NULL,
    retrieved_chunk_ids_json TEXT NOT NULL,
    verification_reason TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS eval_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    dataset_path TEXT NOT NULL,
    top_k INTEGER NOT NULL,
    total_cases INTEGER NOT NULL,
    recall_at_k REAL NOT NULL,
    temporal_violation_rate REAL NOT NULL,
    abstention_accuracy REAL NOT NULL,
    abstention_precision REAL NOT NULL,
    abstention_recall REAL NOT NULL,
    p50_latency_ms REAL NOT NULL DEFAULT 0.0,
    p95_latency_ms REAL NOT NULL DEFAULT 0.0,
    mean_latency_ms REAL NOT NULL DEFAULT 0.0,
    tp INTEGER NOT NULL DEFAULT 0,
    fp INTEGER NOT NULL DEFAULT 0,
    fn INTEGER NOT NULL DEFAULT 0,
    tn INTEGER NOT NULL DEFAULT 0,
    category_metrics_json TEXT NOT NULL DEFAULT '{}',
    category_breakdown_json TEXT NOT NULL DEFAULT '{}',
    details_json TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS query_response_cache (
    cache_key TEXT PRIMARY KEY,
    normalized_question TEXT NOT NULL,
    corpus_version TEXT NOT NULL,
    response_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def normalize_question(question: str) -> str:
    return " ".join(question.strip().lower().split())


def make_cache_key(
    question: str,
    corpus_version: str,
    include_repealed: bool = False,
    as_of_year: int | None = None,
    response_mode: str = "research",
) -> str:
    normalized = normalize_question(question)
    year_key = "none" if as_of_year is None else str(as_of_year)
    payload = (
        f"{corpus_version}::mode={response_mode}::repealed={int(include_repealed)}"
        f"::as_of={year_key}::{normalized}"
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


_TRANSIENT_REASON_PREFIXES = (
    "SYNTHESIS_TIMEOUT",
    "RATE_LIMITED",
    "EMPTY_DRAFT",
    "MODEL_UNAVAILABLE",
)
_ABSTENTION_CACHE_TTL_SECONDS = 300


def _is_transient_response(response: NyayaResearchResponse) -> bool:
    reason = response.verification.reason.strip()
    upper = reason.upper()
    if upper.startswith(_TRANSIENT_REASON_PREFIXES):
        return True
    return "429" in upper or "RESOURCE_EXHAUSTED" in upper or "TIMED OUT" in upper


class NyayaDatabase:
    """Async SQLite persistence layer for query traces and golden-set evaluation runs."""

    def __init__(self, db_path: str | Path = "./data/nyaya_rag.db", timeout: float = 30.0) -> None:
        self.db_path = Path(db_path)
        self.timeout = timeout

    async def initialize(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        async with aiosqlite.connect(self.db_path, timeout=self.timeout) as db:
            await db.executescript(SCHEMA_SQL)
            cursor = await db.execute("PRAGMA table_info(eval_runs)")
            existing_cols = {str(row[1]) for row in await cursor.fetchall()}
            migrations: tuple[tuple[str, str], ...] = (
                ("p50_latency_ms", "REAL NOT NULL DEFAULT 0.0"),
                ("p95_latency_ms", "REAL NOT NULL DEFAULT 0.0"),
                ("mean_latency_ms", "REAL NOT NULL DEFAULT 0.0"),
                ("tp", "INTEGER NOT NULL DEFAULT 0"),
                ("fp", "INTEGER NOT NULL DEFAULT 0"),
                ("fn", "INTEGER NOT NULL DEFAULT 0"),
                ("tn", "INTEGER NOT NULL DEFAULT 0"),
                ("category_metrics_json", "TEXT NOT NULL DEFAULT '{}'"),
                ("category_breakdown_json", "TEXT NOT NULL DEFAULT '{}'"),
            )
            for col_name, col_def in migrations:
                if col_name not in existing_cols:
                    await db.execute(f"ALTER TABLE eval_runs ADD COLUMN {col_name} {col_def}")
            await db.commit()

    async def log_query(
        self,
        question: str,
        response: NyayaResearchResponse,
    ) -> int:
        created_at = datetime.now(UTC).isoformat()
        cited_json = json.dumps(response.cited_chunk_ids)
        retrieved_json = json.dumps(list(response.retrieved_chunks.keys()))

        async with aiosqlite.connect(self.db_path, timeout=self.timeout) as db:
            cursor = await db.execute(
                """
                INSERT INTO query_audit_logs (
                    created_at,
                    question,
                    answer,
                    abstained,
                    verified,
                    cited_chunk_ids_json,
                    retrieved_chunk_ids_json,
                    verification_reason
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    created_at,
                    question,
                    response.answer,
                    1 if response.abstained else 0,
                    1 if response.verified else 0,
                    cited_json,
                    retrieved_json,
                    response.verification.reason,
                ),
            )
            await db.commit()
            return int(cursor.lastrowid or 0)

    async def save_eval_run(
        self,
        dataset_path: str,
        top_k: int,
        summary: dict[str, Any],
        details: list[dict[str, Any]],
    ) -> int:
        created_at = datetime.now(UTC).isoformat()
        async with aiosqlite.connect(self.db_path, timeout=self.timeout) as db:
            cursor = await db.execute(
                """
                INSERT INTO eval_runs (
                    created_at,
                    dataset_path,
                    top_k,
                    total_cases,
                    recall_at_k,
                    temporal_violation_rate,
                    abstention_accuracy,
                    abstention_precision,
                    abstention_recall,
                    p50_latency_ms,
                    p95_latency_ms,
                    mean_latency_ms,
                    tp,
                    fp,
                    fn,
                    tn,
                    category_metrics_json,
                    category_breakdown_json,
                    details_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    created_at,
                    dataset_path,
                    top_k,
                    int(summary["total_cases"]),
                    float(summary["recall_at_k"]),
                    float(summary["temporal_violation_rate"]),
                    float(summary["abstention_accuracy"]),
                    float(summary["abstention_precision"]),
                    float(summary["abstention_recall"]),
                    float(summary.get("p50_latency_ms", 0.0)),
                    float(summary.get("p95_latency_ms", 0.0)),
                    float(summary.get("mean_latency_ms", 0.0)),
                    int(summary.get("tp", 0)),
                    int(summary.get("fp", 0)),
                    int(summary.get("fn", 0)),
                    int(summary.get("tn", 0)),
                    json.dumps(
                        summary.get("category_metrics") or summary.get("category_breakdown", {})
                    ),
                    json.dumps(
                        summary.get("category_breakdown") or summary.get("category_metrics", {})
                    ),
                    json.dumps(details),
                ),
            )
            await db.commit()
            return int(cursor.lastrowid or 0)

    async def get_eval_runs(self, limit: int = 20) -> list[dict[str, Any]]:
        bounded_limit = max(1, min(limit, 100))
        async with aiosqlite.connect(self.db_path, timeout=self.timeout) as db:
            cursor = await db.execute(
                """
                SELECT
                    id,
                    created_at,
                    dataset_path,
                    top_k,
                    total_cases,
                    recall_at_k,
                    temporal_violation_rate,
                    abstention_accuracy,
                    abstention_precision,
                    abstention_recall,
                    p50_latency_ms,
                    p95_latency_ms,
                    mean_latency_ms,
                    tp,
                    fp,
                    fn,
                    tn,
                    category_metrics_json,
                    category_breakdown_json
                FROM eval_runs
                ORDER BY id DESC
                LIMIT ?
                """,
                (bounded_limit,),
            )
            rows = await cursor.fetchall()

        runs: list[dict[str, Any]] = []
        for row in rows:
            cat_metrics = json.loads(str(row[17] or row[18] or "{}"))
            runs.append(
                {
                    "id": int(row[0]),
                    "created_at": str(row[1]),
                    "dataset_path": str(row[2]),
                    "top_k": int(row[3]),
                    "total_cases": int(row[4]),
                    "recall_at_k": float(row[5]),
                    "temporal_violation_rate": float(row[6]),
                    "abstention_accuracy": float(row[7]),
                    "abstention_precision": float(row[8]),
                    "abstention_recall": float(row[9]),
                    "p50_latency_ms": float(row[10]),
                    "p95_latency_ms": float(row[11]),
                    "mean_latency_ms": float(row[12]),
                    "tp": int(row[13]),
                    "fp": int(row[14]),
                    "fn": int(row[15]),
                    "tn": int(row[16]),
                    "category_metrics": cat_metrics,
                    "category_breakdown": cat_metrics,
                }
            )
        return runs

    async def get_cached_response(
        self,
        question: str,
        corpus_version: str,
        include_repealed: bool = False,
        as_of_year: int | None = None,
        response_mode: str = "research",
    ) -> NyayaResearchResponse | None:
        cache_key = make_cache_key(
            question=question,
            corpus_version=corpus_version,
            include_repealed=include_repealed,
            as_of_year=as_of_year,
            response_mode=response_mode,
        )
        async with aiosqlite.connect(self.db_path, timeout=self.timeout) as db:
            cursor = await db.execute(
                "SELECT response_json, created_at FROM query_response_cache WHERE cache_key = ?",
                (cache_key,),
            )
            row = await cursor.fetchone()
            if row is None:
                return None
            cached = NyayaResearchResponse.model_validate_json(str(row[0]))
            if _is_transient_response(cached):
                await db.execute(
                    "DELETE FROM query_response_cache WHERE cache_key = ?",
                    (cache_key,),
                )
                await db.commit()
                return None
            if cached.abstained:
                try:
                    created_dt = datetime.fromisoformat(str(row[1]))
                    age_s = (datetime.now(UTC) - created_dt).total_seconds()
                    if age_s > _ABSTENTION_CACHE_TTL_SECONDS:
                        await db.execute(
                            "DELETE FROM query_response_cache WHERE cache_key = ?",
                            (cache_key,),
                        )
                        await db.commit()
                        return None
                except ValueError:
                    return None
            return cached

    async def set_cached_response(
        self,
        question: str,
        corpus_version: str,
        response: NyayaResearchResponse,
        include_repealed: bool = False,
        as_of_year: int | None = None,
        response_mode: str = "research",
    ) -> None:
        if _is_transient_response(response):
            return
        cache_key = make_cache_key(
            question=question,
            corpus_version=corpus_version,
            include_repealed=include_repealed,
            as_of_year=as_of_year,
            response_mode=response_mode,
        )
        normalized = normalize_question(question)
        created_at = datetime.now(UTC).isoformat()
        response_json = response.model_dump_json()

        async with aiosqlite.connect(self.db_path, timeout=self.timeout) as db:
            await db.execute(
                """
                INSERT INTO query_response_cache (
                    cache_key,
                    normalized_question,
                    corpus_version,
                    response_json,
                    created_at
                ) VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(cache_key) DO UPDATE SET
                    response_json = excluded.response_json,
                    created_at = excluded.created_at
                """,
                (cache_key, normalized, corpus_version, response_json, created_at),
            )
            await db.commit()