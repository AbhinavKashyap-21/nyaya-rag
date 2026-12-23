from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

import app.question_language as language
from app.question_language import NOT_TRANSLATED, in_english, is_usable, needs_english

HINDI = "किसी ने उसके चेहरे पर तेज़ाब फेंक दिया"
ENGLISH = "Someone threw acid on her face"


class _Workflow:
    llm_provider = "nvidia"
    synthesis_limit = 6

    def __init__(self, *replies: str | Exception) -> None:
        self.replies = list(replies)
        self.asked: list[str] = []

    async def generate_text(self, system_prompt: str, user_prompt: str, **_: Any) -> str:
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    async def answer_query(self, question: str, **_: Any) -> Any:
        self.asked.append(question)
        raise RuntimeError("stop after the question")


@pytest.fixture(autouse=True)
def _fresh(monkeypatch: pytest.MonkeyPatch) -> None:
    language._known.clear()
    monkeypatch.setattr(language, "_PAUSES", (0.0, 0.0))


@pytest.mark.parametrize(
    "question",
    [
        HINDI,
        "Kisi ne uske chehre par tezaab phenk diya",
        "Police FIR nahi likh rahi",
        "Dhara 420 kya hai?",
        "Jaante hue kharab khana bechna",
        "मला पोलिसांनी अटक केली",
        "என்னை போலீஸ் கைது செய்தது",
    ],
)
def test_hindi_and_other_scripts_need_english(question: str) -> None:
    assert needs_english(question)


@pytest.mark.parametrize(
    "question",
    [
        ENGLISH,
        "Is mere possession of stolen property an offence?",
        "What is Section 318(4) BNS?",
        "Is a voidable contract void per se?",
        "What did the court hold in Arjun Panditrao Khotkar?",
        "What is a panchnama?",
        "Can a café owner sue? “Yes” or no",
    ],
)
def test_english_is_left_alone(question: str) -> None:
    assert not needs_english(question)


def test_a_translation_may_not_add_a_section_or_lose_a_number() -> None:
    assert is_usable("धारा ४२० क्या है?", "What is Section 420?")
    assert is_usable("पांच सौ के नकली नोट", "Fake 500 rupee notes")
    assert not is_usable(HINDI, "Is throwing acid an offence under Section 124 BNS?")
    assert not is_usable("Dhara 420 kya hai?", "What is cheating?")
    assert not is_usable(HINDI, HINDI)
    assert not is_usable(HINDI, "UNCLEAR")
    assert not is_usable(HINDI, "")


async def test_a_busy_model_gets_a_second_try_and_the_result_is_remembered() -> None:
    workflow = _Workflow(TimeoutError(), f'"{ENGLISH}"\n')
    assert await in_english(workflow, HINDI) == ENGLISH  # type: ignore[arg-type]
    assert await in_english(workflow, f" {HINDI} ") == ENGLISH  # type: ignore[arg-type]
    assert workflow.replies == []


async def test_a_failed_translation_is_not_remembered() -> None:
    workflow = _Workflow(TimeoutError(), TimeoutError(), ENGLISH)
    assert await in_english(workflow, HINDI) is None  # type: ignore[arg-type]
    assert await in_english(workflow, HINDI) == ENGLISH  # type: ignore[arg-type]


async def _client(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any, workflow: _Workflow
) -> TestClient:
    from app.core.database import NyayaDatabase
    from app.main import AppServices, app

    db = NyayaDatabase(tmp_path / "test.db")
    await db.initialize()

    class Retriever:
        active_corpus_version = "test"

    services = AppServices(
        db=db,
        retriever=Retriever(),  # type: ignore[arg-type]
        workflow=workflow,  # type: ignore[arg-type]
        default_eval_dataset=tmp_path,
        default_top_k=5,
    )
    monkeypatch.setattr(app.state, "services", services, raising=False)
    return TestClient(app)


async def test_nothing_is_searched_without_a_translation(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    workflow = _Workflow(TimeoutError(), TimeoutError())
    client = await _client(monkeypatch, tmp_path, workflow)
    body = client.post("/query", json={"question": HINDI, "response_mode": "law"}).json()
    assert body["abstained"] is True and body["law"] == [] and body["cited_chunk_ids"] == []
    assert body["verification_reason"] == NOT_TRANSLATED
    assert workflow.asked == []


async def test_the_english_version_is_searched(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Any
) -> None:
    workflow = _Workflow(ENGLISH)
    client = await _client(monkeypatch, tmp_path, workflow)
    client.post("/query", json={"question": HINDI, "response_mode": "law"})
    client.post("/query", json={"question": ENGLISH, "response_mode": "law"})
    assert workflow.asked == [ENGLISH, ENGLISH]
