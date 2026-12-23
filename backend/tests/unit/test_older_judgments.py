from __future__ import annotations

import pytest

from app.agents.quoted_law import quote_the_law
from app.agents.tools import _SPECIFIC_WORD_RE, LegalResearchToolset
from app.agents.workflow import _HISTORICAL_QUERY_RE
from app.ingestion import older_judgments
from app.ingestion.older_judgments import (
    ONLY_WHEN_NAMED,
    OlderJudgment,
    display_citation,
    key_from_citation,
    parse_pages,
)
from app.retrieval.hybrid_search import HybridLegalRetriever, SearchFilters, with_old_sections

PAGES = [
    "http://JUDIS.NIC.IN\nSUPREME COURT OF INDIA\nPage 1 of 2\nDecided today.\nA. First, J.\n"
    "Parliament may amend anything. It has no limit.\n",
    "Page 2 of 2\nSo I would allow it.\nB. Second, J.\nI disagree. The basic structure stays.\n",
]


@pytest.fixture(autouse=True)
def _case(monkeypatch: pytest.MonkeyPatch) -> None:
    case = OlderJudgment("A v. B", "(1973) 4 SCC 225", 1973, ("A. First, J.", "B. Second, J."))
    monkeypatch.setitem(older_judgments.OLDER_JUDGMENTS, "1973_SCR_1", case)


def test_a_passage_never_mixes_two_judges_and_keeps_its_page() -> None:
    chunks = parse_pages("1973_SCR_1", PAGES)
    assert [c.metadata.section_or_para for c in chunks] == [
        "page 1",
        "page 1, A. First, J.",
        "page 2, B. Second, J.",
    ]
    assert "So I would allow it." in chunks[1].text
    assert "disagree" not in chunks[1].text
    assert "JUDIS" not in " ".join(c.text for c in chunks)
    titles = [s.title for s in quote_the_law("what was held", chunks)]
    assert titles[-1] == "A v. B (B. Second, J.)"


def test_a_missing_opinion_heading_stops_the_build() -> None:
    with pytest.raises(ValueError, match="B. Second"):
        parse_pages("1973_SCR_1", PAGES[:1])


def test_known_citations_convert_both_ways() -> None:
    assert display_citation("1996_SCR_284") == "(1997) 1 SCC 416"
    assert key_from_citation("(1997) 1 SCC 416") == "1996_SCR_284"
    assert key_from_citation("2020 INSC 453") == "2020_INSC_453"


@pytest.mark.parametrize(
    ("question", "named"),
    [
        ("What are the DK Basu guidelines?", True),
        ("can police in west bengal arrest me", False),
        ("State of West Bengal v. Someone Else", False),
    ],
)
def test_a_state_name_alone_does_not_name_a_case(question: str, named: bool) -> None:
    title = "D.K. Basu v. State of West Bengal"
    assert LegalResearchToolset._names_a_party(title, question.lower()) is named


def test_a_constitutional_case_is_searched_only_when_named() -> None:
    build = HybridLegalRetriever._build_where_filter
    retriever = HybridLegalRetriever.__new__(HybridLegalRetriever)
    retriever._active_corpus_version = None
    assert "$nin" in str(build(retriever, SearchFilters(leave_out=ONLY_WHEN_NAMED)))
    named = SearchFilters(leave_out=ONLY_WHEN_NAMED, citations=("1973_SCR_1",))
    assert "$nin" not in str(build(retriever, named))


@pytest.mark.parametrize(
    ("question", "specific"),
    [
        ("What did the Supreme Court hold in  ?", False),
        ("Explain the   guidelines", False),
        ("What did   say about the Preamble?", True),
        ("Which officer signs the arrest memo under  ?", True),
    ],
)
def test_a_bare_question_about_a_case_is_told_from_a_specific_one(
    question: str, specific: bool
) -> None:
    assert (_SPECIFIC_WORD_RE.search(question) is not None) is specific


def test_everyday_questions_also_lead_to_the_old_section() -> None:
    found = with_old_sections(["BNSS_2023_SEC_173"])
    assert found[0] == "BNSS_2023_SEC_173"
    assert "CRPC_1973_SEC_154_REPEALED" in found


@pytest.mark.parametrize(
    ("question", "old_law"),
    [
        ("What was IPC 376DA?", True),
        ("What was the punishment for murder under the IPC?", True),
        ("Which legacy CrPC section governed FIRs before 1 July 2024?", True),
        ("What did Section 154 CrPC say?", True),
        ("What replaced Section 41 CrPC?", False),
        ("What is IPC 302 now?", False),
        ("My old neighbour hit me", False),
    ],
)
def test_questions_about_the_old_law_are_recognised(question: str, old_law: bool) -> None:
    assert (_HISTORICAL_QUERY_RE.search(question) is not None) is old_law
