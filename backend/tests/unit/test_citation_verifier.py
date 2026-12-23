from __future__ import annotations

import pytest

from app.agents.resilience import run_with_timeout_and_retry
from app.agents.verifier import (
    ABSTENTION_RESPONSE,
    ENTAILMENT_ABSTENTION_RESPONSE,
    MISSING_CITATIONS_RESPONSE,
    CitationVerifier,
    EntailmentVerdict,
    _strip_json_code_fences,
    tidy_citations,
)
from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus


def _sample_chunk(chunk_id: str = "BNS_2023_SEC_318_SUB_1") -> LegalChunk:
    return LegalChunk(
        chunk_id=chunk_id,
        text="Section 318(1) BNS 2023 defines cheating as deceiving a person fraudulently or dishonestly.",
        metadata=ChunkMetadata(
            doc_type=DocumentType.STATUTE,
            status=LegalStatus.ACTIVE,
            act_or_citation="BNS_2023",
            section_or_para="318(1)",
            year=2023,
        ),
    )


async def test_verifier_abstains_when_no_chunks_retrieved() -> None:
    verifier = CitationVerifier(min_chunks_required=1)

    outcome = await verifier.verify_and_finalize(
        question="What is Section 999 BNS?",
        draft_answer="Section 999 BNS deals with insider trading [BNS_2023_SEC_999].",
        retrieved_chunks={},
    )

    assert outcome.abstained is True
    assert outcome.passed is False
    assert outcome.final_answer == ABSTENTION_RESPONSE
    assert outcome.reason.startswith("NO_CORPUS_MATCH:")


async def test_verifier_abstains_on_opening_prose_refusal() -> None:
    verifier = CitationVerifier(min_chunks_required=1)
    chunks = {"BNS_2023_SEC_318_SUB_1": _sample_chunk()}

    outcome = await verifier.verify_and_finalize(
        question="What did 2026 INSC 9999 hold?",
        draft_answer=(
            "The retrieved evidence does not contain any case with citation 2026 INSC 9999. "
            "Section 318(1) BNS defines cheating [BNS_2023_SEC_318_SUB_1]."
        ),
        retrieved_chunks=chunks,
    )

    assert outcome.abstained is True
    assert outcome.passed is False
    assert outcome.cited_chunk_ids == []
    assert outcome.final_answer == ABSTENTION_RESPONSE
    assert outcome.reason.startswith("NO_CORPUS_MATCH:")


async def test_verifier_abstains_on_fabricated_chunk_id() -> None:
    verifier = CitationVerifier(min_chunks_required=1)
    chunks = {"BNS_2023_SEC_318_SUB_1": _sample_chunk()}

    outcome = await verifier.verify_and_finalize(
        question="What is cheating?",
        draft_answer="Cheating is defined in Section 999 [BNS_2023_SEC_999].",
        retrieved_chunks=chunks,
    )

    assert outcome.abstained is True
    assert outcome.passed is False
    assert outcome.invalid_chunk_ids == ["BNS_2023_SEC_999"]
    assert outcome.final_answer == ABSTENTION_RESPONSE


async def test_verifier_abstains_when_draft_has_no_citations() -> None:
    verifier = CitationVerifier(min_chunks_required=1)
    chunks = {"BNS_2023_SEC_318_SUB_1": _sample_chunk()}

    outcome = await verifier.verify_and_finalize(
        question="What is cheating?",
        draft_answer="Cheating involves deceiving a person dishonestly.",
        retrieved_chunks=chunks,
    )

    assert outcome.abstained is True
    assert outcome.passed is False
    assert outcome.cited_chunk_ids == []
    assert outcome.final_answer == MISSING_CITATIONS_RESPONSE
    assert outcome.reason.startswith("MISSING_CITATIONS:")


async def test_verifier_abstains_when_entailment_check_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    verifier = CitationVerifier(min_chunks_required=1)
    chunks = {"BNS_2023_SEC_318_SUB_1": _sample_chunk()}

    async def _fake_entailment(
        question: str,
        draft_answer: str,
        chunks: list[LegalChunk],
    ) -> EntailmentVerdict:
        return EntailmentVerdict(
            is_grounded=False,
            unsupported_claims=["Claims punishment is 10 years"],
            reason="Draft states 10 years imprisonment, which is not in the chunk.",
        )

    monkeypatch.setattr(verifier, "_run_entailment_check", _fake_entailment)

    outcome = await verifier.verify_and_finalize(
        question="What is cheating?",
        draft_answer="Cheating is punishable with 10 years imprisonment [BNS_2023_SEC_318_SUB_1].",
        retrieved_chunks=chunks,
    )

    assert outcome.abstained is True
    assert outcome.passed is False
    assert outcome.final_answer == ENTAILMENT_ABSTENTION_RESPONSE
    assert outcome.cited_chunk_ids == ["BNS_2023_SEC_318_SUB_1"]
    assert "Entailment check failed" in outcome.reason


async def test_verifier_passes_when_grounded(monkeypatch: pytest.MonkeyPatch) -> None:
    verifier = CitationVerifier(min_chunks_required=1)
    chunks = {"BNS_2023_SEC_318_SUB_1": _sample_chunk()}

    async def _fake_entailment(
        question: str,
        draft_answer: str,
        chunks: list[LegalChunk],
    ) -> EntailmentVerdict:
        return EntailmentVerdict(
            is_grounded=True,
            unsupported_claims=[],
            reason="All claims are directly entailed by BNS_2023_SEC_318_SUB_1.",
        )

    monkeypatch.setattr(verifier, "_run_entailment_check", _fake_entailment)

    draft = "Cheating is deceiving a person fraudulently or dishonestly [BNS_2023_SEC_318_SUB_1]."
    outcome = await verifier.verify_and_finalize(
        question="What is cheating?",
        draft_answer=draft,
        retrieved_chunks=chunks,
    )

    assert outcome.abstained is False
    assert outcome.passed is True
    assert outcome.cited_chunk_ids == ["BNS_2023_SEC_318_SUB_1"]
    assert outcome.final_answer == draft


def test_strip_json_code_fences_handles_markdown_blocks() -> None:
    fenced = '```json\n{"is_grounded": true, "unsupported_claims": [], "reason": "ok"}\n```'
    stripped = _strip_json_code_fences(fenced)
    verdict = EntailmentVerdict.model_validate_json(stripped)
    assert verdict.is_grounded is True
    assert verdict.reason == "ok"


async def test_verifier_fails_closed_on_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    verifier = CitationVerifier(min_chunks_required=1, step_timeout_seconds=0.05, max_retries=0)
    chunks = {"BNS_2023_SEC_318_SUB_1": _sample_chunk()}

    async def _slow_entailment(
        question: str,
        draft_answer: str,
        chunks: list[LegalChunk],
    ) -> EntailmentVerdict:
        import asyncio

        await asyncio.sleep(0.5)
        return EntailmentVerdict(is_grounded=True, reason="too late")

    monkeypatch.setattr(verifier, "_run_entailment_check", _slow_entailment)

    outcome = await verifier.verify_and_finalize(
        question="What is cheating?",
        draft_answer="Cheating is defined in BNS [BNS_2023_SEC_318_SUB_1].",
        retrieved_chunks=chunks,
    )

    assert outcome.passed is False
    assert outcome.abstained is True
    assert outcome.final_answer == ENTAILMENT_ABSTENTION_RESPONSE
    assert outcome.cited_chunk_ids == ["BNS_2023_SEC_318_SUB_1"]
    assert "failed closed" in outcome.reason.lower()


async def test_run_with_timeout_and_retry_recovers_on_429() -> None:
    attempts = 0

    async def _flaky() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return "ok"

    result = await run_with_timeout_and_retry(
        _flaky,
        timeout_seconds=1.0,
        max_retries=2,
        base_delay_seconds=0.01,
    )
    assert result == "ok"
    assert attempts == 2


@pytest.mark.parametrize(
    ("written", "tidied"),
    [
        ("Arrest [BNSS_2023_SEC_35_SUB_1(b)(i)-(ii)].", "Arrest [BNSS_2023_SEC_35_SUB_1]."),
        ("[BNS_2023_SEC_303, 2020_INSC_453_PARA_32]", "[BNS_2023_SEC_303] [2020_INSC_453_PARA_32]"),
        ("[IPC_1860_SEC_302_REPEALED]", "[IPC_1860_SEC_302_REPEALED]"),
        ("An order [sic] of 1973 [see above].", "An order [sic] of 1973 [see above]."),
    ],
)
def test_loose_citations_become_plain_ones(written: str, tidied: str) -> None:
    assert tidy_citations(written) == tidied
