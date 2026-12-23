from __future__ import annotations

from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus
from app.retrieval.reranker import ScoredChunk
from app.study import (
    keep_cited_paragraphs,
    own_paragraphs,
    parse_json_object,
    router,
    translation_is_faithful,
)


def _chunk(chunk_id: str, label: str, text: str = "Some text.") -> LegalChunk:
    is_statute = "_SEC_" in chunk_id
    return LegalChunk(
        chunk_id=chunk_id,
        text=text,
        metadata=ChunkMetadata(
            doc_type=DocumentType.STATUTE if is_statute else DocumentType.JUDGMENT,
            status=LegalStatus.ACTIVE,
            act_or_citation="BNS_2023" if is_statute else "2020_INSC_453",
            section_or_para=label,
            year=2023 if is_statute else 2020,
        ),
    )


THEFT = _chunk("BNS_2023_SEC_303_SUB_1", "303(1)", "Whoever takes movable property dishonestly.")


class _Retriever:
    def retrieve(self, query: str, top_k: int = 5, **_: Any) -> list[ScoredChunk]:
        return [ScoredChunk(chunk=THEFT, rrf_score=1.0)]

    def get_chunk(self, chunk_id: str) -> LegalChunk | None:
        return THEFT if chunk_id.startswith("BNS_2023_SEC_303") else None

    def get_section_chunks(self, section_id: str) -> list[LegalChunk]:
        return [THEFT]

    def get_judgment_chunks(self, citation: str) -> list[LegalChunk]:
        return [] if citation != "2020 INSC 453" else [_chunk("2020_INSC_453_PARA_1", "1")]


class _Workflow:
    llm_provider = "nvidia"

    def __init__(self, reply: str | Exception) -> None:
        self.reply = reply

    async def generate_text(self, system_prompt: str, user_prompt: str, **_: Any) -> str:
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


class _Limiter:
    def check(self, _: str) -> tuple[bool, int]:
        return True, 0


def _client(reply: str | Exception) -> TestClient:
    app = FastAPI()
    app.include_router(router)

    class Services:
        workflow = _Workflow(reply)
        retriever = _Retriever()
        rate_limiter = _Limiter()

    app.state.services = Services()
    return TestClient(app)


COUNTER = {
    "proposition": "Keeping a borrowed phone is theft",
    "argument": "He kept the phone dishonestly, so it is theft.",
}

def test_own_paragraphs_skips_headnotes_quotations_and_stray_numbers() -> None:
    labels = ["3", "4", "1", "2", "3", "4", "5", "15", "16", "6", "7", "136"]
    chunks = [_chunk(f"2020_INSC_453_PARA_{n}_V{i}", n) for i, n in enumerate(labels)]
    own = own_paragraphs(chunks)
    assert [i for i, c in enumerate(chunks) if c.chunk_id in own] == [2, 3, 4, 5, 6, 9, 10]
    assert own_paragraphs([]) == set()


def test_counter_drops_paragraphs_without_a_given_source() -> None:
    reply = (
        "Theft needs a taking [BNS_2023_SEC_303_SUB_1].\n\n"
        "An invented case says otherwise [1999_INSC_1_PARA_2].\n\n"
        "No source here.\n\nBENCH: Where was the taking?"
    )
    body = _client(reply).post("/study/counter", json=COUNTER).json()
    assert body["argument"] == "Theft needs a taking [BNS_2023_SEC_303_SUB_1]."
    assert body["bench_question"] == "Where was the taking?"
    assert [s["chunk_id"] for s in body["sources"]] == ["BNS_2023_SEC_303_SUB_1"]


@pytest.mark.parametrize("reply", [httpx.ConnectError("down"), "Nothing cited at all."])
def test_counter_still_returns_sources_without_a_usable_reply(reply: str | Exception) -> None:
    response = _client(reply).post("/study/counter", json=COUNTER)
    assert response.status_code == 200
    assert response.json()["argument"] == ""
    assert response.json()["sources"][0]["chunk_id"] == "BNS_2023_SEC_303_SUB_1"


def test_translation_must_keep_citations_and_numbers() -> None:
    source = "Up to 3 years [BNS_2023_SEC_303_SUB_2]."
    good = "3 साल तक [BNS_2023_SEC_303_SUB_2]।"
    assert translation_is_faithful(source, good)
    assert not translation_is_faithful(source, "3 साल तक।")
    assert not translation_is_faithful(source, "7 साल तक [BNS_2023_SEC_303_SUB_2]।")
    payload = {"text": source, "language": "hi"}
    assert _client(good).post("/study/translate", json=payload).json() == {"text": good}
    assert _client("7 साल").post("/study/translate", json=payload).status_code == 502
    bad_language = {"text": source, "language": "xx"}
    assert _client(good).post("/study/translate", json=bad_language).status_code == 422


def test_unknown_judgment_is_not_found() -> None:
    client = _client("")
    assert client.get("/judgments/1999 INSC 1").status_code == 404
    assert client.get("/judgments/2020 INSC 453").json()["paragraphs"][0]["quoted"] is False


def test_reply_helpers() -> None:
    assert parse_json_object('Sure: {"a": 1} done') == {"a": 1}
    assert keep_cited_paragraphs("A [X_1].\n\nB.", {"X_1"}) == "A [X_1]."
