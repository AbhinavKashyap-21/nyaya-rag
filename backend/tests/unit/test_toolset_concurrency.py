from __future__ import annotations

import asyncio

from app.agents.tools import LegalResearchToolset
from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus
from app.retrieval.hybrid_search import SearchFilters
from app.retrieval.reranker import ScoredChunk


class _StubRetriever:
    """Minimal retriever stub returning distinct chunks depending on query text."""

    def retrieve(
        self,
        query: str,
        filters: SearchFilters | None = None,
        candidate_k: int = 20,
        top_k: int = 5,
    ) -> list[ScoredChunk]:
        if (filters is not None and filters.doc_type == DocumentType.JUDGMENT) or (
            "khotkar" in query.lower() or "precedent" in query.lower()
        ):
            chunk = LegalChunk(
                chunk_id="2020_INSC_453_PARA_73",
                text="Arjun Panditrao Khotkar: Certificate mandatory under Section 65B(4).",
                metadata=ChunkMetadata(
                    doc_type=DocumentType.JUDGMENT,
                    status=LegalStatus.ACTIVE,
                    act_or_citation="2020_INSC_453",
                    section_or_para="73",
                    year=2020,
                    court="Supreme Court of India",
                ),
            )
        elif "arrest" in query.lower() or "bnss" in query.lower():
            chunk = LegalChunk(
                chunk_id="BNSS_2023_SEC_35_SUB_1",
                text="Section 35(1) BNSS 2023: Arrest without warrant.",
                metadata=ChunkMetadata(
                    doc_type=DocumentType.STATUTE,
                    status=LegalStatus.ACTIVE,
                    act_or_citation="BNSS_2023",
                    section_or_para="35(1)",
                    year=2023,
                ),
            )
        else:
            chunk = LegalChunk(
                chunk_id="BNS_2023_SEC_318_SUB_1",
                text="Section 318(1) BNS 2023: Cheating.",
                metadata=ChunkMetadata(
                    doc_type=DocumentType.STATUTE,
                    status=LegalStatus.ACTIVE,
                    act_or_citation="BNS_2023",
                    section_or_para="318(1)",
                    year=2023,
                ),
            )
        return [ScoredChunk(chunk=chunk, rrf_score=1.0)]


async def test_toolset_isolates_state_across_concurrent_tasks() -> None:
    toolset = LegalResearchToolset(retriever=_StubRetriever())  # type: ignore[arg-type]

    async def _run_request(query: str, citation: str, delay: float) -> tuple[set[str], list[str]]:
        state, token = toolset.start_request_state()
        try:
            toolset.lookup_statutory_mapping(citation)
            await asyncio.sleep(delay)
            toolset.search_legal_corpus(query)
            await asyncio.sleep(delay)
            return set(state.chunks_by_id.keys()), list(state.mapping_hits)
        finally:
            toolset.reset_request_state(token)

    res_a, res_b = await asyncio.gather(
        _run_request("arrest without warrant", "Section 41 CrPC", 0.02),
        _run_request("cheating property", "Section 420 IPC", 0.01),
    )

    assert res_a[0] == {"BNSS_2023_SEC_35_SUB_1"}
    assert res_a[1] == ["CRPC_1973_SEC_41_REPEALED->BNSS_2023_SEC_35_SUB_1"]

    assert res_b[0] == {"BNS_2023_SEC_318_SUB_1"}
    assert res_b[1] == ["IPC_1860_SEC_420_REPEALED->BNS_2023_SEC_318_SUB_1"]


def test_lookup_statutory_mapping_matches_subsection_chunk_ids() -> None:
    toolset = LegalResearchToolset(retriever=_StubRetriever())  # type: ignore[arg-type]
    result = toolset.lookup_statutory_mapping("CRPC_1973_SEC_41_SUB_1_REPEALED")

    assert result["count"] == 1
    assert result["matches"][0]["current_chunk_id"] == "BNSS_2023_SEC_35_SUB_1"


async def test_search_statute_and_precedent_runs_concurrently() -> None:
    toolset = LegalResearchToolset(retriever=_StubRetriever())  # type: ignore[arg-type]
    state, token = toolset.start_request_state()
    try:
        res = await toolset.search_statute_and_precedent(
            statute_query="arrest without warrant BNSS",
            precedent_query="Arjun Panditrao Khotkar",
            top_k=3,
        )
        assert res["total_results"] == 2
        assert res["statute_results"][0]["chunk_id"] == "BNSS_2023_SEC_35_SUB_1"
        assert res["judgment_results"][0]["chunk_id"] == "2020_INSC_453_PARA_73"
        assert set(state.chunks_by_id.keys()) == {
            "BNSS_2023_SEC_35_SUB_1",
            "2020_INSC_453_PARA_73",
        }
    finally:
        toolset.reset_request_state(token)
