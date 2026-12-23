from __future__ import annotations

import json
from collections.abc import Iterable
from pathlib import Path

import numpy as np
import pytest

from app.ingestion import write_everyday_questions as writer
from app.retrieval import everyday_questions
from app.retrieval.everyday_questions import EverydayQuestions, save_vectors

QUESTIONS = {
    "BNS_2023_SEC_303": ["someone stole my phone", "my bike was stolen"],
    "BNS_2023_SEC_318": ["a seller tricked me", "fake website took my money"],
}


def _embed(texts: list[str]) -> Iterable[np.ndarray]:
    for text in texts:
        yield np.array([float("st" in text), float("me" in text.split()), 0.1], np.float32)


@pytest.fixture
def saved(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "questions.json"
    path.write_text(json.dumps(QUESTIONS), encoding="utf-8")
    monkeypatch.setattr(everyday_questions, "QUESTIONS_PATH", path)
    monkeypatch.setattr(everyday_questions, "VECTORS_PATH", tmp_path / "questions.npz")
    return path


def test_finds_the_section_by_words_and_by_meaning(saved: Path) -> None:
    assert save_vectors(_embed) == 4
    questions = EverydayQuestions.load()
    assert questions is not None
    assert questions.search_words("who stole it", 5) == ["BNS_2023_SEC_303"]
    assert questions.search_words("what is the", 5) == []
    nearest = questions.search_meaning(np.array([0.0, 1.0, 0.1], np.float32), 1)
    assert nearest == ["BNS_2023_SEC_318"]
    assert questions.search_meaning(np.ones(8, np.float32), 1) == []


def test_is_skipped_when_files_are_missing_or_out_of_step(saved: Path) -> None:
    assert EverydayQuestions.load() is None
    save_vectors(_embed)
    saved.write_text(json.dumps({"BNS_2023_SEC_303": ["changed"]}), encoding="utf-8")
    assert EverydayQuestions.load() is None


def test_writer_resumes_and_unloads_the_model_after_each_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    output = tmp_path / "questions.json"
    output.write_text(json.dumps({"S0": ["kept"]}), encoding="utf-8")
    sections = {f"S{i}": ("Title", "Text") for i in range(6)}
    asked: list[str] = []
    unloaded: list[int] = []

    def ask(base_url: str, model: str, title: str, text: str) -> list[str]:
        asked.append(title)
        return ["a new question"]

    monkeypatch.setattr(writer, "OUTPUT", output)
    monkeypatch.setattr(writer, "_BATCH_SECTIONS", 2)
    monkeypatch.setattr(writer, "ask_model", ask)
    monkeypatch.setattr(writer, "unload_model", lambda *_: unloaded.append(len(asked)))
    monkeypatch.setattr(
        writer, "in_own_process", lambda work: sections if work is writer.read_sections else 0
    )
    writer.main()

    done = json.loads(output.read_text(encoding="utf-8"))
    assert done["S0"] == ["kept"] and len(done) == 6
    assert unloaded == [2, 4, 5]


def test_closeness_scores_each_section_by_its_best_question(saved: Path) -> None:
    save_vectors(_embed)
    questions = EverydayQuestions.load()
    assert questions is not None
    vector = next(iter(_embed(["someone stole my phone"])))
    scores = questions.closeness(vector / np.linalg.norm(vector))
    assert set(scores) == set(QUESTIONS)
    assert scores["BNS_2023_SEC_303"] == pytest.approx(1.0, abs=0.02)
    assert scores["BNS_2023_SEC_303"] > scores["BNS_2023_SEC_318"]
    assert questions.closeness(np.ones(5, np.float32)) == {}
