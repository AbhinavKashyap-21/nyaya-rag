"""Judgments from before neutral citations, cited by page of the Supreme Court's own PDF.

Their files have no reliable paragraph numbers, and the numbers students see elsewhere belong to
one law report or another, so a passage is cited by the page it starts on. Where several judges
wrote, each passage carries its judge's name: a dissent must not pass for the law.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

import fitz

from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus
from app.ingestion.statute_parser import disambiguate_chunk_ids

_PASSAGE_CHARS = 1500
_PAGE_HEADER_RE = re.compile(r"^(?:http://JUDIS\.NIC\.IN|SUPREME COURT OF INDIA|Page \d+ of \d+)$")
_SENTENCE_END_RE = re.compile(r"(?<=[.?!;:])\s+(?=[\"'(A-Z0-9])")


@dataclass(frozen=True)
class OlderJudgment:
    title: str
    citation: str
    year: int
    # The heading line that opens each judge's opinion, in order. Empty when one judge wrote it.
    opinions: tuple[str, ...] = ()
    # What to look for when a question names the case and asks nothing more specific.
    about: str = ""
    # Words that mean this case even when nobody names it.
    known_for: str = ""
    # Long constitutional judgments drift into questions about crimes, so search them only when
    # the question is about them.
    only_when_named: bool = False


# Keyed by file name, which is also the first part of every passage id.
OLDER_JUDGMENTS: dict[str, OlderJudgment] = {
    "1996_SCR_284": OlderJudgment(
        "D.K. Basu v. State of West Bengal",
        "(1997) 1 SCC 416",
        1996,
        about="requirements to be followed in all cases of arrest or detention, memo of arrest",
    ),
    "1973_SCR_1": OlderJudgment(
        "Kesavananda Bharati v. State of Kerala",
        "(1973) 4 SCC 225",
        1973,
        (
            "S.M. Sikri, C.J.",
            "Shelat and Grover, JJ.",
            "K.S. Hegde and A.K. Mukherjea, JJ.",
            "A.N. Ray, J.",
            "P. Jaganmohan Reddy, J.",
            "D.G. Palekar, J.",
            "H.R. Khanna J.",
            "K.K. Mathew, J.",
            "M.H. Beg, J.",
            "S.N. Dwivedi, J.",
            "Y.V. Chandrachud, J.",
        ),
        about="the power of amendment under Article 368 does not include the power to alter the "
        "basic structure or framework of the Constitution",
        known_for=r"\b(?:basic structure|ke[sv]h?a[vs]an?anda)\b",
        only_when_named=True,
    ),
}


ONLY_WHEN_NAMED = tuple(key for key, case in OLDER_JUDGMENTS.items() if case.only_when_named)


def display_citation(key: str) -> str:
    known = OLDER_JUDGMENTS.get(key)
    return known.citation if known else key.replace("_", " ")


def key_from_citation(citation: str) -> str:
    plain = re.sub(r"[^A-Z0-9]+", "_", citation.upper()).strip("_")
    for key, case in OLDER_JUDGMENTS.items():
        if plain == re.sub(r"[^A-Z0-9]+", "_", case.citation).strip("_"):
            return key
    return plain


def parse_pages(key: str, pages: list[str]) -> list[LegalChunk]:
    case = OLDER_JUDGMENTS[key]
    waiting = list(case.opinions)
    judge = ""
    # Sentences in order, each with the page it starts on and the judge who wrote it.
    sentences: list[tuple[int, str, str]] = []
    for number, page in enumerate(pages, start=1):
        block: list[str] = []
        for line in [*page.splitlines(), None]:
            if line is None or (waiting and line.strip() == waiting[0]):
                text = re.sub(r"\s+", " ", " ".join(block)).strip()
                sentences += [(number, judge, s) for s in _SENTENCE_END_RE.split(text) if s]
                block = []
                if line is not None:
                    judge = waiting.pop(0)
            elif not _PAGE_HEADER_RE.match(line.strip()):
                block.append(line)
    if waiting:
        raise ValueError(f"{key}: no heading found for {', '.join(waiting)}")

    passages: list[tuple[int, str, list[str]]] = []
    for number, author, sentence in sentences:
        last = passages[-1] if passages else None
        if (
            last is None
            or last[1] != author
            or sum(map(len, last[2])) + len(sentence) > _PASSAGE_CHARS
        ):
            passages.append((number, author, [sentence]))
        else:
            last[2].append(sentence)

    chunks: list[LegalChunk] = []
    for number, author, parts in passages:
        where = f"page {number}" + (f", {author}" if author else "")
        chunks.append(
            LegalChunk(
                chunk_id=f"{key}_PAGE_{number}",
                text=f"[Citation: {case.citation} | Case: {case.title} | {where}] {' '.join(parts)}",
                metadata=ChunkMetadata(
                    doc_type=DocumentType.JUDGMENT,
                    status=LegalStatus.ACTIVE,
                    act_or_citation=key,
                    section_or_para=where,
                    parent_heading=case.title,
                    year=case.year,
                    court="Supreme Court of India",
                    search_aliases=[case.citation, case.title],
                ),
            )
        )
    return disambiguate_chunk_ids(chunks)


def parse_pdf(path: Path) -> tuple[list[LegalChunk], int, int]:
    """The passages, the page count and the number of characters read."""
    with fitz.open(path) as doc:
        pages = [str(page.get_text("text")).replace("\ufffd", "'") for page in doc]
    return parse_pages(path.stem, pages), len(pages), sum(map(len, pages))
