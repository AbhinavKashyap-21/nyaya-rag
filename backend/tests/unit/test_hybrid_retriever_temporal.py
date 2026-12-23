from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pytest

from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus
from app.retrieval.hybrid_search import HybridLegalRetriever, SearchFilters


class _FakeDenseEncoder:
    """Deterministic lightweight dense encoder for offline unit tests."""

    def embed(self, texts: Iterable[str]) -> list[np.ndarray]:
        vectors: list[np.ndarray] = []
        for text in texts:
            lower = text.lower()
            vec = np.array(
                [
                    1.0 if "arrest" in lower else 0.1,
                    1.0 if "warrant" in lower else 0.1,
                    1.0 if "electronic" in lower else 0.1,
                    1.0 if "cheat" in lower else 0.1,
                ],
                dtype=np.float32,
            )
            vectors.append(vec)
        return vectors


@pytest.fixture
def temp_retriever(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> HybridLegalRetriever:
    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _FakeDenseEncoder(),
    )
    retriever = HybridLegalRetriever(
        collection_name="test_temporal_corpus",
        persist_directory=str(tmp_path / "chroma"),
        reranker=None,
    )

    chunks = [
        LegalChunk(
            chunk_id="BNSS_2023_SEC_35_SUB_1",
            text="Section 35(1) BNSS 2023: Police may arrest without warrant for offences up to 7 years.",
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.ACTIVE,
                act_or_citation="BNSS_2023",
                section_or_para="35(1)",
                year=2023,
                supersedes=["CRPC_1973_SEC_41_REPEALED"],
            ),
        ),
        LegalChunk(
            chunk_id="CRPC_1973_SEC_41_REPEALED",
            text="Section 41 CrPC 1973 (Repealed): Police may arrest without warrant for offences up to 7 years.",
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.REPEALED,
                act_or_citation="CRPC_1973",
                section_or_para="41",
                year=1973,
                superseded_by=["BNSS_2023_SEC_35_SUB_1"],
            ),
        ),
        LegalChunk(
            chunk_id="2020_INSC_453_PARA_73",
            text="Arjun Panditrao Khotkar: Certificate required for secondary electronic evidence.",
            metadata=ChunkMetadata(
                doc_type=DocumentType.JUDGMENT,
                status=LegalStatus.ACTIVE,
                act_or_citation="2020_INSC_453",
                section_or_para="73",
                year=2020,
                court="Supreme Court of India",
            ),
        ),
    ]
    retriever.index_chunks(chunks)
    return retriever


def test_default_filter_excludes_repealed_statutes(temp_retriever: HybridLegalRetriever) -> None:
    results = temp_retriever.retrieve(
        query="arrest without warrant up to 7 years",
        filters=SearchFilters(include_repealed=False),
        top_k=5,
    )
    returned_ids = {item.chunk.chunk_id for item in results}

    assert "BNSS_2023_SEC_35_SUB_1" in returned_ids
    assert "CRPC_1973_SEC_41_REPEALED" not in returned_ids


def test_include_repealed_returns_historical_statute(temp_retriever: HybridLegalRetriever) -> None:
    results = temp_retriever.retrieve(
        query="arrest without warrant up to 7 years",
        filters=SearchFilters(include_repealed=True),
        top_k=5,
    )
    returned_ids = {item.chunk.chunk_id for item in results}

    assert "BNSS_2023_SEC_35_SUB_1" in returned_ids
    assert "CRPC_1973_SEC_41_REPEALED" in returned_ids


def test_doc_type_and_min_year_filters(temp_retriever: HybridLegalRetriever) -> None:
    results = temp_retriever.retrieve(
        query="electronic evidence",
        filters=SearchFilters(doc_type=DocumentType.JUDGMENT, min_year=2020),
        top_k=5,
    )
    returned_ids = {item.chunk.chunk_id for item in results}

    assert returned_ids == {"2020_INSC_453_PARA_73"}


def test_as_of_year_excludes_newer_authorities(temp_retriever: HybridLegalRetriever) -> None:
    results = temp_retriever.retrieve(
        query="electronic evidence",
        filters=SearchFilters(max_year=2019),
        top_k=5,
    )

    assert results == []


def test_sparse_index_persists_across_restarts(
    tmp_path: Path,
    temp_retriever: HybridLegalRetriever,
) -> None:
    fts_db = tmp_path / "chroma" / "test_temporal_corpus_fts.db"
    assert fts_db.exists()
    assert temp_retriever.indexed_sparse_count == 3

    reloaded = HybridLegalRetriever(
        collection_name="test_temporal_corpus",
        persist_directory=str(tmp_path / "chroma"),
        reranker=None,
    )
    assert reloaded.indexed_sparse_count == 3

    results = reloaded.retrieve(
        query="arrest without warrant",
        filters=SearchFilters(include_repealed=False),
        top_k=5,
    )
    assert any(item.chunk.chunk_id == "BNSS_2023_SEC_35_SUB_1" for item in results)
