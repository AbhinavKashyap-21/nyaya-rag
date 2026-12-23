from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

import fitz
import numpy as np
import pytest
from evals.run_evals import (
    CaseEvalResult,
    aggregate_metrics,
    compute_citation_precision,
    compute_percentile,
    format_summary_table,
    load_golden_set,
)
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.agents.tools import LegalResearchToolset
from app.agents.verifier import VerificationOutcome
from app.agents.workflow import NyayaResearchResponse
from app.core.database import NyayaDatabase
from app.ingest_corpus import (
    build_coverage_report,
    infer_judgment_metadata,
    infer_statute_metadata,
    parse_directories,
)
from app.ingest_corpus import (
    main as ingest_main,
)
from app.ingestion.judgment_parser import JudgmentParser
from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus
from app.ingestion.statute_parser import StatuteParser
from app.main import AppServices, app
from app.retrieval.hybrid_search import HybridLegalRetriever, SearchFilters


class _StubDenseEncoder:
    def embed(self, texts: Iterable[str]) -> list[np.ndarray]:
        return [np.array([0.5, 0.5, 0.5, 0.5], dtype=np.float32) for _ in texts]


def test_fts5_lexical_search_persists_across_restarts(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _StubDenseEncoder(),
    )

    persist_dir = tmp_path / "chroma_store"
    collection = "nyaya_fts_restart_test"

    first_retriever = HybridLegalRetriever(
        collection_name=collection,
        persist_directory=str(persist_dir),
        reranker=None,
    )
    assert first_retriever.indexed_sparse_count == 0

    chunks = [
        LegalChunk(
            chunk_id="BSA_2023_SEC_63_SUB_4",
            text="Section 63(4) BSA 2023 requires a certificate for secondary electronic evidence.",
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.ACTIVE,
                act_or_citation="BSA_2023",
                section_or_para="63(4)",
                year=2023,
            ),
        ),
        LegalChunk(
            chunk_id="2020_INSC_453_PARA_73",
            text="Arjun Panditrao Khotkar (2020_INSC_453): Section 65B(4) certificate is mandatory.",
            metadata=ChunkMetadata(
                doc_type=DocumentType.JUDGMENT,
                status=LegalStatus.ACTIVE,
                act_or_citation="2020_INSC_453",
                section_or_para="73",
                year=2020,
                court="Supreme Court of India",
            ),
        ),
        LegalChunk(
            chunk_id="BNS_2023_SEC_318_SUB_1",
            text="Section 318(1) BNS 2023 defines cheating and dishonest inducement.",
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.ACTIVE,
                act_or_citation="BNS_2023",
                section_or_para="318(1)",
                year=2023,
            ),
        ),
    ]
    # Index twice to verify idempotency (no duplicate FTS rows)
    first_retriever.index_chunks(chunks)
    first_retriever.index_chunks(chunks)

    fts_db = persist_dir / f"{collection}_fts.db"
    assert fts_db.exists()
    assert first_retriever.indexed_sparse_count == 3

    restarted_retriever = HybridLegalRetriever(
        collection_name=collection,
        persist_directory=str(persist_dir),
        reranker=None,
    )
    assert restarted_retriever.indexed_sparse_count == 3
    assert restarted_retriever.indexed_dense_count == 3

    for query, expected_id in (
        ("63(4)", "BSA_2023_SEC_63_SUB_4"),
        ("2020_INSC_453", "2020_INSC_453_PARA_73"),
        ("318", "BNS_2023_SEC_318_SUB_1"),
    ):
        results = restarted_retriever.retrieve(
            query=query,
            filters=SearchFilters(include_repealed=False),
            top_k=5,
        )
        assert any(item.chunk.chunk_id == expected_id for item in results)

    hydrated_chunk = restarted_retriever.get_chunk("bns_2023_sec_318_sub_1")
    assert hydrated_chunk is not None
    assert hydrated_chunk.chunk_id == "BNS_2023_SEC_318_SUB_1"
    assert restarted_retriever.get_chunk("NON_EXISTENT_999") is None


def test_section_id_resolves_when_only_subsections_are_indexed(tmp_path: Path) -> None:
    text = (
        "64. Punishment for rape.—(1) Whoever commits rape shall be punished.\n"
        "(2) Whoever, being a police officer, commits rape shall be punished.\n"
        "65. Punishment for rape in certain cases.—Whoever commits rape on a child."
    )
    retriever = HybridLegalRetriever(
        collection_name="sections", persist_directory=str(tmp_path / "chroma"), reranker=None
    )
    retriever.index_chunks(
        StatuteParser("BNS_2023", 2023).parse_text(text), corpus_version="v1", activate=True
    )

    first = retriever.get_chunk("BNS_2023_SEC_64")
    assert first is not None and first.chunk_id == "BNS_2023_SEC_64_SUB_1"
    assert [c.chunk_id for c in retriever.get_section_chunks("BNS_2023_SEC_64")] == [
        "BNS_2023_SEC_64_SUB_1",
        "BNS_2023_SEC_64_SUB_2",
    ]
    assert retriever.get_section_chunks("BNS_2023_SEC_6") == []


def test_corpus_version_filtering_and_blue_green_swap(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _StubDenseEncoder(),
    )

    persist_dir = tmp_path / "versioned_store"
    retriever = HybridLegalRetriever(
        collection_name="nyaya_blue",
        persist_directory=str(persist_dir),
        reranker=None,
    )

    v1_chunk = LegalChunk(
        chunk_id="BNS_2023_SEC_318_V1",
        text="Section 318 BNS v1 initial text.",
        metadata=ChunkMetadata(
            doc_type=DocumentType.STATUTE,
            status=LegalStatus.ACTIVE,
            act_or_citation="BNS_2023",
            section_or_para="318",
            year=2023,
        ),
    )
    retriever.index_chunks([v1_chunk], corpus_version="v1", activate=True)
    assert retriever.active_corpus_version == "v1"

    # Stage v2 into a green collection without disrupting v1 queries
    v2_chunk = LegalChunk(
        chunk_id="BNS_2023_SEC_318_V2",
        text="Section 318 BNS v2 amended text.",
        metadata=ChunkMetadata(
            doc_type=DocumentType.STATUTE,
            status=LegalStatus.ACTIVE,
            act_or_citation="BNS_2023",
            section_or_para="318",
            year=2023,
        ),
    )
    retriever.index_chunks(
        [v2_chunk],
        corpus_version="v2",
        activate=False,
        target_collection_name="nyaya_green",
    )
    v1_results = retriever.retrieve(query="Section 318 BNS", top_k=5)
    assert {r.chunk.chunk_id for r in v1_results} == {"BNS_2023_SEC_318_V1"}

    # Atomically swap active version & collection to v2 / nyaya_green
    retriever.publish_corpus_version(corpus_version="v2", collection_name="nyaya_green")
    assert retriever.active_corpus_version == "v2"
    v2_results = retriever.retrieve(query="Section 318 BNS", top_k=5)
    assert {r.chunk.chunk_id for r in v2_results} == {"BNS_2023_SEC_318_V2"}

    # Restarted retriever inherits persisted active_corpus_version & collection
    restarted = HybridLegalRetriever(
        collection_name="nyaya_blue",
        persist_directory=str(persist_dir),
        reranker=None,
    )
    assert restarted.active_corpus_version == "v2"
    assert restarted.collection_name == "nyaya_green"
    assert restarted.indexed_sparse_count == 1


def test_health_and_chunk_detail_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _StubDenseEncoder(),
    )

    retriever = HybridLegalRetriever(
        collection_name="api_chunk_test",
        persist_directory=str(tmp_path / "chroma"),
        reranker=None,
    )
    retriever.index_chunks(
        [
            LegalChunk(
                chunk_id="BNSS_2023_SEC_35_SUB_1",
                text="Section 35(1) BNSS 2023 governs arrest without warrant.",
                metadata=ChunkMetadata(
                    doc_type=DocumentType.STATUTE,
                    status=LegalStatus.ACTIVE,
                    act_or_citation="BNSS_2023",
                    section_or_para="35(1)",
                    parent_heading="Arrest of Persons",
                    year=2023,
                    supersedes=["CRPC_1973_SEC_41_REPEALED"],
                ),
            )
        ],
        corpus_version="2026.1",
        activate=True,
    )

    db_path = tmp_path / "nyaya.db"
    db_path.write_text("", encoding="utf-8")

    test_app = FastAPI()
    test_app.include_router(app.router)
    test_app.state.services = AppServices(
        db=NyayaDatabase(db_path=db_path),
        retriever=retriever,
        workflow=None,  # type: ignore[arg-type]
        default_eval_dataset=tmp_path / "golden.json",
        default_top_k=5,
    )

    client = TestClient(test_app)
    health_res = client.get("/health")
    assert health_res.status_code == 200
    health_json = health_res.json()
    assert health_json["corpus_indexed_preview"] == 1
    assert health_json["dense_count"] == 1
    assert health_json["sparse_count"] == 1
    assert health_json["active_corpus_version"] == "2026.1"

    chunk_res = client.get("/chunks/bnss_2023_sec_35_sub_1")
    assert chunk_res.status_code == 200
    chunk_json = chunk_res.json()
    assert chunk_json["chunk_id"] == "BNSS_2023_SEC_35_SUB_1"
    assert chunk_json["status"] == "active"
    assert chunk_json["supersedes"] == ["CRPC_1973_SEC_41_REPEALED"]

    missing_res = client.get("/chunks/MISSING_CHUNK_999")
    assert missing_res.status_code == 404


def test_lru_chunk_cache_eviction_and_rehydration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _StubDenseEncoder(),
    )

    retriever = HybridLegalRetriever(
        collection_name="lru_test",
        persist_directory=str(tmp_path / "chroma"),
        reranker=None,
        max_cache_size=2,
    )
    chunks = [
        LegalChunk(
            chunk_id=f"BNS_2023_SEC_{idx}",
            text=f"Section {idx} of BNS 2023 sample statutory text.",
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.ACTIVE,
                act_or_citation="BNS_2023",
                section_or_para=str(idx),
                year=2023,
            ),
        )
        for idx in (1, 2, 3)
    ]
    retriever.index_chunks(chunks)

    assert len(retriever._chunk_store) == 2  # noqa: SLF001
    assert "BNS_2023_SEC_1" not in retriever._chunk_store  # noqa: SLF001
    rehydrated = retriever.get_chunk("BNS_2023_SEC_1")
    assert rehydrated is not None
    assert rehydrated.chunk_id == "BNS_2023_SEC_1"


async def test_query_response_cache_normalization_and_versioning(tmp_path: Path) -> None:
    db = NyayaDatabase(db_path=tmp_path / "cache_test.db")
    await db.initialize()

    sample_response = NyayaResearchResponse(
        answer="Section 35(1) BNSS applies [BNSS_2023_SEC_35_SUB_1].",
        abstained=False,
        verified=True,
        cited_chunk_ids=["BNSS_2023_SEC_35_SUB_1"],
        retrieved_chunks={},
        verification=VerificationOutcome(
            passed=True,
            abstained=False,
            final_answer="Section 35(1) BNSS applies [BNSS_2023_SEC_35_SUB_1].",
            cited_chunk_ids=["BNSS_2023_SEC_35_SUB_1"],
            invalid_chunk_ids=[],
            reason="Verified",
        ),
    )

    await db.set_cached_response(
        question="What   replaced Section 41 CrPC?",
        corpus_version="v1",
        response=sample_response,
    )

    # Different casing & whitespace hits v1 cache
    cached_v1 = await db.get_cached_response(
        question=" what replaced section 41 crpc? ",
        corpus_version="v1",
    )
    assert cached_v1 is not None
    assert cached_v1.cited_chunk_ids == ["BNSS_2023_SEC_35_SUB_1"]

    # Different corpus_version misses cache
    cached_v2 = await db.get_cached_response(
        question="What replaced Section 41 CrPC?",
        corpus_version="v2",
    )
    assert cached_v2 is None


def test_ingest_corpus_cli_dry_run_and_metadata_inference(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    statutes_dir = tmp_path / "statutes"
    judgments_dir = tmp_path / "judgments"
    statutes_dir.mkdir()
    judgments_dir.mkdir()

    bns_pdf = statutes_dir / "BNS_2023.pdf"
    doc1 = fitz.open()
    page1 = doc1.new_page()
    page1.insert_text(
        (50, 80),
        "318. Cheating.-\n"
        "(1) Whoever by deceiving any person fraudulently induces delivery.\n"
        "(2) Whoever cheats shall be punished with imprisonment up to three years.",
    )
    doc1.save(bns_pdf)
    doc1.close()

    sc_pdf = judgments_dir / "2020_INSC_453_Arjun_Khotkar.pdf"
    doc2 = fitz.open()
    page2 = doc2.new_page()
    page2.insert_text(
        (50, 80),
        "[73] The required certificate under Section 65B(4) is a condition precedent to "
        "the admissibility of secondary electronic evidence where original device is absent.",
    )
    doc2.save(sc_pdf)
    doc2.close()

    assert infer_statute_metadata(bns_pdf) == ("BNS_2023", 2023, LegalStatus.ACTIVE)
    assert infer_judgment_metadata(sc_pdf) == ("2020 INSC 453", "Arjun Khotkar", 2020)

    chunks, summaries = parse_directories(
        statutes_dir=statutes_dir,
        judgments_dir=judgments_dir,
        corpus_version="v2026.12",
    )
    assert len(summaries) == 2
    assert len(chunks) >= 3
    assert all(c.metadata.corpus_version == "v2026.12" for c in chunks)

    ingest_main(
        [
            "--statutes-dir",
            str(statutes_dir),
            "--judgments-dir",
            str(judgments_dir),
            "--persist-dir",
            str(tmp_path / "chroma"),
            "--corpus-version",
            "v2026.12",
            "--dry-run",
        ]
    )
    captured = capsys.readouterr().out
    assert "files_processed=2" in captured
    assert "chunks_indexed=0" in captured
    assert "dry_run=True" in captured


def test_statute_parser_contextual_headers_and_proviso_splitting() -> None:
    long_proviso = "Provided that " + ("the Magistrate shall record reasons in writing " * 32)
    text = (
        "CHAPTER V\n"
        "ARREST OF PERSONS\n"
        "35. When police may arrest without warrant.—(1) Any police officer may arrest without warrant.\n"
        "Provided that the officer records reasons.\n"
        "(2) Subject to section 42, no person shall be arrested in non-cognizable cases.\n"
        f"{long_proviso}"
    )
    parser = StatuteParser(
        act_code="BNSS_2023",
        year=2023,
        status=LegalStatus.ACTIVE,
        crosswalk={"BNSS_2023_SEC_35_SUB_1": ["CRPC_1973_SEC_41_REPEALED"]},
        long_clause_threshold=1200,
    )
    chunks = parser.parse_text(text)
    by_id = {c.chunk_id: c for c in chunks}

    assert "BNSS_2023_SEC_35_SUB_1" in by_id
    sub1 = by_id["BNSS_2023_SEC_35_SUB_1"]
    assert "Bharatiya Nagarik Suraksha Sanhita (BNSS 2023)" in sub1.text
    assert "CHAPTER V" in sub1.text
    assert "Replaces: CRPC 1973 Sec. 41" in sub1.text
    # Short proviso stays attached to parent subsection
    assert "Provided that the officer records reasons." in sub1.text
    assert "BNSS_2023_SEC_35_SUB_1_PROVISO_1" not in by_id

    # Long proviso (> 1200 chars) splits into dedicated child chunk
    assert "BNSS_2023_SEC_35_SUB_2_PROVISO_1" in by_id
    proviso_chunk = by_id["BNSS_2023_SEC_35_SUB_2_PROVISO_1"]
    assert "When police may arrest without warrant (Proviso 1)" in proviso_chunk.text


def test_judgment_parser_header_meta_short_line_merge_and_alias_retrieval(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _StubDenseEncoder(),
    )

    judgment_text = (
        "IN THE SUPREME COURT OF INDIA\n"
        "Arjun Panditrao Khotkar v. Kailash Kushanrao Gorantyal\n"
        "Neutral Citation: 2020:INSC:453\n"
        "(1) We have heard learned counsel for the parties.\n"
        "(73) The certificate required under Section 65B(4) (now Section 63(4) BSA) is a "
        "mandatory condition precedent for admissibility of secondary electronic evidence."
    )
    j_parser = JudgmentParser(
        neutral_citation="2020:INSC:453",
        case_title="Arjun Panditrao Khotkar",
        year=2020,
    )
    j_chunks = j_parser.parse_text(judgment_text)
    by_id = {c.chunk_id: c for c in j_chunks}

    assert "2020_INSC_453_HEADER_META" in by_id
    assert "2020_INSC_453_PARA_73" in by_id
    # Short para (1) (< 80 chars) merged into para (73)
    assert "2020_INSC_453_PARA_1" not in by_id
    para73 = by_id["2020_INSC_453_PARA_73"]
    assert "[Citation: 2020 INSC 453 | Case: Arjun Panditrao Khotkar | Para 73]" in para73.text
    assert "We have heard learned counsel" in para73.text
    assert "2020:INSC:453" in para73.metadata.search_aliases

    statute_parser = StatuteParser(act_code="BSA_2023", year=2023, status=LegalStatus.ACTIVE)
    s_chunks = statute_parser.parse_text(
        "63. Admissibility of electronic records.—(4) In any proceeding where it is desired "
        "to give a statement in evidence by virtue of this section, a certificate identifying "
        "the electronic record shall be evidence."
    )
    assert "63(4)" in s_chunks[0].metadata.search_aliases

    retriever = HybridLegalRetriever(
        collection_name="alias_test",
        persist_directory=str(tmp_path / "chroma"),
        reranker=None,
    )
    retriever.index_chunks([*j_chunks, *s_chunks])

    res_statute = retriever.retrieve(query="63(4)", top_k=5)
    assert any(r.chunk.chunk_id == "BSA_2023_SEC_63_SUB_4" for r in res_statute)

    res_judgment = retriever.retrieve(query="2020:INSC:453", top_k=5)
    assert any(r.chunk.chunk_id == "2020_INSC_453_PARA_73" for r in res_judgment)


def test_expanded_golden_set_and_eval_metrics_aggregation() -> None:
    golden_path = Path(__file__).resolve().parents[3] / "evals" / "golden_set.json"
    cases = load_golden_set(golden_path)
    assert 20 <= len(cases) <= 30
    categories = {c.category for c in cases}
    assert categories == {
        "temporal_transition",
        "multi_hop",
        "abstention",
        "historical",
        "single_statute",
    }

    assert compute_percentile([100.0, 200.0, 300.0, 400.0, 500.0], 50.0) == 300.0
    assert compute_percentile([100.0, 200.0, 300.0, 400.0, 500.0], 95.0) == 480.0
    assert compute_citation_precision(["A", "B"], ["A", "C"], must_abstain=False) == 0.5
    assert compute_citation_precision([], [], must_abstain=True) == 1.0

    results = [
        # TP: expected abstain & abstained
        CaseEvalResult(
            case_id="C1",
            category="abstention",
            question="Q1",
            must_abstain=True,
            actual_abstained=True,
            verified=False,
            recall_at_k=None,
            citation_precision=1.0,
            temporal_violation=False,
            hit_expected_ids=[],
            hit_forbidden_ids=[],
            cited_chunk_ids=[],
            reason="NO_CORPUS_MATCH",
            latency_ms=100.0,
        ),
        # FN: expected abstain & answered
        CaseEvalResult(
            case_id="C2",
            category="abstention",
            question="Q2",
            must_abstain=True,
            actual_abstained=False,
            verified=True,
            recall_at_k=None,
            citation_precision=0.0,
            temporal_violation=False,
            hit_expected_ids=[],
            hit_forbidden_ids=[],
            cited_chunk_ids=["FAKE_1"],
            reason="ok",
            latency_ms=200.0,
        ),
        # FP: expected answer & wrongly abstained
        CaseEvalResult(
            case_id="C3",
            category="single_statute",
            question="Q3",
            must_abstain=False,
            actual_abstained=True,
            verified=False,
            recall_at_k=0.0,
            citation_precision=0.0,
            temporal_violation=False,
            hit_expected_ids=[],
            hit_forbidden_ids=[],
            cited_chunk_ids=[],
            reason="abstained",
            latency_ms=300.0,
        ),
        # TN: expected answer & answered
        CaseEvalResult(
            case_id="C4",
            category="temporal_transition",
            question="Q4",
            must_abstain=False,
            actual_abstained=False,
            verified=True,
            recall_at_k=1.0,
            citation_precision=1.0,
            temporal_violation=False,
            hit_expected_ids=["BNSS_2023_SEC_35_SUB_1"],
            hit_forbidden_ids=[],
            cited_chunk_ids=["BNSS_2023_SEC_35_SUB_1"],
            reason="ok",
            latency_ms=400.0,
        ),
    ]

    summary = aggregate_metrics(results)
    assert summary["tp"] == 1
    assert summary["fp"] == 1
    assert summary["fn"] == 1
    assert summary["tn"] == 1
    assert summary["abstention_accuracy"] == 0.5
    assert summary["abstention_precision"] == 0.5
    assert summary["abstention_recall"] == 0.5
    assert summary["p50_latency_ms"] == 250.0
    assert summary["p95_latency_ms"] == 385.0
    assert summary["mean_latency_ms"] == 250.0

    cat = summary["category_metrics"]
    assert cat["abstention"]["missed_abstentions"] == 1
    assert cat["single_statute"]["false_abstentions"] == 1
    assert cat["temporal_transition"]["citation_precision"] == 1.0

    table = format_summary_table(summary)
    assert "TP=1  FP=1  FN=1  TN=1" in table
    assert "temporal_transition" in table


def test_corpus_stats_endpoint_by_doc_type_and_status(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _StubDenseEncoder(),
    )

    retriever = HybridLegalRetriever(
        collection_name="stats_test",
        persist_directory=str(tmp_path / "chroma"),
        reranker=None,
    )
    retriever.index_chunks(
        [
            LegalChunk(
                chunk_id="BNSS_2023_SEC_35_SUB_1",
                text="Section 35(1) BNSS 2023 active provision.",
                metadata=ChunkMetadata(
                    doc_type=DocumentType.STATUTE,
                    status=LegalStatus.ACTIVE,
                    act_or_citation="BNSS_2023",
                    section_or_para="35(1)",
                    year=2023,
                ),
            ),
            LegalChunk(
                chunk_id="CRPC_1973_SEC_41_REPEALED",
                text="Section 41 CrPC 1973 repealed provision.",
                metadata=ChunkMetadata(
                    doc_type=DocumentType.STATUTE,
                    status=LegalStatus.REPEALED,
                    act_or_citation="CRPC_1973",
                    section_or_para="41",
                    year=1973,
                ),
            ),
            LegalChunk(
                chunk_id="2020_INSC_453_PARA_73",
                text="Arjun Panditrao Khotkar judgment paragraph 73.",
                metadata=ChunkMetadata(
                    doc_type=DocumentType.JUDGMENT,
                    status=LegalStatus.ACTIVE,
                    act_or_citation="2020_INSC_453",
                    section_or_para="73",
                    year=2020,
                    court="Supreme Court of India",
                ),
            ),
        ],
        corpus_version="v2026.12",
        activate=True,
    )

    db_path = tmp_path / "stats.db"
    db_path.write_text("", encoding="utf-8")

    test_app = FastAPI()
    test_app.include_router(app.router)
    test_app.state.services = AppServices(
        db=NyayaDatabase(db_path=db_path),
        retriever=retriever,
        workflow=None,  # type: ignore[arg-type]
        default_eval_dataset=tmp_path / "golden.json",
        default_top_k=5,
    )

    client = TestClient(test_app)
    stats_res = client.get("/corpus/stats")
    assert stats_res.status_code == 200
    stats_json = stats_res.json()
    assert stats_json["total_chunks"] == 3
    assert stats_json["by_doc_type"] == {"statute": 2, "judgment": 1}
    assert stats_json["by_status"] == {"ACTIVE": 2, "REPEALED": 1}
    assert stats_json["active_corpus_version"] == "v2026.12"

    health_res = client.get("/health")
    assert health_res.status_code == 200
    assert health_res.json()["corpus_stats"]["by_doc_type"] == {"statute": 2, "judgment": 1}
    assert health_res.json()["corpus_stats"]["by_status"] == {"ACTIVE": 2, "REPEALED": 1}


def test_include_repealed_filtering_and_crosswalk_metadata(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _StubDenseEncoder(),
    )

    retriever = HybridLegalRetriever(
        collection_name="repealed_filter_test",
        persist_directory=str(tmp_path / "chroma"),
        reranker=None,
    )
    retriever.index_chunks(
        [
            LegalChunk(
                chunk_id="BNSS_2023_SEC_35_SUB_1",
                text="Section 35(1) BNSS 2023 arrest without warrant.",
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
                text="Section 41 CrPC 1973 repealed arrest without warrant.",
                metadata=ChunkMetadata(
                    doc_type=DocumentType.STATUTE,
                    status=LegalStatus.REPEALED,
                    act_or_citation="CRPC_1973",
                    section_or_para="41",
                    year=1973,
                    superseded_by=["BNSS_2023_SEC_35_SUB_1"],
                ),
            ),
        ]
    )

    toolset = LegalResearchToolset(retriever=retriever)

    # Default include_repealed=False excludes REPEALED chunks
    _, tok_false = toolset.start_request_state(include_repealed=False)
    try:
        res_active = toolset.search_legal_corpus("arrest without warrant")
        active_ids = {r["chunk_id"] for r in res_active["results"]}
        assert "BNSS_2023_SEC_35_SUB_1" in active_ids
        assert "CRPC_1973_SEC_41_REPEALED" not in active_ids
    finally:
        toolset.reset_request_state(tok_false)

    # include_repealed=True allows REPEALED chunks into candidate retrieval
    _, tok_true = toolset.start_request_state(include_repealed=True)
    try:
        res_all = toolset.search_legal_corpus("arrest without warrant")
        all_ids = {r["chunk_id"] for r in res_all["results"]}
        assert "BNSS_2023_SEC_35_SUB_1" in all_ids
        assert "CRPC_1973_SEC_41_REPEALED" in all_ids
    finally:
        toolset.reset_request_state(tok_true)

    hydrated_repealed = retriever.get_chunk("CRPC_1973_SEC_41_REPEALED")
    assert hydrated_repealed is not None
    assert hydrated_repealed.metadata.superseded_by == ["BNSS_2023_SEC_35_SUB_1"]


def test_ingest_corpus_flags_low_text_pdfs_and_reports_coverage(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _StubDenseEncoder(),
    )

    statutes_dir = tmp_path / "statutes"
    judgments_dir = tmp_path / "judgments"
    statutes_dir.mkdir()
    judgments_dir.mkdir()

    # Valid statute PDF with crosswalk section
    bnss_pdf = statutes_dir / "BNSS_2023.pdf"
    d1 = fitz.open()
    p1 = d1.new_page()
    p1.insert_text(
        (50, 80),
        "35. When police may arrest without warrant.-\n"
        "(1) Any police officer may arrest without warrant for:\n"
        "(a) a cognizable offence committed in his presence;\n"
        "Explanation.- Short explanation stays attached.",
    )
    d1.save(bnss_pdf)
    d1.close()

    # Empty/scanned-like statute PDF with no extractable text
    empty_pdf = statutes_dir / "EMPTY_SCAN_2023.pdf"
    d2 = fitz.open()
    d2.new_page()
    d2.save(empty_pdf)
    d2.close()

    # Substantive judgment PDF (> 100 chars/page)
    sc_pdf = judgments_dir / "2020_INSC_453.pdf"
    d3 = fitz.open()
    p3 = d3.new_page()
    p3.insert_text(
        (50, 80),
        "[73] Certificate under Section 65B(4) of the Indian Evidence Act is a mandatory "
        "condition precedent for admissibility of secondary electronic records.",
    )
    d3.save(sc_pdf)
    d3.close()

    chunks, summaries = parse_directories(
        statutes_dir=statutes_dir,
        judgments_dir=judgments_dir,
        corpus_version="v2026.12",
    )
    report = build_coverage_report(chunks, summaries)
    assert report.by_act == {"BNSS_2023": 1}
    assert report.by_judgment == {"2020_INSC_453": 1}
    assert len(report.flagged_files) == 1
    assert report.flagged_files[0].status == "low_text"

    bnss_chunk = next(c for c in chunks if c.chunk_id == "BNSS_2023_SEC_35_SUB_1")
    assert bnss_chunk.metadata.supersedes == ["CRPC_1973_SEC_41_REPEALED"]
    assert "(a) a cognizable offence" in bnss_chunk.text
    assert "Short explanation stays attached." in bnss_chunk.text

    # Run full indexing path (no --dry-run)
    ingest_main(
        [
            "--statutes-dir",
            str(statutes_dir),
            "--judgments-dir",
            str(judgments_dir),
            "--persist-dir",
            str(tmp_path / "chroma"),
            "--corpus-version",
            "v2026.12",
        ]
    )
    out = capsys.readouterr().out
    assert "[WARN:low_text] EMPTY_SCAN_2023.pdf" in out
    assert "Statute coverage: BNSS_2023=1" in out
    assert "Judgment coverage: 2020_INSC_453=1" in out
    assert "flagged_files=1" in out
    assert "chunks_indexed=2" in out


def test_ingest_corpus_dry_run_active_repealed_and_crosswalk_aliases(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    active_dir = tmp_path / "active_statutes"
    repealed_dir = tmp_path / "repealed_statutes"
    judgments_dir = tmp_path / "judgments"
    active_dir.mkdir()
    repealed_dir.mkdir()
    judgments_dir.mkdir()

    # Active BSA 2023 with Arrangement of Clauses TOC, subsection + proviso, and Schedule Part A/B
    bsa_pdf = active_dir / "BSA_2023.pdf"
    d1 = fitz.open()
    p1 = d1.new_page()
    p1.insert_text(
        (50, 60),
        "ARRANGEMENT OF CLAUSES\n"
        "63. Admissibility of electronic records......10\n"
        "CHAPTER V\n"
        "OF DOCUMENTARY EVIDENCE\n"
        "63. Admissibility of electronic records.-\n"
        "(4) In any proceeding where it is desired to give a statement in evidence by virtue "
        "of this section, a certificate identifying the electronic record shall be produced.\n"
        "Provided that the certificate may be signed by a person occupying a responsible position.\n"
        "THE SCHEDULE\n"
        "PART A\n"
        "Certificate for electronic record under section 63(4)(c) of Bharatiya Sakshya Adhiniyam.\n"
        "PART B\n"
        "Expert certification for hash value verification of electronic evidence.",
    )
    d1.save(bsa_pdf)
    d1.close()

    # Repealed IPC 1860 Section 302 -> BNS 103 crosswalk
    ipc_pdf = repealed_dir / "IPC_1860.pdf"
    d2 = fitz.open()
    p2 = d2.new_page()
    p2.insert_text(
        (50, 60),
        "CHAPTER XVI\n"
        "OF OFFENCES AFFECTING THE HUMAN BODY\n"
        "302. Punishment for murder.-\n"
        "Whoever commits murder shall be punished with death or imprisonment for life and fine.",
    )
    d2.save(ipc_pdf)
    d2.close()

    # Supreme Court Judgment with neutral citation in text + header meta + numbered para
    sc_pdf = judgments_dir / "sc_case.pdf"
    d3 = fitz.open()
    p3 = d3.new_page()
    p3.insert_text(
        (50, 60),
        "REPORTABLE\n"
        "2020 INSC 453\n"
        "Arjun Panditrao Khotkar v. Kailash Kushanrao Gorantyal\n"
        "73. The certificate required under Section 65B(4) is a condition precedent to the "
        "admissibility of secondary electronic evidence where the original device is not produced.",
    )
    d3.save(sc_pdf)
    d3.close()

    ingest_main(
        [
            "--active-statutes-dir",
            str(active_dir),
            "--repealed-statutes-dir",
            str(repealed_dir),
            "--judgments-dir",
            str(judgments_dir),
            "--corpus-version",
            "v2026.12-full",
            "--dry-run",
        ]
    )
    out = capsys.readouterr().out
    assert "Statute coverage: BSA_2023=3, IPC_1860=1" in out
    assert "Judgment coverage: 2020_INSC_453=2" in out
    assert "Status totals: ACTIVE=5, REPEALED=1" in out
    assert "chunks_indexed=0" in out
    assert "dry_run=True" in out

    chunks, _ = parse_directories(
        active_statutes_dir=active_dir,
        repealed_statutes_dir=repealed_dir,
        judgments_dir=judgments_dir,
        corpus_version="v2026.12-full",
    )
    bsa_63_4 = next(c for c in chunks if c.chunk_id == "BSA_2023_SEC_63_SUB_4")
    assert "IEA_1872_SEC_65B_REPEALED" in bsa_63_4.metadata.supersedes
    assert "65B(4) IEA" in bsa_63_4.metadata.search_aliases
    assert "Provided that" in bsa_63_4.text

    ipc_302 = next(c for c in chunks if c.chunk_id == "IPC_1860_SEC_302_REPEALED")
    assert "BNS_2023_SEC_103_SUB_1" in ipc_302.metadata.superseded_by

    para_73 = next(c for c in chunks if c.chunk_id == "2020_INSC_453_PARA_73")
    assert para_73.text.startswith(
        "[Citation: 2020 INSC 453 | Case: Arjun Panditrao Khotkar v. Kailash Kushanrao Gorantyal | Para 73]"
    )


def test_ocr_fallback_provenance_and_chunk_id_dedup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    from app.retrieval.hybrid_search import deduplicate_chunks

    # 1. Repeated distinct section header in StatuteParser disambiguates with _V2
    repeated_text = (
        "10. Punishment.—First text of section ten describing the primary offence.\n"
        "10. Punishment.—State amendment text adding an enhanced penalty for section ten."
    )
    parsed = StatuteParser(act_code="IPC_1860", year=1860, status=LegalStatus.REPEALED).parse_text(
        repeated_text
    )
    assert [c.chunk_id for c in parsed] == [
        "IPC_1860_SEC_10_REPEALED",
        "IPC_1860_SEC_10_REPEALED_V2",
    ]

    # 2. deduplicate_chunks keeps richest text and reports duplicate IDs
    c_short = parsed[0].model_copy(update={"text": "Short text."})
    c_rich = parsed[0].model_copy(update={"text": "Much richer and longer statutory text for section ten."})
    unique, dups = deduplicate_chunks([c_short, c_rich])
    assert len(unique) == 1
    assert unique[0].text == c_rich.text
    assert dups == ["IPC_1860_SEC_10_REPEALED"]

    # 3. Low-text PDF with --ocr off warns cleanly, 0 chunks; with --ocr on mocked succeeds with provenance='ocr'
    scan_dir = tmp_path / "scanned"
    scan_dir.mkdir()
    scan_pdf = scan_dir / "IPC_1860.pdf"
    doc = fitz.open()
    doc.new_page()
    doc.save(scan_pdf)
    doc.close()

    ingest_main(["--repealed-statutes-dir", str(scan_dir), "--dry-run"])
    out_no_ocr = capsys.readouterr().out
    assert "[WARN:low_text] IPC_1860.pdf" in out_no_ocr
    assert "chunks_parsed=0 chunks_deduped=0 chunks_indexed=0" in out_no_ocr

    # Unavailable OCR still fails closed without crashing
    monkeypatch.setattr(
        "app.ingest_corpus.extract_text_with_ocr",
        lambda path: ("", 1, "OCR dependencies unavailable (test)"),
    )
    ingest_main(["--repealed-statutes-dir", str(scan_dir), "--ocr", "--dry-run"])
    out_missing_ocr = capsys.readouterr().out
    assert "OCR dependencies unavailable" in out_missing_ocr

    # Mocked OCR returning sufficient text stamps source_extraction_method='ocr'
    monkeypatch.setattr(
        "app.ingest_corpus.extract_text_with_ocr",
        lambda path: (
            "302. Punishment for murder.—Whoever commits murder shall be punished with death or imprisonment for life.",
            1,
            None,
        ),
    )
    ocr_chunks, ocr_summaries = parse_directories(
        repealed_statutes_dir=scan_dir,
        corpus_version="v2026.12-ocr",
        enable_ocr=True,
    )
    assert len(ocr_chunks) == 1
    assert ocr_chunks[0].chunk_id == "IPC_1860_SEC_302_REPEALED"
    assert ocr_chunks[0].metadata.source_extraction_method == "ocr"
    assert ocr_summaries[0].extraction_method == "ocr"


async def test_synthesis_timeout_preserves_retrieved_authorities(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.agents.workflow import SYNTHESIS_TIMEOUT_RESPONSE, NyayaResearchWorkflow

    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _StubDenseEncoder(),
    )
    retriever = HybridLegalRetriever(
        collection_name="timeout_test",
        persist_directory=str(tmp_path / "chroma"),
        reranker=None,
    )
    chunk = LegalChunk(
        chunk_id="BNSS_2023_SEC_35_SUB_1",
        text="Any police officer may without an order from a Magistrate arrest without warrant.",
        metadata=ChunkMetadata(
            doc_type=DocumentType.STATUTE,
            status=LegalStatus.ACTIVE,
            act_or_citation="BNSS_2023",
            section_or_para="35(1)",
            parent_heading="Arrest without warrant",
            year=2023,
        ),
    )
    retriever.index_chunks([chunk])

    wf = NyayaResearchWorkflow(
        retriever=retriever,
        synthesis_timeout_seconds=0.05,
        max_synthesis_chunks=6,
        max_retries=0,
    )

    async def _slow_turn(
        question: str,
        user_id: str,
        response_mode: str = "research",
        **kwargs: object,
    ) -> str:
        wf.toolset.search_legal_corpus("arrest without warrant", top_k=10)
        raise TimeoutError("simulated synthesis timeout")

    monkeypatch.setattr(wf, "_run_research_turn", _slow_turn)

    res = await wf.answer_query("When may police arrest without warrant under BNSS 35?")
    assert res.abstained is True
    assert res.verified is False
    assert res.verification.reason.startswith("SYNTHESIS_TIMEOUT")
    assert res.answer == SYNTHESIS_TIMEOUT_RESPONSE
    assert res.cited_chunk_ids == ["BNSS_2023_SEC_35_SUB_1"]
    assert "BNSS_2023_SEC_35_SUB_1" in res.retrieved_chunks


async def test_rate_limited_preserves_retrieved_authorities(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.agents.workflow import RATE_LIMITED_RESPONSE, NyayaResearchWorkflow

    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _StubDenseEncoder(),
    )
    retriever = HybridLegalRetriever(
        collection_name="rate_limit_test",
        persist_directory=str(tmp_path / "chroma"),
        reranker=None,
    )
    chunk = LegalChunk(
        chunk_id="BSA_2023_SEC_63_SUB_4",
        text="In any proceeding where it is desired to give a statement in evidence by virtue of section 63, a certificate shall be produced.",
        metadata=ChunkMetadata(
            doc_type=DocumentType.STATUTE,
            status=LegalStatus.ACTIVE,
            act_or_citation="BSA_2023",
            section_or_para="63(4)",
            parent_heading="Admissibility of electronic records",
            year=2023,
        ),
    )
    retriever.index_chunks([chunk])

    wf = NyayaResearchWorkflow(
        retriever=retriever,
        synthesis_timeout_seconds=5.0,
        max_synthesis_chunks=5,
        max_retries=0,
        enable_ollama_fallback=False,
    )

    async def _rate_limited_turn(**kwargs: object) -> str:
        raise RuntimeError("429 RESOURCE_EXHAUSTED: FreeTier quota exceeded")

    monkeypatch.setattr(wf, "_run_research_turn", _rate_limited_turn)

    res = await wf.answer_query("What does Section 63(4) BSA require?")
    assert res.abstained is True
    assert res.verified is False
    assert res.verification.reason.startswith("RATE_LIMITED")
    assert res.answer == RATE_LIMITED_RESPONSE
    assert res.cited_chunk_ids == ["BSA_2023_SEC_63_SUB_4"]
    assert "BSA_2023_SEC_63_SUB_4" in res.retrieved_chunks


async def test_transient_responses_are_not_cached_and_bypass_cache_reruns(
    tmp_path: Path,
) -> None:
    from app.agents.verifier import VerificationOutcome
    from app.agents.workflow import (
        RATE_LIMITED_RESPONSE,
        SYNTHESIS_TIMEOUT_RESPONSE,
        NyayaResearchResponse,
    )
    from app.core.database import NyayaDatabase

    db = NyayaDatabase(db_path=tmp_path / "cache_guard.db")
    await db.initialize()

    timeout_resp = NyayaResearchResponse(
        answer=SYNTHESIS_TIMEOUT_RESPONSE,
        abstained=True,
        verified=False,
        cited_chunk_ids=["BNSS_2023_SEC_35_SUB_1"],
        verification=VerificationOutcome(
            passed=False,
            abstained=True,
            final_answer=SYNTHESIS_TIMEOUT_RESPONSE,
            cited_chunk_ids=["BNSS_2023_SEC_35_SUB_1"],
            invalid_chunk_ids=[],
            reason="SYNTHESIS_TIMEOUT: Research agent timed out.",
        ),
    )
    rate_limit_resp = NyayaResearchResponse(
        answer=RATE_LIMITED_RESPONSE,
        abstained=True,
        verified=False,
        cited_chunk_ids=["BNSS_2023_SEC_35_SUB_1"],
        verification=VerificationOutcome(
            passed=False,
            abstained=True,
            final_answer=RATE_LIMITED_RESPONSE,
            cited_chunk_ids=["BNSS_2023_SEC_35_SUB_1"],
            invalid_chunk_ids=[],
            reason="RATE_LIMITED: 429 RESOURCE_EXHAUSTED.",
        ),
    )

    await db.set_cached_response("What is BNSS 35?", "v1", timeout_resp)
    assert await db.get_cached_response("What is BNSS 35?", "v1") is None

    await db.set_cached_response("What is BNSS 35?", "v1", rate_limit_resp)
    assert await db.get_cached_response("What is BNSS 35?", "v1") is None

    verified_resp = NyayaResearchResponse(
        answer="Police may arrest without warrant [BNSS_2023_SEC_35_SUB_1].",
        abstained=False,
        verified=True,
        cited_chunk_ids=["BNSS_2023_SEC_35_SUB_1"],
        verification=VerificationOutcome(
            passed=True,
            abstained=False,
            final_answer="Police may arrest without warrant [BNSS_2023_SEC_35_SUB_1].",
            cited_chunk_ids=["BNSS_2023_SEC_35_SUB_1"],
            invalid_chunk_ids=[],
            reason="Grounded.",
        ),
    )
    await db.set_cached_response("What is BNSS 35?", "v1", verified_resp)
    hit = await db.get_cached_response("What is BNSS 35?", "v1")
    assert hit is not None
    assert hit.verified is True


async def test_eval_runner_pacing_rate_limit_retry_and_failure_diagnostics(
    tmp_path: Path,
) -> None:
    import json
    from types import SimpleNamespace

    from evals.run_evals import (
        evaluate_dataset,
        format_failure_diagnostics,
        parse_args,
    )

    from app.agents.verifier import VerificationOutcome
    from app.agents.workflow import RATE_LIMITED_RESPONSE, NyayaResearchResponse
    from app.core.database import NyayaDatabase

    args_default = parse_args([])
    assert args_default.delay_ms == 4200
    args_fast = parse_args(["--delay-ms", "0", "--max-cases", "2"])
    assert args_fast.delay_ms == 0
    assert args_fast.max_cases == 2

    dataset_path = tmp_path / "mini_golden.json"
    dataset_path.write_text(
        json.dumps(
            [
                {
                    "id": "E1",
                    "category": "single_statute",
                    "question": "What is Section 318(1) BNS?",
                    "expected_chunk_ids": ["BNS_2023_SEC_318_SUB_1"],
                    "must_abstain": False,
                },
                {
                    "id": "E2",
                    "category": "single_statute",
                    "question": "What is Section 103(1) BNS?",
                    "expected_chunk_ids": ["BNS_2023_SEC_103_SUB_1"],
                    "must_abstain": False,
                },
            ]
        ),
        encoding="utf-8",
    )

    chunk_318 = LegalChunk(
        chunk_id="BNS_2023_SEC_318_SUB_1",
        text="Whoever deceives any person fraudulently or dishonestly cheats.",
        metadata=ChunkMetadata(
            doc_type=DocumentType.STATUTE,
            status=LegalStatus.ACTIVE,
            act_or_citation="BNS_2023",
            section_or_para="318(1)",
            parent_heading="Cheating",
            year=2023,
        ),
    )

    calls: dict[str, int] = {"E1": 0, "E2": 0}

    class _StubWorkflow:
        toolset = SimpleNamespace(retriever=SimpleNamespace(active_corpus_version="v1"))

        async def answer_query(self, question: str) -> NyayaResearchResponse:
            if "318" in question:
                calls["E1"] += 1
                if calls["E1"] == 1:
                    return NyayaResearchResponse(
                        answer=RATE_LIMITED_RESPONSE,
                        abstained=True,
                        verified=False,
                        cited_chunk_ids=["BNS_2023_SEC_318_SUB_1"],
                        retrieved_chunks={"BNS_2023_SEC_318_SUB_1": chunk_318},
                        verification=VerificationOutcome(
                            passed=False,
                            abstained=True,
                            final_answer=RATE_LIMITED_RESPONSE,
                            cited_chunk_ids=["BNS_2023_SEC_318_SUB_1"],
                            invalid_chunk_ids=[],
                            reason="RATE_LIMITED: 429 RESOURCE_EXHAUSTED",
                        ),
                    )
                return NyayaResearchResponse(
                    answer="Cheating is defined in [BNS_2023_SEC_318_SUB_1].",
                    abstained=False,
                    verified=True,
                    cited_chunk_ids=["BNS_2023_SEC_318_SUB_1"],
                    retrieved_chunks={"BNS_2023_SEC_318_SUB_1": chunk_318},
                    verification=VerificationOutcome(
                        passed=True,
                        abstained=False,
                        final_answer="Cheating is defined in [BNS_2023_SEC_318_SUB_1].",
                        cited_chunk_ids=["BNS_2023_SEC_318_SUB_1"],
                        invalid_chunk_ids=[],
                        reason="Grounded.",
                    ),
                )

            calls["E2"] += 1
            return NyayaResearchResponse(
                answer="No verified provision found.",
                abstained=True,
                verified=False,
                cited_chunk_ids=[],
                retrieved_chunks={},
                verification=VerificationOutcome(
                    passed=False,
                    abstained=True,
                    final_answer="No verified provision found.",
                    cited_chunk_ids=[],
                    invalid_chunk_ids=[],
                    reason="NO_CORPUS_MATCH: Missing chunk.",
                ),
            )

    db = NyayaDatabase(db_path=tmp_path / "eval_pacing.db")
    await db.initialize()

    summary, details = await evaluate_dataset(
        workflow=_StubWorkflow(),  # type: ignore[arg-type]
        db=db,
        dataset_path=dataset_path,
        top_k=5,
        inter_case_delay_seconds=0.0,
        rate_limit_backoff_seconds=0.01,
    )
    assert calls["E1"] == 2
    assert summary["fp"] == 1
    assert details[0].passed is True
    assert details[1].passed is False
    assert details[1].missing_expected_ids == ["BNS_2023_SEC_103_SUB_1"]

    diag = format_failure_diagnostics(details)
    assert "Failing Cases (1 / 2)" in diag
    assert "E2 [single_statute]" in diag
    assert "NO_CORPUS_MATCH" in diag
    assert "missing=[BNS_2023_SEC_103_SUB_1]" in diag


async def test_ollama_fallback_on_gemini_429_and_fail_closed_verification(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.agents.verifier import EntailmentVerdict
    from app.agents.workflow import NyayaResearchWorkflow
    from app.core.config import Settings

    monkeypatch.setattr(
        "app.retrieval.hybrid_search.TextEmbedding",
        lambda model_name, **_: _StubDenseEncoder(),
    )

    # Verify Settings accepts explicit LLM_PROVIDER=ollama without requiring GOOGLE_API_KEY.
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    monkeypatch.setenv("NYAYA_REQUIRE_API_KEY", "true")
    monkeypatch.delenv("GOOGLE_API_KEY", raising=False)
    ollama_settings = Settings()
    assert ollama_settings.llm_provider == "ollama"
    assert ollama_settings.ollama_model == "llama3.2:latest"
    assert ollama_settings.ollama_base_url == "http://localhost:11434"
    assert ollama_settings.enable_ollama_fallback is True

    retriever = HybridLegalRetriever(
        collection_name="nyaya_ollama_fallback_test",
        persist_directory=str(tmp_path / "chroma_ollama"),
        reranker=None,
    )
    chunk = LegalChunk(
        chunk_id="BNS_2023_SEC_318_SUB_1",
        text="Section 318(1) BNS 2023 defines cheating.",
        metadata=ChunkMetadata(
            doc_type=DocumentType.STATUTE,
            status=LegalStatus.ACTIVE,
            act_or_citation="BNS_2023",
            section_or_para="318(1)",
            year=2023,
        ),
    )
    retriever.index_chunks([chunk])

    workflow = NyayaResearchWorkflow(
        retriever=retriever,
        llm_provider="gemini",
        ollama_base_url="http://localhost:11434",
        ollama_model="llama3.2:latest",
        enable_ollama_fallback=True,
    )

    async def _gemini_429(*args: object, **kwargs: object) -> str:
        raise RuntimeError("429 RESOURCE_EXHAUSTED: Gemini daily quota exceeded")

    async def _ollama_up(base_url: str = "http://localhost:11434", timeout_seconds: float = 2.0) -> bool:
        return True

    async def _ollama_chat_grounded(**kwargs: object) -> str:
        return "Cheating is defined under Section 318(1) BNS [BNS_2023_SEC_318_SUB_1]."

    async def _verifier_grounded(*args: object, **kwargs: object) -> EntailmentVerdict:
        return EntailmentVerdict(
            is_grounded=True,
            unsupported_claims=[],
            reason="All claims directly supported by BNS_2023_SEC_318_SUB_1.",
        )

    monkeypatch.setattr(workflow, "_run_research_turn", _gemini_429)
    monkeypatch.setattr("app.agents.workflow.is_ollama_available", _ollama_up)
    monkeypatch.setattr("app.agents.workflow.call_ollama_chat", _ollama_chat_grounded)
    monkeypatch.setattr(workflow.verifier, "_run_entailment_check", _verifier_grounded)

    resp = await workflow.answer_query("What does Section 318(1) BNS define?")
    assert resp.abstained is False
    assert resp.verified is True
    assert resp.llm_provider_used == "ollama:llama3.2:latest"
    assert resp.cited_chunk_ids == ["BNS_2023_SEC_318_SUB_1"]

    # Fail-closed check: Ollama draft omitting [CHUNK_ID] citations must still abstain.
    async def _ollama_chat_uncited(**kwargs: object) -> str:
        return "Cheating is defined under Section 318(1) BNS."

    monkeypatch.setattr("app.agents.workflow.call_ollama_chat", _ollama_chat_uncited)
    uncited_resp = await workflow.answer_query("What does Section 318(1) BNS define?")
    assert uncited_resp.abstained is True
    assert uncited_resp.verified is False
    assert uncited_resp.llm_provider_used == "ollama:llama3.2:latest"
    assert "MISSING_CITATIONS" in uncited_resp.verification.reason
