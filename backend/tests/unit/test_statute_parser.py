from __future__ import annotations

from pathlib import Path

import fitz

from app.ingestion.crosswalk import CROSSWALK_JSON_PATH, load_crosswalk_rows
from app.ingestion.schemas import DocumentType, LegalStatus
from app.ingestion.statute_parser import (
    CORE_CRIMINAL_CROSSWALK,
    StatuteParser,
    find_missing_sections,
)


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
    assert "IPC_1860_SEC_420_REPEALED" in chunk.metadata.supersedes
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


def _write_pdf(path: Path, lines: list[list[tuple[str, str, float]]]) -> Path:
    """Draws each line as (font, text, size) runs; "hebo" is Helvetica Bold."""
    doc = fitz.open()
    page = doc.new_page()
    for row, runs in enumerate(lines):
        x = 60.0
        for font, text, size in runs:
            page.insert_text((x, 60 + row * 16), text, fontname=font, fontsize=size)
            x += fitz.get_text_length(text, fontname=font, fontsize=size)
    doc.save(path)
    doc.close()
    return path


def _bold(text: str) -> tuple[str, str, float]:
    return ("hebo", text, 11)


def _plain(text: str) -> tuple[str, str, float]:
    return ("helv", text, 11)


def test_marginal_titles_go_to_their_own_section(tmp_path: Path) -> None:
    pdf = _write_pdf(
        tmp_path / "BNS_2023.pdf",
        [
            [_bold("Criminal conspiracy.")],
            [_bold("61."), _plain(" (1) When two or more persons agree to do an illegal act.")],
            [_plain("(2) Whoever is a party to a criminal conspiracy under sub-section")],
            [_plain("(1) shall be punished with fine.")],
            [_bold("Punishment for attempting to commit offences punishable")],
            [_bold("with imprisonment for life.")],
            [_bold("62."), _plain(" Whoever attempts to commit an offence shall be punished.")],
            [_bold("Voluntarily causing hurt.")],
            [_bold("115."), _plain("(1) Whoever does any act with the intention of causing hurt.")],
        ],
    )
    chunks = {c.chunk_id: c for c in StatuteParser("BNS_2023", 2023).parse_pdf(pdf)}

    assert set(chunks) == {
        "BNS_2023_SEC_61_SUB_1",
        "BNS_2023_SEC_61_SUB_2",
        "BNS_2023_SEC_62",
        "BNS_2023_SEC_115_SUB_1",
    }
    assert chunks["BNS_2023_SEC_61_SUB_2"].text.endswith("(1) shall be punished with fine.")
    assert chunks["BNS_2023_SEC_62"].metadata.parent_heading == (
        "Punishment for attempting to commit offences punishable with imprisonment for life"
    )


def test_wrapped_inline_titles_and_footnotes(tmp_path: Path) -> None:
    pdf = _write_pdf(
        tmp_path / "IPC_1860.pdf",
        [
            [_bold("148. Rioting, armed with deadly weapon"), _plain(".—Whoever is guilty of rioting.")],
            [_bold("149. Every member of unlawful assembly guilty of offence committed in")],
            [_bold("prosecution of common object"), _plain(".—If an offence is committed.")],
            [("helv", "2", 7), _plain("["), _bold("304A. Causing death by negligence"), _plain(".—Whoever")],
            [_plain("causes the death of any person by any rash act.]")],
            [_bold("354-I. Hyphenated section number"), _plain(".—Whoever fails.")],
            [("helv", "1. Subs. by Act 26 of 1955, s. 117.", 9)],
            [("helv", "2. Ins. by Act 27 of 1870, s. 12.", 9)],
        ],
    )
    chunks = StatuteParser("IPC_1860", 1860, status=LegalStatus.REPEALED).parse_pdf(pdf)

    assert [c.metadata.section_or_para for c in chunks] == ["148", "149", "304A", "354I"]
    assert chunks[1].metadata.parent_heading == (
        "Every member of unlawful assembly guilty of offence committed in "
        "prosecution of common object"
    )
    assert chunks[2].text.endswith("by any rash act.]")
    assert "Subs. by" not in " ".join(c.text for c in chunks)


def test_crosswalk_maps_operative_subsections() -> None:
    assert CORE_CRIMINAL_CROSSWALK["IPC_1860_SEC_120B_REPEALED"] == ["BNS_2023_SEC_61_SUB_2"]
    assert CORE_CRIMINAL_CROSSWALK["IPC_1860_SEC_420_REPEALED"] == ["BNS_2023_SEC_318_SUB_4"]
    assert CORE_CRIMINAL_CROSSWALK["BNS_2023_SEC_318_SUB_1"] == ["IPC_1860_SEC_415_REPEALED"]
    assert CORE_CRIMINAL_CROSSWALK["CRPC_1973_SEC_41A_REPEALED"] == ["BNSS_2023_SEC_35_SUB_3"]
    dropped = {(r.legacy_act, r.legacy_section) for r in load_crosswalk_rows() if r.current_section is None}
    assert {("IPC_1860", "377"), ("IPC_1860", "497"), ("IPC_1860", "124A")} <= dropped


def test_find_missing_sections_reports_gaps() -> None:
    chunks = StatuteParser("BSA_2023", 2023).parse_text(
        "1. Short title.—This Act.\n2. Definitions.—In this Act.\n4. Relevancy.—Facts."
    )
    missing = find_missing_sections("BSA_2023", chunks)
    assert missing[:2] == [3, 5]
    assert missing[-1] == 170


def test_new_subsections_do_not_inherit_a_siblings_mapping() -> None:
    chunks = {
        c.chunk_id: c.metadata.supersedes
        for c in StatuteParser("BNS_2023", 2023).parse_text(
            "103. Punishment for murder.—(1) Whoever commits murder shall be punished with death.\n"
            "(2) When a group of five or more persons commits murder, each member shall be punished."
        )
    }
    assert chunks["BNS_2023_SEC_103_SUB_1"] == ["IPC_1860_SEC_302_REPEALED"]
    assert chunks["BNS_2023_SEC_103_SUB_2"] == []


def test_frontend_bundles_the_same_crosswalk() -> None:
    bundled = Path(__file__).parents[3] / "frontend" / "src" / "lib" / "crosswalkData.json"
    assert bundled.read_text(encoding="utf-8") == CROSSWALK_JSON_PATH.read_text(encoding="utf-8")


def test_brackets_in_titles_do_not_break_the_header() -> None:
    (chunk,) = StatuteParser("IEA_1872", 1872, status=LegalStatus.REPEALED).parse_text(
        "85. Presumption as to [electronic signatures].—The Court shall presume."
    )
    assert chunk.metadata.parent_heading == "Presumption as to electronic signatures"
    assert chunk.text.partition("] ")[2] == "The Court shall presume."
