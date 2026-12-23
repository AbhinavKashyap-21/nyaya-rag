"""Builds evals/accuracy_set.json from the question lists in evals/sources.

Questions are split four ways. ``tuning`` questions may be used to improve the search. The
``held_out`` ones (every third) and the ``fresh`` ones were scored on 2026-12-23 before anyone
tuned on them; since then they have guided which section comes first. ``final`` ones were written
before that work and scored once after it. Once a question has guided a change, its score says
little about questions nobody has asked yet, so write a new set for the next check.

    python -m evals.build_accuracy_set
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

from app.core.config import get_settings

_HERE = Path(__file__).parent
_SOURCES = {
    "ACC": _HERE / "sources" / "accuracy_questions.txt",
    "NEW": _HERE / "sources" / "fresh_questions.txt",
    "FIN": _HERE / "sources" / "final_questions.txt",
}
_TARGET = _HERE / "accuracy_set.json"
_FTS_DB = get_settings().nyaya_chroma_dir / "nyaya_rag_corpus_fts.db"
_ACTS = {"B": "BNS_2023", "N": "BNSS_2023", "E": "BSA_2023"}
_JUDGMENTS = {"J2020": "2020_INSC_453", "J2026": "2026_INSC_668", "J1996": "1996_SCR_284", "J1973": "1973_SCR_1"}


def expected_ids(code: str) -> list[str]:
    """``B303/B304`` means either section; ``J2020:59,72`` means either paragraph."""
    if code == "X":
        return []
    if code.startswith("J"):
        case, _, paras = code.partition(":")
        unit = "PAGE" if "SCR" in _JUDGMENTS[case] else "PARA"
        return ["|".join(f"{_JUDGMENTS[case]}_{unit}_{p}*" if unit == "PAGE" else f"{_JUDGMENTS[case]}_{unit}_{p}" for p in paras.split(","))]
    return ["|".join(f"{_ACTS[part[0]]}_SEC_{part[1:]}*" for part in code.split("/"))]


def category_of(code: str, question: str) -> str:
    if code == "X":
        return "abstention"
    if code.startswith("J"):
        return "judgment"
    return "temporal_transition" if question.startswith("=") else "single_statute"


def build() -> list[dict[str, object]]:
    cases: list[dict[str, object]] = []
    for prefix, source in _SOURCES.items():
        lines = [
            line
            for line in source.read_text(encoding="utf-8").splitlines()
            if line.strip() and not line.startswith("#")
        ]
        for number, line in enumerate(lines, start=1):
            code, _, question = line.partition("|")
            cases.append(
                {
                    "eval_id": f"{prefix}_{number:03d}",
                    "category": category_of(code, question),
                    "query": question.lstrip("="),
                    "expected_chunk_ids": expected_ids(code),
                    "forbidden_chunk_ids": [],
                    "should_abstain": code == "X",
                    "expected_answer_points": [],
                    "notes": "final"
                    if prefix == "FIN"
                    else "fresh"
                    if prefix == "NEW"
                    else "held_out"
                    if number % 3 == 0
                    else "tuning",
                }
            )
    return cases


def check_against_library(cases: list[dict[str, object]]) -> list[str]:
    with sqlite3.connect(f"file:{_FTS_DB.as_posix()}?mode=ro", uri=True) as conn:
        ids = {str(row[0]) for row in conn.execute("SELECT chunk_id FROM fts_chunks")}
    problems: list[str] = []
    for case in cases:
        for group in case["expected_chunk_ids"]:  # type: ignore[attr-defined]
            for alt in str(group).split("|"):
                stem = alt.removesuffix("*")
                if stem not in ids and not any(i.startswith(f"{stem}_") for i in ids):
                    problems.append(f"{case['eval_id']}: {alt} is not in the library")
    return problems


if __name__ == "__main__":
    built = build()
    issues = check_against_library(built)
    if issues:
        raise SystemExit("\n".join(issues))
    _TARGET.write_text(json.dumps(built, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"Wrote {len(built)} questions to {_TARGET.name}")
