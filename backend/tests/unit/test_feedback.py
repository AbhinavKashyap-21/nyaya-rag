from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.feedback import hide_contact_details, router

PICK = {
    "question": "someone stole my cycle",
    "shown": ["BNS_2023_SEC_303", "BNS_2023_SEC_317"],
    "right_section": "BNS_2023_SEC_303",
    "agreed_to_share": True,
}


def _client(tmp_path: Path, admin_key: str | None = "secret") -> TestClient:
    class Db:
        db_path = tmp_path / "feedback.db"
        timeout = 5.0

    class Limiter:
        def check(self, _: str) -> tuple[bool, int]:
            return True, 0

    class Retriever:
        active_corpus_version = "test"

    class Services:
        db = Db()
        rate_limiter = Limiter()
        retriever = Retriever()
        admin_api_key = admin_key

    app = FastAPI()
    app.include_router(router)
    app.state.services = Services()
    return TestClient(app)


def test_a_shared_pick_is_saved_and_only_the_owner_can_read_it(tmp_path: Path) -> None:
    client = _client(tmp_path)
    assert client.post("/feedback", json=PICK).status_code == 204
    assert client.post("/feedback", json={**PICK, "right_section": None}).status_code == 204
    assert client.get("/feedback").status_code == 401
    saved = client.get("/feedback", headers={"X-Admin-Key": "secret"}).json()
    assert [item["right_section"] for item in saved] == ["BNS_2023_SEC_303", None]
    assert set(saved[0]) == {"day", "question", "shown", "right_section", "corpus_version"}


def test_feedback_stays_closed_when_no_admin_key_is_set(tmp_path: Path) -> None:
    assert _client(tmp_path, admin_key=None).get("/feedback").status_code == 403


@pytest.mark.parametrize(
    "change",
    [
        {"agreed_to_share": False},
        {"right_section": "BNS_2023_SEC_999"},
        {"shown": ["<script>"], "right_section": None},
    ],
)
def test_nothing_is_saved_without_agreement_or_with_a_made_up_pick(
    tmp_path: Path, change: dict[str, object]
) -> None:
    client = _client(tmp_path)
    assert client.post("/feedback", json={**PICK, **change}).status_code == 422
    assert client.get("/feedback", headers={"X-Admin-Key": "secret"}).json() == []


def test_contact_details_are_hidden_but_section_numbers_stay() -> None:
    text = "IPC 420 case, call 98765 43210 or mail a.b@example.com"
    assert hide_contact_details(text) == "IPC 420 case, call [number] or mail [email]"
