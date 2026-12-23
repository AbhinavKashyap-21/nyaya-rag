from __future__ import annotations

import asyncio

from app.agents.tools import LegalResearchToolset
from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus
from app.retrieval.hybrid_search import SearchFilters
from app.retrieval.reranker import ScoredChunk


class _StubRetriever:
    """Minimal retriever stub returning distinct chunks depending on query text."""

    def get_section_chunks(self, section_id: str) -> list[LegalChunk]:
        return []

    def best_matches(self, query: str, chunks: list[LegalChunk], limit: int) -> list[LegalChunk]:
        return chunks[:limit]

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
    assert res_b[1] == ["IPC_1860_SEC_420_REPEALED->BNS_2023_SEC_318_SUB_4"]


def test_lookup_statutory_mapping_matches_subsection_chunk_ids() -> None:
    toolset = LegalResearchToolset(retriever=_StubRetriever())  # type: ignore[arg-type]
    result = toolset.lookup_statutory_mapping("CRPC_1973_SEC_41_SUB_1_REPEALED")

    assert result["count"] == 1
    assert result["matches"][0]["current_chunk_id"] == "BNSS_2023_SEC_35_SUB_1"


def test_lookup_pairs_each_section_with_its_own_act() -> None:
    toolset = LegalResearchToolset(retriever=_StubRetriever())  # type: ignore[arg-type]

    def targets(citation: str) -> set[str | None]:
        return {
            m["current_chunk_id"] for m in toolset.lookup_statutory_mapping(citation)["matches"]
        }

    assert targets("Section 302 of the Indian Penal Code, 1860") == {"BNS_2023_SEC_103_SUB_1"}
    assert targets("IPC 302 and 307") == {"BNS_2023_SEC_103_SUB_1", "BNS_2023_SEC_109_SUB_1"}
    assert targets("Section 482 CrPC") == {"BNSS_2023_SEC_528"}
    assert targets("What does the IPC say about theft?") == set()
    assert targets("2020 INSC 453 on the Evidence Act") == set()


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


def test_lookup_recognises_well_known_sections_without_an_act() -> None:
    toolset = LegalResearchToolset(retriever=_StubRetriever())  # type: ignore[arg-type]

    def targets(citation: str) -> list[str | None]:
        return [
            m["current_chunk_id"] for m in toolset.lookup_statutory_mapping(citation)["matches"]
        ]

    assert targets("What is 420?") == ["BNS_2023_SEC_318_SUB_4"]
    assert targets("What is section 12?") == []


def test_a_split_provision_keeps_its_second_half() -> None:
    ids = ["BNSS_2023_SEC_35_SUB_1", "BNSS_2023_SEC_35_SUB_1_PROVISO_1"]
    ids += [f"BNSS_2023_SEC_35_SUB_{n}" for n in range(2, 8)]
    section = [
        LegalChunk(
            chunk_id=cid,
            text="When police may arrest.",
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.ACTIVE,
                act_or_citation="BNSS_2023",
                section_or_para="35",
                year=2023,
            ),
        )
        for cid in ids
    ]

    class Retriever(_StubRetriever):
        def get_section_chunks(self, section_id: str) -> list[LegalChunk]:
            return section

        def get_chunk(self, chunk_id: str) -> LegalChunk | None:
            return next((c for c in section if c.chunk_id == chunk_id), None)

        def best_matches(
            self, query: str, chunks: list[LegalChunk], limit: int
        ) -> list[LegalChunk]:
            return chunks[-limit:]  # Ranks the second half last.

    toolset = LegalResearchToolset(retriever=Retriever())  # type: ignore[arg-type]
    assert toolset._with_rest_of_section("arrest?", section[:1])[1].chunk_id == ids[1]
    for question in ("What is Section 35(1) BNSS?", "What is Section 35 BNSS?"):
        _, token = toolset.start_request_state(False, None)
        try:
            assert toolset.pin_named_provisions(question)[:2] == ids[:2]
        finally:
            toolset.reset_request_state(token)


def test_search_brings_the_punishment_with_the_definition() -> None:
    def passage(sub: int, text: str) -> LegalChunk:
        return LegalChunk(
            chunk_id=f"BNS_2023_SEC_318_SUB_{sub}",
            text=text,
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.ACTIVE,
                act_or_citation="BNS_2023",
                section_or_para=f"318({sub})",
                year=2023,
            ),
        )

    section = [
        passage(1, "Cheating is defined here."),
        passage(2, "Whoever cheats shall be punished with imprisonment."),
        passage(3, "An illustration."),
    ]

    class Retriever(_StubRetriever):
        def get_section_chunks(self, section_id: str) -> list[LegalChunk]:
            return section if section_id == "BNS_2023_SEC_318" else []

    toolset = LegalResearchToolset(retriever=Retriever())  # type: ignore[arg-type]
    for question, expected in (
        ("What is the punishment for cheating?", ["SUB_1", "SUB_2"]),
        ("What is cheating?", ["SUB_1", "SUB_2", "SUB_3"]),
    ):
        state, token = toolset.start_request_state(False, None)
        try:
            toolset.search_legal_corpus(question)
            assert [cid[-5:] for cid in state.chunks_by_id] == expected
        finally:
            toolset.reset_request_state(token)
