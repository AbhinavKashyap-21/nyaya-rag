from __future__ import annotations

from app.ingestion.schemas import DocumentType, LegalStatus
from app.ingestion.statute_parser import StatuteParser


def test_statute_parser_splits_subsections_with_context() -> None:
    text = (
        "318. Cheating.—(1) Whoever, by deceiving any person, fraudulently or dishonestly "
        "induces the person so deceived to deliver any property.\n"
        "(2) Whoever cheats shall be punished with imprisonment for up to three years."
    )
    parser = StatuteParser(
        act_code="BNS_2023",
        year=2023,
        status=LegalStatus.ACTIVE,
        crosswalk={"BNS_2023_SEC_318_SUB_1": ["IPC_1860_SEC_415"]},
    )

    chunks = parser.parse_text(text)

    assert len(chunks) == 2
    assert chunks[0].chunk_id == "BNS_2023_SEC_318_SUB_1"
    assert chunks[1].chunk_id == "BNS_2023_SEC_318_SUB_2"
    assert "Cheating" in chunks[0].text
    assert chunks[0].metadata.doc_type == DocumentType.STATUTE
    assert chunks[0].metadata.status == LegalStatus.ACTIVE
    assert chunks[0].metadata.section_or_para == "318(1)"
    assert chunks[0].metadata.supersedes == ["IPC_1860_SEC_415"]
    assert chunks[0].metadata.superseded_by == []


def test_statute_parser_handles_wrapped_section_header() -> None:
    text = (
        "1.\nShort title and commencement.—(1) This Act may be called the Bharatiya Act.\n"
        "(2) It shall come into force on a date notified by the Central Government."
    )
    parser = StatuteParser(act_code="BNS_2023", year=2023)

    chunks = parser.parse_text(text)

    assert [chunk.chunk_id for chunk in chunks] == [
        "BNS_2023_SEC_1_SUB_1",
        "BNS_2023_SEC_1_SUB_2",
    ]
    assert chunks[0].metadata.parent_heading == "Short title and commencement"
    assert "This Act may be called" in chunks[0].text


def test_statute_parser_single_paragraph_without_subsections() -> None:
    text = "2. Definitions.—In this Sanhita, unless the context otherwise requires, act includes a series of acts."
    parser = StatuteParser(act_code="BNS_2023", year=2023, status=LegalStatus.ACTIVE)

    chunks = parser.parse_text(text)

    assert len(chunks) == 1
    assert chunks[0].chunk_id == "BNS_2023_SEC_2"
    assert chunks[0].metadata.section_or_para == "2"
    assert chunks[0].metadata.parent_heading == "Definitions"


def test_statute_parser_strips_arrangement_of_clauses_toc() -> None:
    text = "Arrangement of Clauses\n1. Short title........................1\n2. Definitions.......................2\n\nCHAPTER I\n1. Short title.—This Act may be called the Code."
    chunks = StatuteParser(act_code="BNS_2023", year=2023).parse_text(text)
    assert [c.chunk_id for c in chunks] == ["BNS_2023_SEC_1"]


def test_statute_parser_schedule_parts_have_stable_ids() -> None:
    text = "1. Short title.—This Act.\nSCHEDULE\nPART A.—Forms\nForm one\nPART B.—Repeals\nForm two"
    chunks = StatuteParser(act_code="BSA_2023", year=2023).parse_text(text)
    assert [c.chunk_id for c in chunks] == ["BSA_2023_SEC_1", "BSA_2023_SCHEDULE_PART_A", "BSA_2023_SCHEDULE_PART_B"]


def test_statute_parser_builtin_crosswalk_and_aliases() -> None:
    chunk = StatuteParser(act_code="BNS_2023", year=2023).parse_text("318. Cheating.—Whoever cheats.")[0]
    assert "IPC_1860_SEC_420" in chunk.metadata.supersedes
    assert "BNS 318" in chunk.metadata.search_aliases


def test_statute_parser_repealed_marks_suffix_and_superseded_by() -> None:
    text = (
        "41. When police may arrest without warrant.—(1) Any police officer may without an order "
        "from a Magistrate and without a warrant arrest any person."
    )
    parser = StatuteParser(
        act_code="CRPC_1973",
        year=1973,
        status=LegalStatus.REPEALED,
        crosswalk={"CRPC_1973_SEC_41_SUB_1_REPEALED": ["BNSS_2023_SEC_35_SUB_1"]},
    )

    chunks = parser.parse_text(text)

    assert len(chunks) == 1
    chunk = chunks[0]
    assert chunk.chunk_id == "CRPC_1973_SEC_41_SUB_1_REPEALED"
    assert chunk.metadata.status == LegalStatus.REPEALED
    assert chunk.metadata.superseded_by == ["BNSS_2023_SEC_35_SUB_1"]
    assert chunk.metadata.supersedes == []
