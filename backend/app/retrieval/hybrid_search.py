from __future__ import annotations

import logging
import re
import sqlite3
import sys
import threading
import time
from collections import OrderedDict
from collections.abc import Iterator
from contextvars import ContextVar
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path
from typing import Any, cast

import chromadb
import huggingface_hub.file_download as hf_file_download
import numpy as np
from chromadb.api.types import Metadata
from fastembed import TextEmbedding

from app.ingestion.crosswalk import load_crosswalk_rows, section_base_id
from app.ingestion.older_judgments import ONLY_WHEN_NAMED, display_citation, key_from_citation
from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus
from app.retrieval.everyday_questions import EverydayQuestions
from app.retrieval.legal_terms import expand_query
from app.retrieval.reranker import LegalCrossEncoderReranker, ScoredChunk
from app.retrieval.section_index import SectionIndex, fuse_by_section, section_of

# How much each search counts. Fitted on the older questions in evals/accuracy_set.json, never on
# the "final" ones, and cross-checked on questions left out of each fit.
_WEIGHTS = {"dense": 1.2, "titles": 0.5, "words": 1.0, "exact": 0.6}
_LAY_TERM_WEIGHTS = {"dense": 0.6, "titles": 0.9, "words": 1.0}
_EVERYDAY_WEIGHTS = {"meaning": 0.75, "words": 0.3}
# A rank says one section beat another, not by how much. These add how close each match was.
_CLOSENESS_WEIGHTS = {"dense": 0.73, "titles": 0.17, "everyday": 0.72}
# Procedure sections mention every kind of offence, so they surface for questions about crimes.
_PROCEDURE_PREFIX = "BNSS_"
_PROCEDURE_PENALTY = 0.076
_EVERYDAY_DEPTH = 30
_FUSION_DEPTH = 100
_RERANK_DEPTH = 12
_RERANK_WEIGHT = 0.4
_FUSION_K = 5
# A repeated paragraph number marks a passage quoted from an earlier judgment. It isn't this
# court's own reasoning, so it ranks below paragraphs that are.
_QUOTED_PARA_RE = re.compile(r"_PARA_\d+_V\d+")
_QUOTED_WEIGHT = 0.6
_PAGE_SIZE = 500


@lru_cache(maxsize=1)
def _old_sections() -> dict[str, list[str]]:
    """The repealed sections each current section replaced."""
    found: dict[str, list[str]] = {}
    for row in load_crosswalk_rows():
        if row.current_id is not None:
            old = found.setdefault(section_base_id(row.current_id), [])
            if section_base_id(row.legacy_id) not in old:
                old.append(section_base_id(row.legacy_id))
    return found


def with_old_sections(sections: list[str]) -> list[str]:
    """Follows each section with the ones it replaced.

    Everyday questions are written for the law in force. The same questions fit the old law, so a
    search of repealed Acts can use them too; the usual filters drop whichever isn't wanted.
    """
    return [s for section in sections for s in (section, *_old_sections().get(section, []))]


@dataclass(slots=True)
class SearchFilters:
    include_repealed: bool = False
    doc_type: DocumentType | None = None
    min_year: int | None = None
    max_year: int | None = None
    corpus_version: str | None = None
    citations: tuple[str, ...] = ()
    # Judgments to leave out unless ``citations`` asks for them.
    leave_out: tuple[str, ...] = ()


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
        encoder_threads: int | None = None,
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
        # The arena never gives memory back, which matters on a host with 512 MB.
        self._dense_encoder = TextEmbedding(
            model_name=dense_model, threads=encoder_threads, enable_cpu_mem_arena=False
        )
        # Retain sparse_model parameter for API compatibility; lexical search runs via SQLite FTS5
        self._sparse_model_name = sparse_model
        self._reranker = reranker
        self._chunk_store: OrderedDict[str, LegalChunk] = OrderedDict()
        self._stats_cache: dict[str, Any] | None = None
        self._section_index: SectionIndex | None = None
        self._section_index_lock = threading.Lock()
        self._everyday = EverydayQuestions.load()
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
        self._section_index = None

    def _stored_passages(
        self, where: dict[str, Any] | None, include: list[str]
    ) -> Iterator[tuple[str, dict[str, Any], str]]:
        """(chunk_id, metadata, text) for each match, read in pages to keep memory low."""
        offset = 0
        while True:
            page: dict[str, Any] = dict(
                self._collection.get(
                    where=where, include=cast(Any, include), limit=_PAGE_SIZE, offset=offset
                )
            )
            ids = page["ids"]
            metas = page.get("metadatas") or [None] * len(ids)
            texts = page.get("documents") or [None] * len(ids)
            for cid, meta, text in zip(ids, metas, texts, strict=True):
                yield cid, dict(meta or {}), text or ""
            if len(ids) < _PAGE_SIZE:
                return
            offset += _PAGE_SIZE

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
        total = 0
        for _, meta, _ in self._stored_passages(where_filter, ["metadatas"]):
            total += 1
            doc_type = str(meta.get("doc_type") or "unknown").lower()
            by_doc_type[doc_type] = by_doc_type.get(doc_type, 0) + 1

            status_val = str(meta.get("status") or "active").upper()
            by_status[status_val] = by_status.get(status_val, 0) + 1

        stats = {
            "total_chunks": total,
            "by_doc_type": by_doc_type,
            "by_status": by_status,
            "active_corpus_version": self._active_corpus_version,
        }
        self._stats_cache = stats
        return stats

    def get_chunk(self, chunk_id: str) -> LegalChunk | None:
        """Fetches a chunk by ID, hydrating from ChromaDB if not cached.

        A section split into subsections has no chunk of its own, so its ID resolves to
        subsection (1): ``IPC_1860_SEC_376_REPEALED`` to ``IPC_1860_SEC_376_SUB_1_REPEALED``.
        """
        normalized = chunk_id.strip().upper()
        if not normalized:
            return None
        candidates = [normalized]
        section = re.fullmatch(r"([A-Z]+_\d{4}_SEC_\d+[A-Z]*)(_REPEALED)?", normalized)
        if section is not None:
            candidates.append(f"{section.group(1)}_SUB_1{section.group(2) or ''}")
        hydrated = self._hydrate_chunks(candidates)
        return next((hydrated[cid] for cid in candidates if cid in hydrated), None)

    def get_section_chunks(self, section_id: str) -> list[LegalChunk]:
        """Fetches every chunk of a section or subsection in reading order, long provisos included.

        State amendments are left out.
        """
        section = re.fullmatch(
            r"([A-Z]+_\d{4}_SEC_\d+[A-Z]*(?:_SUB_[A-Z0-9]+)?)(_REPEALED)?",
            section_id.strip().upper(),
        )
        if section is None:
            return []
        base, suffix = section.group(1), section.group(2) or ""
        sql = (
            "SELECT chunk_id FROM fts_chunks WHERE (chunk_id = ? OR chunk_id GLOB ?) "
            "AND chunk_id NOT GLOB '*_STATE_AMENDMENTS_*'"
        )
        params = [f"{base}{suffix}", f"{base}_*{suffix}"]
        if self._active_corpus_version is not None:
            sql += " AND corpus_version = ?"
            params.append(self._active_corpus_version)
        with self._connect_fts() as conn:
            ids = [str(row[0]) for row in conn.execute(f"{sql} ORDER BY rowid", params)]
        return list(self._hydrate_chunks(ids).values()) if ids else []

    def active_statute_chunks(self) -> list[tuple[str, str, str]]:
        """(chunk_id, title, text) for every passage of law in force, in reading order."""
        where = self._build_where_filter(SearchFilters(doc_type=DocumentType.STATUTE))
        stored = self._collection.get(where=where, include=["documents", "metadatas"])
        rows = zip(stored["ids"], stored["metadatas"] or [], stored["documents"] or [], strict=True)
        return [
            (cid, str((meta or {}).get("parent_heading") or ""), text) for cid, meta, text in rows
        ]

    def best_matches(self, query: str, chunks: list[LegalChunk], limit: int) -> list[LegalChunk]:
        """The chunks closest to the query, in reading order. For picking among subsections."""
        if len(chunks) <= limit:
            return chunks
        stored = self._collection.get(ids=[c.chunk_id for c in chunks], include=["embeddings"])
        vectors = np.asarray(stored["embeddings"], dtype=np.float32)
        scores = dict(zip(stored["ids"], vectors @ self._embed_query(query), strict=True))
        best = sorted(chunks, key=lambda c: scores.get(c.chunk_id, 0.0), reverse=True)[:limit]
        return [c for c in chunks if c in best]

    def list_judgments(self) -> list[dict[str, Any]]:
        """Lists the indexed judgments with their paragraph counts."""
        where = self._build_where_filter(SearchFilters(doc_type=DocumentType.JUDGMENT))
        metas = self._collection.get(where=where, include=["metadatas"]).get("metadatas") or []
        cases: dict[str, dict[str, Any]] = {}
        for meta in metas:
            key = str(meta["act_or_citation"])
            case = cases.setdefault(
                key,
                {
                    "key": key,
                    "citation": display_citation(key),
                    "title": str(meta.get("parent_heading") or ""),
                    "year": int(str(meta["year"])),
                    "paragraphs": 0,
                },
            )
            case["paragraphs"] += 1
        return sorted(cases.values(), key=lambda c: (-int(c["year"]), str(c["citation"])))

    def get_judgment_chunks(self, citation: str) -> list[LegalChunk]:
        """Fetches a judgment's paragraphs in reading order, given ``2020 INSC 453`` or similar."""
        key = key_from_citation(citation)
        if re.fullmatch(r"\d{4}_[A-Z]+_\d+", key) is None:
            return []
        sql = "SELECT chunk_id FROM fts_chunks WHERE chunk_id GLOB ?"
        params = [f"{key}_*"]
        if self._active_corpus_version is not None:
            sql += " AND corpus_version = ?"
            params.append(self._active_corpus_version)
        with self._connect_fts() as conn:
            ids = [str(row[0]) for row in conn.execute(f"{sql} ORDER BY rowid", params)]
        return list(self._hydrate_chunks(ids).values()) if ids else []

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
            metadatas: list[Metadata] = [dict(c.metadata.to_chroma_metadata()) for c in batch]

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
        self._section_index = None

        if activate and corpus_version is not None:
            self.publish_corpus_version(
                corpus_version=corpus_version,
                collection_name=target_collection_name,
            )

    def _effective_corpus_version(self, filters: SearchFilters) -> str | None:
        return (
            filters.corpus_version
            if filters.corpus_version is not None
            else self._active_corpus_version
        )

    def _build_where_filter(self, filters: SearchFilters) -> dict[str, Any] | None:
        clauses: list[dict[str, Any]] = []

        if not filters.include_repealed:
            clauses.append({"status": {"$eq": LegalStatus.ACTIVE.value}})

        if filters.doc_type is not None:
            clauses.append({"doc_type": {"$eq": filters.doc_type.value}})

        if filters.citations:
            clauses.append({"act_or_citation": {"$in": list(filters.citations)}})
        elif filters.leave_out:
            clauses.append({"act_or_citation": {"$nin": list(filters.leave_out)}})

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

    def _get_section_index(self) -> SectionIndex:
        """Builds the title and stemmed-word index on first use."""
        with self._section_index_lock:
            if self._section_index is None:
                where: dict[str, Any] | None = None
                if self._active_corpus_version is not None:
                    where = {"corpus_version": {"$eq": self._active_corpus_version}}
                self._section_index = SectionIndex(
                    (
                        # Every paragraph of a judgment shares its case name.
                        (cid, str(meta.get("parent_heading") or "") if "_SEC_" in cid else "", text)
                        for cid, meta, text in self._stored_passages(
                            where, ["documents", "metadatas"]
                        )
                    ),
                    embed=self._dense_encoder.embed,
                    cache_path=self._persist_dir / f"{self.collection_name}_titles.npz",
                )
            return self._section_index

    def _embed_query(self, query: str) -> np.ndarray:
        return np.asarray(next(iter(self._dense_encoder.embed([query]))), dtype=np.float32)

    def _dense_search(
        self, query_vec: np.ndarray, where_filter: dict[str, Any] | None, top_n: int
    ) -> list[str]:
        kwargs: dict[str, Any] = {
            "query_embeddings": [query_vec.tolist()],
            "n_results": top_n,
            "include": [],
        }
        if where_filter is not None:
            kwargs["where"] = where_filter

        result = self._collection.query(**kwargs)
        raw_ids = result.get("ids") or [[]]
        return list(raw_ids[0])

    def _everyday_closeness(self, vector: np.ndarray) -> dict[str, float]:
        if self._everyday is None:
            return {}
        scores = self._everyday.closeness(vector)
        for section, score in list(scores.items()):
            for old in with_old_sections([section])[1:]:
                scores[old] = max(scores.get(old, -1.0), score)
        return scores

    def _closeness(
        self, vector: np.ndarray, sections: list[str], where_filter: dict[str, Any] | None
    ) -> dict[str, float]:
        """How close the question is to each section, compared with the closest one (so 0 or less).

        A section one signal knows nothing about, such as a judgment paragraph with no everyday
        questions, gets that signal's average and is neither helped nor hurt by it.
        """
        found = self._collection.query(
            query_embeddings=[vector.tolist()],
            n_results=_FUSION_DEPTH,
            include=["distances"],
            where=where_filter,
        )
        dense: dict[str, float] = {}
        distances = (found.get("distances") or [[]])[0]
        for chunk_id, distance in zip((found.get("ids") or [[]])[0], distances, strict=True):
            dense.setdefault(section_of(chunk_id), 1.0 - float(distance))
        # Anything the vector search left out is at most as close as the last one it returned.
        floor = min(dense.values(), default=0.0)
        signals = {
            "dense": {section: dense.get(section, floor) for section in sections},
            "titles": self._get_section_index().title_closeness(vector),
            "everyday": self._everyday_closeness(vector),
        }
        total = dict.fromkeys(sections, 0.0)
        for name, scores in signals.items():
            known = [scores[section] for section in sections if section in scores]
            if not known:
                continue
            best, average = max(known), sum(known) / len(known)
            for section in sections:
                total[section] += _CLOSENESS_WEIGHTS[name] * (scores.get(section, average) - best)
        return total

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

            for cid, doc_text, meta in zip(fetched_ids, fetched_docs, fetched_metas, strict=True):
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
                    search_aliases=[x for x in str(meta.get("search_aliases", "")).split("|") if x],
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
        active_filters = replace(filters or SearchFilters(), leave_out=ONLY_WHEN_NAMED)
        where_filter = self._build_where_filter(active_filters)
        effective_version = self._effective_corpus_version(active_filters)

        allowed_ids: set[str] | None = None
        if where_filter is not None:
            matched = self._collection.get(where=where_filter, include=[])
            allowed_ids = set(matched.get("ids") or [])

        depth = max(candidate_k, _FUSION_DEPTH)
        index = self._get_section_index()
        rankings: list[tuple[list[str], float]] = [
            (
                self._sparse_search(query, allowed_ids, depth, corpus_version=effective_version),
                _WEIGHTS["exact"],
            )
        ]
        for text, weights in ((query, _WEIGHTS), (expand_query(query), _LAY_TERM_WEIGHTS)):
            if not text:
                continue
            vector = self._embed_query(text)
            rankings += [
                (self._dense_search(vector, where_filter, depth), weights["dense"]),
                (index.search_titles(vector, allowed_ids, depth), weights["titles"]),
                (index.search_words(text, allowed_ids, depth), weights["words"]),
            ]
        everyday: list[tuple[list[str], float]] = []
        if self._everyday is not None:
            vector = self._embed_query(query)
            everyday = [
                (index.first_passages(with_old_sections(sections), allowed_ids), weight)
                for sections, weight in (
                    (
                        self._everyday.search_meaning(vector, _EVERYDAY_DEPTH),
                        _EVERYDAY_WEIGHTS["meaning"],
                    ),
                    (
                        self._everyday.search_words(query, _EVERYDAY_DEPTH),
                        _EVERYDAY_WEIGHTS["words"],
                    ),
                )
            ]
        # The First Schedule's tables mention every offence, so they match everything.
        fused = [
            (cid, score * (_QUOTED_WEIGHT if _QUOTED_PARA_RE.search(cid) else 1.0))
            for cid, score in fuse_by_section(rankings, k=_FUSION_K, section_only=tuple(everyday))
            if "SCHEDULE" not in cid and "HEADER" not in cid
        ]
        fused = sorted(fused, key=lambda item: item[1], reverse=True)[: max(candidate_k, top_k)]
        closeness = self._closeness(
            self._embed_query(query), [section_of(cid) for cid, _ in fused], where_filter
        )
        fused = [
            (
                cid,
                score
                + closeness[section_of(cid)]
                - (_PROCEDURE_PENALTY if cid.startswith(_PROCEDURE_PREFIX) else 0.0),
            )
            for cid, score in fused
        ]
        fused.sort(key=lambda item: item[1], reverse=True)
        hydrated = self._hydrate_chunks([cid for cid, _ in fused])
        candidates = [
            ScoredChunk(chunk=hydrated[cid], rrf_score=score)
            for cid, score in fused
            if cid in hydrated
        ]

        self._last_rerank_ms.set(0.0)
        if self._reranker is not None and candidates:
            start = time.perf_counter()
            candidates = self._blend_rerank(query, candidates)
            self._last_rerank_ms.set((time.perf_counter() - start) * 1000.0)
        return candidates[:top_k]

    def _blend_rerank(self, query: str, candidates: list[ScoredChunk]) -> list[ScoredChunk]:
        """Lets the cross-encoder adjust the fused order. On its own it does worse than fusion."""
        assert self._reranker is not None
        head, tail = candidates[:_RERANK_DEPTH], candidates[_RERANK_DEPTH:]
        fused_rank = {item.chunk.chunk_id: rank for rank, item in enumerate(head, start=1)}
        reranked = self._reranker.rerank(query=query, candidates=head, top_k=len(head))
        blended = {
            item.chunk.chunk_id: 1.0 / (_FUSION_K + fused_rank[item.chunk.chunk_id])
            + _RERANK_WEIGHT / (_FUSION_K + rank)
            for rank, item in enumerate(reranked, start=1)
        }
        return sorted(reranked, key=lambda i: blended[i.chunk.chunk_id], reverse=True) + tail
