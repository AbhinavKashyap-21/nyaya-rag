"""Which section answered a reader's question, saved only when they agree to share it.

Each saved pick is a real question with its right answer, which is what the search needs to be
tested and improved. No name, user id or address is stored, only the day it arrived.
"""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any, Literal

import aiosqlite
from fastapi import APIRouter, HTTPException, Request, status
from pydantic import BaseModel, Field, model_validator

from app.core.security import extract_client_ip, sanitize_user_question, verify_admin_api_key

router = APIRouter()

_SCHEMA = """
CREATE TABLE IF NOT EXISTS section_feedback (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day TEXT NOT NULL,
    question TEXT NOT NULL,
    shown_json TEXT NOT NULL,
    right_section TEXT,
    corpus_version TEXT NOT NULL
)
"""
_SECTION_ID = r"^[A-Z0-9_]{3,80}$"
_EMAIL_RE = re.compile(r"\S+@\S+\.\S+")
# Ten or more digits, however they are spaced: phone, Aadhaar, account and card numbers.
_LONG_NUMBER_RE = re.compile(r"(?:\+?\d[\s-]?){10,}")


def hide_contact_details(text: str) -> str:
    return _LONG_NUMBER_RE.sub("[number] ", _EMAIL_RE.sub("[email]", text)).strip()


class FeedbackRequest(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)
    shown: list[str] = Field(..., min_length=1, max_length=10)
    # Empty means none of the sections shown was right.
    right_section: str | None = Field(default=None, pattern=_SECTION_ID)
    agreed_to_share: Literal[True]

    @model_validator(mode="after")
    def _pick_was_shown(self) -> FeedbackRequest:
        if any(re.fullmatch(_SECTION_ID, s) is None for s in self.shown):
            raise ValueError("shown must hold section ids")
        if self.right_section is not None and self.right_section not in self.shown:
            raise ValueError("right_section must be one of the sections shown")
        return self


class FeedbackItem(BaseModel):
    day: str
    question: str
    shown: list[str]
    right_section: str | None
    corpus_version: str


def _services(request: Request) -> Any:
    services = getattr(request.app.state, "services", None)
    if services is None:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Services are not initialized.")
    return services


@router.post("/feedback", status_code=status.HTTP_204_NO_CONTENT)
async def save_feedback(payload: FeedbackRequest, request: Request) -> None:
    services = _services(request)
    allowed, retry_after = services.rate_limiter.check(extract_client_ip(request))
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            "Too many requests. Please retry later.",
            headers={"Retry-After": str(retry_after)},
        )
    async with aiosqlite.connect(services.db.db_path, timeout=services.db.timeout) as db:
        await db.execute(_SCHEMA)
        await db.execute(
            "INSERT INTO section_feedback (day, question, shown_json, right_section, corpus_version)"
            " VALUES (?, ?, ?, ?, ?)",
            (
                datetime.now(UTC).date().isoformat(),
                hide_contact_details(sanitize_user_question(payload.question)),
                json.dumps(payload.shown),
                payload.right_section,
                services.retriever.active_corpus_version or "default",
            ),
        )
        await db.commit()


@router.get("/feedback", response_model=list[FeedbackItem])
async def list_feedback(request: Request) -> list[FeedbackItem]:
    """Everything readers shared, for the site's owner."""
    services = _services(request)
    if not services.admin_api_key:
        # Other admin routes are open without a key. Readers' own words must not be.
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Set NYAYA_ADMIN_API_KEY to read feedback.")
    verify_admin_api_key(request, services.admin_api_key)
    async with aiosqlite.connect(services.db.db_path, timeout=services.db.timeout) as db:
        await db.execute(_SCHEMA)
        cursor = await db.execute(
            "SELECT day, question, shown_json, right_section, corpus_version"
            " FROM section_feedback ORDER BY id"
        )
        rows = await cursor.fetchall()
    return [
        FeedbackItem(
            day=row[0],
            question=row[1],
            shown=json.loads(row[2]),
            right_section=row[3],
            corpus_version=row[4],
        )
        for row in rows
    ]
