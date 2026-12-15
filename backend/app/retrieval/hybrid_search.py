from __future__ import annotations

import logging
import re
import sqlite3
import sys
import time
from collections import OrderedDict
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import chromadb
import huggingface_hub.file_download as hf_file_download
from chromadb.api.types import Metadata
from fastembed import TextEmbedding

from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus
from app.retrieval.reranker import LegalCrossEncoderReranker, ScoredChunk


@dataclass(slots=True)
class SearchFilters:
    include_repealed: bool = False
    doc_type: DocumentType | None = None
    min_year: int | None = None
    max_year: int | None = None
    corpus_version: str | None = None


_FTS_TOKEN_PATTERN = re.compile(r"[A-Za-z0-9_():]+")


def _build_fts5_query(query: str) -> str:
    """Converts a free-text legal query into a safe FTS5 MATCH expression."""
    tokens: list[str] = []
    seen: set[str] = set()
    for raw_token in _FTS_TOKEN_PATTERN.findall(query):
        cleaned = raw_token.strip("():")
        colon_underscored = cleaned.replace(":", "_")
        candidates = [raw_token, cleaned, colon_underscored]
        if ":" in cleaned:
            candidates.extend(part for part in cleaned.split(":") if part)
        for candidate in candidates:
            if candidate and candidate not in seen:
                seen.add(candidate)
                escaped = candidate.replace('"', '""')
                tokens.append(f'"{escaped}"')
    return " OR ".join(tokens)


def deduplicate_chunks(
    chunks: list[LegalChunk],
    corpus_version: str | None = None,
) -> tuple[list[LegalChunk], list[str]]:
    """Deduplicates chunks by chunk_id, keeping the richest text and returning duplicate IDs."""
    deduped: dict[str, LegalChunk] = {}
    duplicate_ids: list[str] = []
    for chunk in chunks:
        if corpus_version is not None:
            updated_meta = chunk.metadata.model_copy(update={"corpus_version": corpus_version})
            chunk = chunk.model_copy(update={"metadata": updated_meta})
        existing = deduped.get(chunk.chunk_id)
        if existing is None:
            deduped[chunk.chunk_id] = chunk
        else:
            duplicate_ids.append(chunk.chunk_id)
            if len(chunk.text.strip()) > len(existing.text.strip()):
                deduped[chunk.chunk_id] = chunk
    return list(deduped.values()), list(dict.fromkeys(duplicate_ids))


class HybridLegalRetriever:
    """Hybrid dense (ChromaDB + FastEmbed) + persistent SQLite FTS5 retriever with RRF."""

    def __init__(
        self,
        collection_name: str = "nyaya_rag_corpus",
        persist_directory: str = "./data/chroma",
        dense_model: str = "BAAI/bge-small-en-v1.5",
        sparse_model: str = "Qdrant/bm25",
        reranker: LegalCrossEncoderReranker | None = None,
        rrf_k: int = 60,
        max_cache_size: int = 2048,
    ) -> None:
        self.collection_name = collection_name
        self.rrf_k = rrf_k
        self._max_cache_size = max(0, max_cache_size)
        if sys.platform == "win32":
            hf_file_download.are_symlinks_supported = lambda *_a, **_kw: False

        self._persist_dir = Path(persist_directory)
        self._persist_dir.mkdir(parents=True, exist_ok=True)
        self._fts_db_path = self._persist_dir / f"{collection_name}_fts.db"
        self._init_fts_db()

        self._active_corpus_version: str | None = self._get_corpus_state("active_corpus_version")
        persisted_collection = self._get_corpus_state("active_collection_name")
        if persisted_collection:
            self.collection_name = persisted_collection

        self._client = chromadb.PersistentClient(path=persist_directory)
        self._collection = self._client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )
        self._dense_encoder = TextEmbedding(model_name=dense_model)
        # Retain sparse_model parameter for API compatibility; lexical search runs via SQLite FTS5
        self._sparse_model_name = sparse_model
        self._reranker = reranker
        self._chunk_store: OrderedDict[str, LegalChunk] = OrderedDict()
        self._stats_cache: dict[str, Any] | None = None
        self._last_rerank_ms: ContextVar[float] = ContextVar(
            f"nyaya_rerank_ms_{id(self)}",
            default=0.0,
        )

    @property
    def last_rerank_ms(self) -> float:
        """Duration in milliseconds of the most recent rerank step in this async context."""
        return self._last_rerank_ms.get()

    def _connect_fts(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._fts_db_path, timeout=30.0)
        conn.execute("PRAGMA journal_mode=WAL;")
        return conn

    def _init_fts_db(self) -> None:
        with self._connect_fts() as conn:
            conn.execute(
                """
                CREATE VIRTUAL TABLE IF NOT EXISTS fts_chunks USING fts5(
                    chunk_id UNINDEXED,
                    text,
                    corpus_version UNINDEXED,
                    tokenize="unicode61 tokenchars '_()'"
                );
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS corpus_state (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def _get_corpus_state(self, key: str) -> str | None:
        with self._connect_fts() as conn:
            row = conn.execute(
                "SELECT value FROM corpus_state WHERE key = ?",
                (key,),
            ).fetchone()
        return str(row[0]) if row is not None else None

    def _set_corpus_state(self, key: str, value: str) -> None:
        with self._connect_fts() as conn:
            conn.execute(
                """
                INSERT INTO corpus_state (key, value) VALUES (?, ?)
                ON CONFLICT(key) DO UPDATE SET value = excluded.value
                """,
                (key, value),
            )

    def _cache_put(self, chunk: LegalChunk) -> None:
        if self._max_cache_size <= 0:
            return
        if chunk.chunk_id in self._chunk_store:
            self._chunk_store.move_to_end(chunk.chunk_id)
            self._chunk_store[chunk.chunk_id] = chunk
            return
        self._chunk_store[chunk.chunk_id] = chunk
        while len(self._chunk_store) > self._max_cache_size:
            self._chunk_store.popitem(last=False)

    @property
    def active_corpus_version(self) -> str | None:
        """Currently active corpus version used when no explicit version filter is passed."""
        return self._active_corpus_version

    @property
    def indexed_sparse_count(self) -> int:
        """Number of chunks indexed in the persistent SQLite FTS5 store."""
        with self._connect_fts() as conn:
            if self._active_corpus_version is not None:
                row = conn.execute(
                    "SELECT COUNT(*) FROM fts_chunks WHERE corpus_version = ?",
                    (self._active_corpus_version,),
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) FROM fts_chunks").fetchone()
        return int(row[0]) if row is not None else 0

    @property
    def indexed_dense_count(self) -> int:
        """Number of chunks persisted in the active ChromaDB dense collection."""
        return int(self._collection.count())

    def publish_corpus_version(
        self,
        corpus_version: str,
        collection_name: str | None = None,
    ) -> None:
        """Atomically activates a corpus version and optionally swaps the Chroma collection."""
        self._set_corpus_state("active_corpus_version", corpus_version)
        self._active_corpus_version = corpus_version

        if collection_name is not None and collection_name != self.collection_name:
            self._collection = self._client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"},
            )
            self.collection_name = collection_name
            self._set_corpus_state("active_collection_name", collection_name)
            self._chunk_store.clear()
        self._stats_cache = None

    def get_corpus_stats(self) -> dict[str, Any]:
        """Returns cached counts by doc_type and legal status for the active corpus."""
        if self._stats_cache is not None:
            return self._stats_cache

        by_doc_type: dict[str, int] = {"statute": 0, "judgment": 0}
        by_status: dict[str, int] = {"ACTIVE": 0, "REPEALED": 0}

        where_filter: dict[str, Any] | None = (
            {"corpus_version": {"$eq": self._active_corpus_version}}
            if self._active_corpus_version is not None
            else None
        )
        kwargs: dict[str, Any] = {"include": ["metadatas"]}
        if where_filter is not None:
            kwargs["where"] = where_filter

        fetched = self._collection.get(**kwargs)
        metas = fetched.get("metadatas") or []
        for meta in metas:
            if meta is None:
                continue
            doc_type = str(meta.get("doc_type") or "unknown").lower()
            by_doc_type[doc_type] = by_doc_type.get(doc_type, 0) + 1

            status_val = str(meta.get("status") or "active").upper()
            by_status[status_val] = by_status.get(status_val, 0) + 1

        stats = {
            "total_chunks": len(metas),
            "by_doc_type": by_doc_type,
            "by_status": by_status,
            "active_corpus_version": self._active_corpus_version,
        }
        self._stats_cache = stats
        return stats

    def get_chunk(self, chunk_id: str) -> LegalChunk | None:
        """Fetches a single chunk by ID, hydrating from ChromaDB if not cached."""
        normalized = chunk_id.strip().upper()
        if not normalized:
            return None
        hydrated = self._hydrate_chunks([normalized])
        return hydrated.get(normalized)

    def index_chunks(
        self,
        chunks: list[LegalChunk],
        batch_size: int = 128,
        corpus_version: str | None = None,
        activate: bool = False,
        target_collection_name: str | None = None,
    ) -> None:
        if not chunks:
            return

        # Deduplicate deterministically so re-indexing the same chunk_id is idempotent
        unique_chunks, duplicate_ids = deduplicate_chunks(chunks, corpus_version=corpus_version)
        if duplicate_ids:
            logging.getLogger(__name__).info(
                "Deduplicated %d repeated chunk_id(s) during index_chunks: %s",
                len(duplicate_ids),
                ", ".join(duplicate_ids[:10]),
            )

        target_collection = self._collection
        if target_collection_name is not None and target_collection_name != self.collection_name:
            target_collection = self._client.get_or_create_collection(
                name=target_collection_name,
                metadata={"hnsw:space": "cosine"},
            )

        for start in range(0, len(unique_chunks), batch_size):
            batch = unique_chunks[start : start + batch_size]
            ids = [c.chunk_id for c in batch]
            texts = [c.text for c in batch]
            metadatas: list[Metadata] = [
                dict(c.metadata.to_chroma_metadata()) for c in batch
            ]

            dense_vecs = [vec.tolist() for vec in self._dense_encoder.embed(texts)]
            target_collection.upsert(
                ids=ids,
                documents=texts,
                metadatas=metadatas,
                embeddings=dense_vecs,
            )

            with self._connect_fts() as conn:
                conn.executemany(
                    "DELETE FROM fts_chunks WHERE chunk_id = ?",
                    [(c.chunk_id,) for c in batch],
                )
                conn.executemany(
                    "INSERT INTO fts_chunks (chunk_id, text, corpus_version) VALUES (?, ?, ?)",
                    [
                        (
                            c.chunk_id,
                            f"{c.text}\n{' '.join(c.metadata.search_aliases)}".strip(),
                            c.metadata.corpus_version,
                        )
                        for c in batch
                    ],
                )

            if target_collection is self._collection:
                for chunk in batch:
                    self._cache_put(chunk)

        self._stats_cache = None

        if activate and corpus_version is not None:
            self.publish_corpus_version(
                corpus_version=corpus_version,
                collection_name=target_collection_name,
            )

    def _effective_corpus_version(self, filters: SearchFilters) -> str | None:
        return filters.corpus_version if filters.corpus_version is not None else self._active_corpus_version

    def _build_where_filter(self, filters: SearchFilters) -> dict[str, Any] | None:
        clauses: list[dict[str, Any]] = []

        if not filters.include_repealed:
            clauses.append({"status": {"$eq": LegalStatus.ACTIVE.value}})

        if filters.doc_type is not None:
            clauses.append({"doc_type": {"$eq": filters.doc_type.value}})

        if filters.min_year is not None:
            clauses.append({"year": {"$gte": filters.min_year}})

        if filters.max_year is not None:
            clauses.append({"year": {"$lte": filters.max_year}})

        effective_version = self._effective_corpus_version(filters)
        if effective_version is not None:
            clauses.append({"corpus_version": {"$eq": effective_version}})

        if not clauses:
            return None
        if len(clauses) == 1:
            return clauses[0]
        return {"$and": clauses}

    def _dense_search(
        self, query: str, where_filter: dict[str, Any] | None, top_n: int
    ) -> list[str]:
        query_vec = next(iter(self._dense_encoder.embed([query]))).tolist()
        kwargs: dict[str, Any] = {
            "query_embeddings": [query_vec],
            "n_results": top_n,
            "include": ["documents", "metadatas"],
        }
        if where_filter is not None:
            kwargs["where"] = where_filter

        result = self._collection.query(**kwargs)
        raw_ids = result.get("ids") or [[]]
        return list(raw_ids[0])

    def _sparse_search(
        self,
        query: str,
        allowed_ids: set[str] | None,
        top_n: int,
        corpus_version: str | None = None,
    ) -> list[str]:
        fts_query = _build_fts5_query(query)
        if not fts_query:
            return []

        sql_parts = ["SELECT chunk_id FROM fts_chunks WHERE fts_chunks MATCH ?"]
        params: list[Any] = [fts_query]

        if corpus_version is not None:
            sql_parts.append("AND corpus_version = ?")
            params.append(corpus_version)

        # Fetch a slightly larger slice before applying allowed_ids filter
        fetch_limit = max(top_n * 4, 50)
        sql_parts.append("ORDER BY bm25(fts_chunks) ASC LIMIT ?")
        params.append(fetch_limit)

        with self._connect_fts() as conn:
            rows = conn.execute(" ".join(sql_parts), params).fetchall()

        matched: list[str] = []
        for (cid,) in rows:
            cid_str = str(cid)
            if allowed_ids is not None and cid_str not in allowed_ids:
                continue
            matched.append(cid_str)
            if len(matched) >= top_n:
                break
        return matched

    def _hydrate_chunks(self, chunk_ids: list[str]) -> dict[str, LegalChunk]:
        result: dict[str, LegalChunk] = {}
        missing: list[str] = []
        for cid in chunk_ids:
            if cid in self._chunk_store:
                self._chunk_store.move_to_end(cid)
                result[cid] = self._chunk_store[cid]
            else:
                missing.append(cid)

        if missing:
            fetched = self._collection.get(ids=missing, include=["documents", "metadatas"])
            fetched_ids = fetched.get("ids") or []
            fetched_docs = fetched.get("documents") or []
            fetched_metas = fetched.get("metadatas") or []

            for cid, doc_text, meta in zip(
                fetched_ids, fetched_docs, fetched_metas, strict=True
            ):
                if doc_text is None or meta is None:
                    continue
                superseded_raw = str(meta.get("superseded_by", ""))
                supersedes_raw = str(meta.get("supersedes", ""))
                parsed_meta = ChunkMetadata(
                    doc_type=DocumentType(str(meta["doc_type"])),
                    status=LegalStatus(str(meta["status"])),
                    act_or_citation=str(meta["act_or_citation"]),
                    section_or_para=str(meta["section_or_para"]),
                    parent_heading=str(meta.get("parent_heading") or "") or None,
                    year=int(str(meta["year"])),
                    court=str(meta.get("court") or "") or None,
                    superseded_by=[x for x in superseded_raw.split(",") if x],
                    supersedes=[x for x in supersedes_raw.split(",") if x],
                    corpus_version=str(meta.get("corpus_version") or "v1"),
                    ingested_at=str(meta.get("ingested_at") or ""),
                    search_aliases=[
                        x for x in str(meta.get("search_aliases", "")).split("|") if x
                    ],
                    source_extraction_method=str(
                        meta.get("source_extraction_method") or "text_layer"
                    ),
                )
                chunk = LegalChunk(
                    chunk_id=cid,
                    text=doc_text,
                    metadata=parsed_meta,
                )
                self._cache_put(chunk)
                result[cid] = chunk

        return {cid: result[cid] for cid in chunk_ids if cid in result}

    def retrieve(
        self,
        query: str,
        filters: SearchFilters | None = None,
        candidate_k: int = 20,
        top_k: int = 5,
    ) -> list[ScoredChunk]:
        active_filters = filters or SearchFilters()
        where_filter = self._build_where_filter(active_filters)
        effective_version = self._effective_corpus_version(active_filters)

        dense_ids = self._dense_search(query, where_filter, top_n=candidate_k)

        allowed_ids: set[str] | None = None
        if where_filter is not None:
            matched = self._collection.get(where=where_filter, include=[])
            allowed_ids = set(matched.get("ids") or [])

        sparse_ids = self._sparse_search(
            query,
            allowed_ids=allowed_ids,
            top_n=candidate_k,
            corpus_version=effective_version,
        )

        rrf_scores: dict[str, float] = {}
        for rank, cid in enumerate(dense_ids, start=1):
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (self.rrf_k + rank)

        for rank, cid in enumerate(sparse_ids, start=1):
            rrf_scores[cid] = rrf_scores.get(cid, 0.0) + 1.0 / (self.rrf_k + rank)

        ranked_ids = sorted(rrf_scores.keys(), key=lambda cid: rrf_scores[cid], reverse=True)[
            :candidate_k
        ]
        hydrated = self._hydrate_chunks(ranked_ids)

        candidates = [
            ScoredChunk(chunk=hydrated[cid], rrf_score=rrf_scores[cid])
            for cid in ranked_ids
            if cid in hydrated
        ]

        if self._reranker is not None:
            rerank_start = time.perf_counter()
            reranked = self._reranker.rerank(
                query=query,
                candidates=candidates,
                top_k=max(top_k, 8),
            )
            sec_match = re.search(r"\b(?:section|sec\.?)\s+(\d+[A-Z]?)\b(?!\s*\()", query, re.I)
            if sec_match is not None:
                target_sec = sec_match.group(1).upper()
                for item in reranked:
                    if (
                        item.chunk.metadata.section_or_para.upper()
                        in {target_sec, f"{target_sec}(1)"}
                        and item.rerank_score is not None
                    ):
                        item.rerank_score += 0.8
                reranked.sort(key=lambda item: item.rerank_score or 0.0, reverse=True)
            self._last_rerank_ms.set((time.perf_counter() - rerank_start) * 1000.0)
            return reranked[:top_k]

        self._last_rerank_ms.set(0.0)
        return candidates[:top_k]
