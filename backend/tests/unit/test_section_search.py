from __future__ import annotations

import sys
from collections.abc import Iterable
from pathlib import Path

import numpy as np

from app.retrieval.legal_terms import expand_query
from app.retrieval.section_index import SectionIndex, fuse_by_section, section_of

sys.path.insert(0, str(Path(__file__).parents[3]))
from evals.run_evals import matches_expected  # noqa: E402

CHUNKS = [
    ("BNS_2023_SEC_303_SUB_1", "Theft", "[BNS | 303] Whoever takes movable property dishonestly"),
    ("BNS_2023_SEC_303_SUB_2", "Theft", "[BNS | 303] Punished with imprisonment"),
    ("BNS_2023_SEC_318_SUB_1", "Cheating", "[BNS | 318] Whoever deceives any person"),
]


def _embed(texts: list[str]) -> Iterable[np.ndarray]:
    for text in texts:
        yield np.array([float("heft" in text), float("heat" in text), 0.1], dtype=np.float32)


def test_word_search_stems_and_respects_the_allowed_ids(tmp_path: Path) -> None:
    index = SectionIndex(CHUNKS, _embed, tmp_path / "titles.npz")
    assert index.search_words("someone deceived me", None, 5)[0] == "BNS_2023_SEC_318_SUB_1"
    assert index.search_words("someone deceived me", {"BNS_2023_SEC_303_SUB_1"}, 5) == []
    assert index.search_words("what is the", None, 5) == []


def test_title_vectors_are_reused_from_disk(tmp_path: Path) -> None:
    cache = tmp_path / "titles.npz"
    SectionIndex(CHUNKS, _embed, cache)

    def fail(_: list[str]) -> Iterable[np.ndarray]:
        raise AssertionError("titles were embedded again")

    index = SectionIndex(CHUNKS, fail, cache)
    query = np.array([1.0, 0.0, 0.1], dtype=np.float32)
    assert section_of(index.search_titles(query, None, 1)[0]) == "BNS_2023_SEC_303"


def test_different_subsections_vote_for_the_same_section() -> None:
    fused = fuse_by_section(
        [
            (["BNS_2023_SEC_303_SUB_1", "BNS_2023_SEC_318_SUB_1"], 1.0),
            (["BNS_2023_SEC_303_SUB_2", "BNS_2023_SEC_318_SUB_2"], 1.0),
        ]
    )
    assert [section_of(cid) for cid, _ in fused] == ["BNS_2023_SEC_303", "BNS_2023_SEC_318"]


def test_repealed_and_current_sections_stay_apart() -> None:
    assert section_of("IPC_1860_SEC_378_REPEALED") != section_of("IPC_1860_SEC_378")
    assert section_of("2020_INSC_453_PARA_7") == "2020_INSC_453_PARA_7"


def test_everyday_words_gain_statutory_ones() -> None:
    assert expand_query("hello there") == ""
    assert expand_query("my husband beats me for dowry") != ""
    assert expand_query("recording of FIRs") == expand_query("recording of an FIR") != ""


def test_wildcard_expectations_match_any_subsection_only() -> None:
    assert matches_expected("BNS_2023_SEC_303*", "BNS_2023_SEC_303_SUB_2")
    assert not matches_expected("BNS_2023_SEC_30*", "BNS_2023_SEC_303_SUB_2")
