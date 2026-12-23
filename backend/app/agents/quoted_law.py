"""Answers a question with the law itself, word for word. No model is involved.

Used on its own for the "law" answer, and beside any AI answer that failed or was held back.
"""

from __future__ import annotations

from collections.abc import Iterable

from pydantic import BaseModel

from app.agents.tools import ASKS_PUNISHMENT_RE, PUNISHED_RE
from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus
from app.retrieval.section_index import chunk_body, section_of

# The search is scored on its first five sections, so that is how many a reader gets to see.
MAX_SECTIONS = 5


class LawPassage(BaseModel):
    chunk_id: str
    text: str


class LawSection(BaseModel):
    """One section of an Act, or one paragraph of a judgment, with the passages search found."""

    section_id: str
    title: str
    repealed: bool
    passages: list[LawPassage]


def _judgment_title(meta: ChunkMetadata) -> str:
    """Names the case and the judge for older judgments, where one judge may disagree with another."""
    page, _, judge = meta.section_or_para.partition(", ")
    if not page.startswith("page "):
        return ""
    return f"{meta.parent_heading} ({judge})" if judge else str(meta.parent_heading)


def quote_the_law(question: str, chunks: Iterable[LegalChunk]) -> list[LawSection]:
    """Groups passages by section, keeping the order search ranked them in."""
    asks_punishment = ASKS_PUNISHMENT_RE.search(question) is not None
    grouped: dict[str, list[LegalChunk]] = {}
    for chunk in chunks:
        grouped.setdefault(section_of(chunk.chunk_id), []).append(chunk)

    sections: list[LawSection] = []
    for section_id, found in list(grouped.items())[:MAX_SECTIONS]:
        if asks_punishment:
            found = sorted(found, key=lambda c: PUNISHED_RE.search(c.text) is None)
        meta = found[0].metadata
        is_statute = meta.doc_type == DocumentType.STATUTE
        sections.append(
            LawSection(
                section_id=section_id,
                title=(meta.parent_heading or "") if is_statute else _judgment_title(meta),
                repealed=meta.status == LegalStatus.REPEALED,
                passages=[
                    LawPassage(chunk_id=c.chunk_id, text=chunk_body(c.text).strip()) for c in found
                ],
            )
        )
    return sections


def as_text(sections: list[LawSection]) -> str:
    """The same law as plain text with a citation after each passage, for copying and export."""
    lines: list[str] = []
    for section in sections:
        if section.title:
            lines.append(f"### {section.title}{' (repealed)' if section.repealed else ''}")
        lines += [f"{p.text} [{p.chunk_id}]" for p in section.passages]
    return "\n\n".join(lines)
