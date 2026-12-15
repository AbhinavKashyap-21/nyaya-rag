from __future__ import annotations

from app.ingestion.judgment_parser import JudgmentParser
from app.ingestion.schemas import DocumentType, LegalStatus


def test_judgment_parser_extracts_bracketed_and_numbered_paragraphs() -> None:
    text = (
        "[73] The certificate required under Section 65B(4) is a condition precedent to the "
        "admissibility of secondary electronic evidence where the original device is not produced.\n"
        "74. Where the original electronic record is produced by the owner stepping into the "
        "witness box, no certificate under Section 65B(4) is necessary."
    )
    parser = JudgmentParser(
        neutral_citation="2020 INSC 453",
        case_title="Arjun Panditrao Khotkar v. Kailash Kushanrao Gorantyal",
        year=2020,
    )

    chunks = parser.parse_text(text)

    assert len(chunks) == 2
    assert chunks[0].chunk_id == "2020_INSC_453_PARA_73"
    assert chunks[1].chunk_id == "2020_INSC_453_PARA_74"
    assert chunks[0].metadata.doc_type == DocumentType.JUDGMENT
    assert chunks[0].metadata.status == LegalStatus.ACTIVE
    assert chunks[0].metadata.act_or_citation == "2020_INSC_453"
    assert chunks[0].metadata.section_or_para == "73"
    assert chunks[0].metadata.court == "Supreme Court of India"
    assert "Arjun Panditrao Khotkar" in chunks[0].text


def test_judgment_parser_skips_short_false_positive_lines() -> None:
    text = (
        "1. Short item.\n"
        "2. This is a sufficiently long judicial paragraph explaining the statutory requirement "
        "for electronic evidence certification in criminal trials."
    )
    parser = JudgmentParser(
        neutral_citation="2020 INSC 453",
        case_title="Sample Case",
        year=2020,
    )

    chunks = parser.parse_text(text)

    assert len(chunks) == 1
    assert chunks[0].chunk_id == "2020_INSC_453_PARA_2"
