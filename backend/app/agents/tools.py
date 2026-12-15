from __future__ import annotations

import asyncio
import re
import time
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from typing import Any

from app.core.security import wrap_retrieved_evidence
from app.ingestion.schemas import DocumentType, LegalChunk, StatutoryMapping
from app.retrieval.hybrid_search import HybridLegalRetriever, SearchFilters

DEFAULT_STATUTORY_CROSSWALK: tuple[StatutoryMapping, ...] = (
    StatutoryMapping(
        legacy_code="CRPC_1973",
        legacy_section="41",
        legacy_chunk_id="CRPC_1973_SEC_41_REPEALED",
        current_code="BNSS_2023",
        current_section="35",
        current_chunk_id="BNSS_2023_SEC_35_SUB_1",
        notes="When police may arrest without warrant; replaced CrPC s. 41.",
    ),
    StatutoryMapping(
        legacy_code="IPC_1860",
        legacy_section="420",
        legacy_chunk_id="IPC_1860_SEC_420_REPEALED",
        current_code="BNS_2023",
        current_section="318",
        current_chunk_id="BNS_2023_SEC_318_SUB_1",
        notes="Cheating and dishonestly inducing delivery of property.",
    ),
    StatutoryMapping(
        legacy_code="IEA_1872",
        legacy_section="65B",
        legacy_chunk_id="IEA_1872_SEC_65B_REPEALED",
        current_code="BSA_2023",
        current_section="63",
        current_chunk_id="BSA_2023_SEC_63_SUB_4",
        notes="Admissibility of electronic records and certificate requirements.",
    ),
)


@dataclass
class RetrievalSessionState:
    """Stores retrieved chunks and tool diagnostics for a single query run."""

    chunks_by_id: dict[str, LegalChunk] = field(default_factory=dict)
    tool_calls_made: int = 0
    mapping_hits: list[str] = field(default_factory=list)
    retrieval_ms: float = 0.0
    rerank_ms: float = 0.0

    def record_chunks(self, chunks: list[LegalChunk]) -> None:
        for chunk in chunks:
            self.chunks_by_id[chunk.chunk_id] = chunk


class LegalResearchToolset:
    """Provides ADK-compatible tool callables bound to a retriever and crosswalk."""

    def __init__(
        self,
        retriever: HybridLegalRetriever,
        mappings: list[StatutoryMapping] | None = None,
        max_synthesis_chunks: int = 6,
    ) -> None:
        self.retriever = retriever
        self.max_synthesis_chunks = max(1, max_synthesis_chunks)
        self.mappings: list[StatutoryMapping] = (
            mappings if mappings is not None else list(DEFAULT_STATUTORY_CROSSWALK)
        )
        self._state_var: ContextVar[RetrievalSessionState | None] = ContextVar(
            f"nyaya_retrieval_state_{id(self)}",
            default=None,
        )
        self._include_repealed_var: ContextVar[bool] = ContextVar(
            f"nyaya_include_repealed_{id(self)}",
            default=False,
        )
        self._as_of_year_var: ContextVar[int | None] = ContextVar(
            f"nyaya_as_of_year_{id(self)}",
            default=None,
        )

    @property
    def current_include_repealed(self) -> bool:
        return self._include_repealed_var.get()

    @property
    def current_as_of_year(self) -> int | None:
        return self._as_of_year_var.get()

    @property
    def current_state(self) -> RetrievalSessionState:
        """Returns the current async-task-local retrieval state, initializing if absent."""
        state = self._state_var.get()
        if state is None:
            state = RetrievalSessionState()
            self._state_var.set(state)
        return state

    def start_request_state(
        self,
        include_repealed: bool = False,
        as_of_year: int | None = None,
    ) -> tuple[RetrievalSessionState, tuple[Token[RetrievalSessionState | None], Token[bool], Token[int | None]]]:
        """Binds request-local retrieval filters to the current async context."""
        state = RetrievalSessionState()
        state_token = self._state_var.set(state)
        repealed_token = self._include_repealed_var.set(include_repealed)
        year_token = self._as_of_year_var.set(as_of_year)
        return state, (state_token, repealed_token, year_token)

    def reset_request_state(
        self,
        token: tuple[Token[RetrievalSessionState | None], Token[bool], Token[int | None]],
    ) -> None:
        """Restores the previous ContextVar state after a request finishes."""
        state_token, repealed_token, year_token = token
        self._state_var.reset(state_token)
        self._include_repealed_var.reset(repealed_token)
        self._as_of_year_var.reset(year_token)

    def reset_state(self) -> RetrievalSessionState:
        """Rebinds a fresh RetrievalSessionState in the current context."""
        state = RetrievalSessionState()
        self._state_var.set(state)
        return state

    @staticmethod
    def _normalize_chunk_prefix(chunk_id: str) -> str:
        """Strips subsection and status suffixes so CRPC_1973_SEC_41_SUB_1_REPEALED -> CRPC_1973_SEC_41."""
        cleaned = re.sub(r"[^A-Z0-9_]+", "_", chunk_id.upper()).strip("_")
        cleaned = re.sub(r"_(?:ACTIVE|REPEALED|AMENDED)$", "", cleaned)
        cleaned = re.sub(r"_SUB_[A-Z0-9]+$", "", cleaned)
        return cleaned

    @staticmethod
    def _extract_section_token(normalized_text: str) -> str:
        sec_explicit = re.search(r"\bSEC(?:TION)?\s+(\d+[A-Z]?)\b", normalized_text)
        if sec_explicit is not None:
            return sec_explicit.group(1)
        for token in re.findall(r"\b(\d+[A-Z]?)\b", normalized_text):
            token_str = str(token)
            if token_str.isdigit() and 1800 <= int(token_str) <= 2100:
                continue
            return token_str
        return ""

    def lookup_statutory_mapping(self, citation: str) -> dict[str, Any]:
        """Map legacy IPC, CrPC, or IEA provisions to current BNS, BNSS, or BSA sections.

        Args:
            citation: Legacy or current statute reference, such as 'Section 41 CrPC',
                '65B IEA', or 'CRPC_1973_SEC_41_SUB_1_REPEALED'.

        Returns:
            A structured dictionary containing matching mappings or a notice if none exist.
        """
        state = self.current_state
        state.tool_calls_made += 1
        normalized = re.sub(r"[^A-Z0-9]+", " ", citation.upper()).strip()
        target_sec = self._extract_section_token(normalized)
        input_prefix = self._normalize_chunk_prefix(citation)

        matches: list[dict[str, str | None]] = []
        for item in self.mappings:
            legacy_prefix = self._normalize_chunk_prefix(item.legacy_chunk_id)
            current_prefix = self._normalize_chunk_prefix(item.current_chunk_id)
            prefix_matches = bool(input_prefix) and input_prefix in {legacy_prefix, current_prefix}

            code_in_query = item.legacy_code.split("_")[0] in normalized or (
                item.current_code.split("_")[0] in normalized
            )
            sec_matches = bool(target_sec) and target_sec in {
                item.legacy_section.upper(),
                item.current_section.upper(),
            }
            if prefix_matches or (code_in_query and (sec_matches or not target_sec)):
                state.mapping_hits.append(f"{item.legacy_chunk_id}->{item.current_chunk_id}")
                matches.append(item.model_dump())

        return {
            "query": citation,
            "matches": matches,
            "count": len(matches),
        }

    def search_legal_corpus(
        self,
        query: str,
        doc_type: str | None = None,
        include_repealed: bool = False,
        top_k: int = 5,
        as_of_year: int | None = None,
    ) -> dict[str, Any]:
        """Search indexed Indian statutes and court judgments using hybrid dense+sparse retrieval.

        Args:
            query: Focused legal search query with section numbers, case names, or legal issues.
            doc_type: Optional filter: 'statute' or 'judgment'. Leave None to search both.
            include_repealed: Set True only when historical or legacy repealed law is requested.
            top_k: Number of reranked chunks to return (1 to 10).

        Returns:
            Retrieved chunks with chunk_id, metadata, and grounded text excerpts.
        """
        state = self.current_state
        state.tool_calls_made += 1
        parsed_doc_type: DocumentType | None = None
        if doc_type in {"statute", "judgment"}:
            parsed_doc_type = DocumentType(doc_type)

        effective_include_repealed = include_repealed or self.current_include_repealed
        effective_as_of_year = as_of_year if as_of_year is not None else self.current_as_of_year
        bounded_top_k = max(1, min(top_k, self.max_synthesis_chunks))
        filters = SearchFilters(
            include_repealed=effective_include_repealed,
            doc_type=parsed_doc_type,
            max_year=effective_as_of_year,
        )
        t0 = time.perf_counter()
        scored = self.retriever.retrieve(
            query=query,
            filters=filters,
            candidate_k=max(40, bounded_top_k * 8),
            top_k=bounded_top_k,
        )
        state.retrieval_ms += (time.perf_counter() - t0) * 1000.0
        state.rerank_ms += getattr(self.retriever, "last_rerank_ms", 0.0)

        chunks = [item.chunk for item in scored]
        state.record_chunks(chunks)

        return {
            "query": query,
            "result_count": len(chunks),
            "results": [
                {
                    "chunk_id": item.chunk.chunk_id,
                    "doc_type": item.chunk.metadata.doc_type.value,
                    "status": item.chunk.metadata.status.value,
                    "year": item.chunk.metadata.year,
                    "parent_heading": item.chunk.metadata.parent_heading,
                    "rerank_score": item.rerank_score,
                    "text": wrap_retrieved_evidence(item.chunk.chunk_id, item.chunk.text),
                }
                for item in scored
            ],
        }

    async def search_statute_and_precedent(
        self,
        statute_query: str,
        precedent_query: str,
        include_repealed: bool = False,
        top_k: int = 5,
        as_of_year: int | None = None,
    ) -> dict[str, Any]:
        """Concurrently search active statutes and judicial precedent for multi-hop questions.

        Args:
            statute_query: Focused query targeting statutory sections (e.g., BNS/BNSS/BSA).
            precedent_query: Focused query targeting court judgments (e.g., 2020 INSC 453).
            include_repealed: Set True only when historical repealed provisions are needed.
            top_k: Number of chunks to return per branch (1 to 10).

        Returns:
            Combined statute and judgment retrieval results with chunk IDs and excerpts.
        """
        state = self.current_state
        state.tool_calls_made += 1
        effective_include_repealed = include_repealed or self.current_include_repealed
        effective_as_of_year = as_of_year if as_of_year is not None else self.current_as_of_year
        per_branch_cap = max(1, self.max_synthesis_chunks // 2)
        bounded_top_k = max(1, min(top_k, per_branch_cap))
        candidate_k = max(20, bounded_top_k * 4)

        statute_filters = SearchFilters(
            include_repealed=effective_include_repealed,
            doc_type=DocumentType.STATUTE,
            max_year=effective_as_of_year,
        )
        judgment_filters = SearchFilters(
            include_repealed=effective_include_repealed,
            doc_type=DocumentType.JUDGMENT,
            max_year=effective_as_of_year,
        )

        t0 = time.perf_counter()
        statute_scored, judgment_scored = await asyncio.gather(
            asyncio.to_thread(
                self.retriever.retrieve,
                statute_query,
                statute_filters,
                candidate_k,
                bounded_top_k,
            ),
            asyncio.to_thread(
                self.retriever.retrieve,
                precedent_query,
                judgment_filters,
                candidate_k,
                bounded_top_k,
            ),
        )
        state.retrieval_ms += (time.perf_counter() - t0) * 1000.0
        state.rerank_ms += getattr(self.retriever, "last_rerank_ms", 0.0)

        statute_chunks = [item.chunk for item in statute_scored]
        judgment_chunks = [item.chunk for item in judgment_scored]
        state.record_chunks(statute_chunks)
        state.record_chunks(judgment_chunks)

        def _serialize(items: list[LegalChunk]) -> list[dict[str, Any]]:
            return [
                {
                    "chunk_id": c.chunk_id,
                    "doc_type": c.metadata.doc_type.value,
                    "status": c.metadata.status.value,
                    "act_or_citation": c.metadata.act_or_citation,
                    "section_or_para": c.metadata.section_or_para,
                    "year": c.metadata.year,
                    "parent_heading": c.metadata.parent_heading,
                    "text": wrap_retrieved_evidence(c.chunk_id, c.text),
                }
                for c in items
            ]

        return {
            "statute_query": statute_query,
            "precedent_query": precedent_query,
            "statute_results": _serialize(statute_chunks),
            "judgment_results": _serialize(judgment_chunks),
            "total_results": len(statute_chunks) + len(judgment_chunks),
        }