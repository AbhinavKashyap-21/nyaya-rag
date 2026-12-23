from __future__ import annotations

import json
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from app.agents.quoted_law import as_text, quote_the_law
from app.agents.workflow import (
    NyayaResearchWorkflow,
    local_answer_schema,
    local_answer_text,
)
from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus


def _chunk(chunk_id: str, text: str, heading: str = "Theft") -> LegalChunk:
    return LegalChunk(
        chunk_id=chunk_id,
        text=f"[Act: BNS | {heading}] {text}",
        metadata=ChunkMetadata(
            doc_type=DocumentType.STATUTE,
            status=LegalStatus.ACTIVE,
            act_or_citation="BNS_2023",
            section_or_para="303",
            parent_heading=heading,
            year=2023,
        ),
    )


DEFINITION = _chunk("BNS_2023_SEC_303_SUB_1", "(1) Whoever moves property commits theft.")
PUNISHMENT = _chunk("BNS_2023_SEC_303_SUB_2", "(2) Whoever steals shall be punished with fine.")
SNATCHING = _chunk("BNS_2023_SEC_304", "Theft is snatching if sudden.", "Snatching")


def test_quotes_are_word_for_word_and_grouped_by_section() -> None:
    sections = quote_the_law("what is theft", [DEFINITION, SNATCHING, PUNISHMENT])
    assert [s.title for s in sections] == ["Theft", "Snatching"]
    assert [p.text for p in sections[0].passages] == [
        "(1) Whoever moves property commits theft.",
        "(2) Whoever steals shall be punished with fine.",
    ]
    assert "[BNS_2023_SEC_304]" in as_text(sections)


def test_punishment_questions_put_the_punishment_first() -> None:
    sections = quote_the_law("punishment for theft", [DEFINITION, PUNISHMENT])
    assert sections[0].passages[0].chunk_id == "BNS_2023_SEC_303_SUB_2"


def test_only_five_sections_are_quoted() -> None:
    chunks = [_chunk(f"BNS_2023_SEC_{n}", "Text.") for n in range(10, 18)]
    assert len(quote_the_law("x", chunks)) == 5


def test_local_model_can_only_cite_what_was_found() -> None:
    schema = local_answer_schema("irac", ["A_1", "B_2"])
    assert schema["required"] == ["Issue", "Rule", "Application", "Conclusion"]
    items = schema["properties"]["Rule"]["items"]
    assert items["properties"]["source"]["enum"] == ["A_1", "B_2"]


def test_local_answer_uses_only_the_checked_source_field() -> None:
    raw = json.dumps({"Answer": [{"source": "A_1", "statement": "Up to 3 years [MADE_UP_9]"}]})
    assert local_answer_text(raw) == "Up to 3 years [A_1]"
    assert local_answer_text("plain text [A_1]") == "plain text [A_1]"
    assert local_answer_text("[]") == ""


class _Limiter:
    def check(self, _: str) -> tuple[bool, int]:
        return True, 0


@pytest.fixture
def workflow(monkeypatch: pytest.MonkeyPatch) -> NyayaResearchWorkflow:
    built = NyayaResearchWorkflow(retriever=object(), llm_provider="ollama")  # type: ignore[arg-type]

    async def gather(*_: Any) -> list[str]:
        built.toolset.current_state.record_chunks([DEFINITION, PUNISHMENT])
        return []

    monkeypatch.setattr(built, "gather_evidence", gather)
    monkeypatch.setattr(built.toolset, "find_library_gap", lambda _: None)
    return built


async def test_law_answers_never_call_a_model(
    workflow: NyayaResearchWorkflow, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(**_: Any) -> str:
        raise AssertionError("a model was called")

    monkeypatch.setattr("app.agents.workflow.call_ollama_chat", fail)
    result = await workflow.answer_query("Punishment for theft?", response_mode="law")
    assert not result.abstained and result.llm_provider_used == "none"
    assert result.cited_chunk_ids == ["BNS_2023_SEC_303_SUB_2", "BNS_2023_SEC_303_SUB_1"]


async def test_a_dead_model_still_leaves_the_law(
    workflow: NyayaResearchWorkflow, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def refuse(**_: Any) -> str:
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("app.agents.workflow.call_ollama_chat", refuse)
    result = await workflow.answer_query("Punishment for theft?")
    assert result.abstained
    assert result.verification.reason.startswith("MODEL_UNAVAILABLE")
    assert list(result.retrieved_chunks) == [DEFINITION.chunk_id, PUNISHMENT.chunk_id]


async def test_the_api_returns_the_law_beside_a_failed_answer(
    workflow: NyayaResearchWorkflow, monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    from app.core.database import NyayaDatabase
    from app.main import AppServices, app

    async def refuse(**_: Any) -> str:
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr("app.agents.workflow.call_ollama_chat", refuse)
    db = NyayaDatabase(tmp_path / "test.db")
    await db.initialize()

    class Retriever:
        active_corpus_version = "test"

    monkeypatch.setattr(
        app.state,
        "services",
        AppServices(
            db=db,
            retriever=Retriever(),  # type: ignore[arg-type]
            workflow=workflow,
            default_eval_dataset=tmp_path,
            default_top_k=5,
        ),
        raising=False,
    )
    response = TestClient(app).post("/query", json={"question": "Punishment for theft?"})
    assert response.status_code == 200
    body = response.json()
    assert body["abstained"] is True
    assert body["law"][0]["passages"][0]["text"].endswith("punished with fine.")
