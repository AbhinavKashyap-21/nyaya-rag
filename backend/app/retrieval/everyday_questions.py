"""Matches a question to everyday questions written beforehand for each section.

The questions come from ``app.ingestion.write_everyday_questions``. They only help find a section:
they are never shown to a reader or passed to the model. Their vectors ship with the code, because
embedding thousands of questions at startup is too slow for a small server.
"""

from __future__ import annotations

import hashlib
import json
import logging
import re
import sqlite3
import threading
from collections.abc import Callable, Iterable
from pathlib import Path

import numpy as np

from app.retrieval.section_index import _STOPWORDS

logger = logging.getLogger(__name__)
QUESTIONS_PATH = Path(__file__).parent / "everyday_questions.json"
VECTORS_PATH = Path(__file__).parent / "everyday_questions.npz"
_SCALE = 127.0


def _flatten(questions: dict[str, list[str]]) -> tuple[list[str], list[str]]:
    sections = [section for section, lines in sorted(questions.items()) for _ in lines]
    return sections, [line for _, lines in sorted(questions.items()) for line in lines]


def _digest(texts: list[str]) -> str:
    return hashlib.sha256("\n".join(texts).encode()).hexdigest()


def save_vectors(embed: Callable[[list[str]], Iterable[np.ndarray]]) -> int:
    """Embeds every question and saves the vectors as 8-bit integers. Returns how many."""
    _, texts = _flatten(json.loads(QUESTIONS_PATH.read_text(encoding="utf-8")))
    vectors = np.array(list(embed(texts)), dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)
    # A unit vector's largest component is well under 1, so scale by the actual maximum.
    peak = float(np.abs(vectors).max())
    packed = np.round(vectors / peak * _SCALE).astype(np.int8)
    np.savez_compressed(VECTORS_PATH, digest=np.array(_digest(texts)), vectors=packed)
    return len(texts)


class EverydayQuestions:
    def __init__(self, questions: dict[str, list[str]], vectors: np.ndarray) -> None:
        self._sections, texts = _flatten(questions)
        if len(texts) != len(vectors):
            raise ValueError("There must be one vector for each question.")
        floats = vectors.astype(np.float32)
        self._vectors = floats / np.linalg.norm(floats, axis=1, keepdims=True)
        self._lock = threading.Lock()
        self._db = sqlite3.connect(":memory:", check_same_thread=False)
        self._db.execute("CREATE VIRTUAL TABLE q USING fts5(body, tokenize='porter unicode61')")
        self._db.executemany(
            "INSERT INTO q(rowid, body) VALUES (?, ?)", list(enumerate(texts, start=1))
        )

    @classmethod
    def load(cls) -> EverydayQuestions | None:
        """None when the files are missing or don't belong together; search works without them."""
        try:
            questions = json.loads(QUESTIONS_PATH.read_text(encoding="utf-8"))
            with np.load(VECTORS_PATH) as saved:
                if str(saved["digest"]) != _digest(_flatten(questions)[1]):
                    logger.warning("Everyday questions changed; rebuild their vectors.")
                    return None
                return cls(questions, saved["vectors"])
        except (OSError, ValueError, KeyError) as exc:
            logger.info("Searching without everyday questions: %s", exc)
            return None

    def _best_sections(self, order: Iterable[int], top_n: int) -> list[str]:
        found: dict[str, None] = {}
        for i in order:
            found.setdefault(self._sections[i])
            if len(found) >= top_n:
                break
        return list(found)

    def search_meaning(self, vector: np.ndarray, top_n: int) -> list[str]:
        if len(vector) != self._vectors.shape[1]:
            return []  # The saved vectors came from a different embedding model.
        return self._best_sections(map(int, np.argsort(-(self._vectors @ vector))), top_n)

    def closeness(self, vector: np.ndarray) -> dict[str, float]:
        """Each section's similarity to the question, by its best-matching everyday question."""
        if len(vector) != self._vectors.shape[1]:
            return {}
        best: dict[str, float] = {}
        for section, score in zip(self._sections, self._vectors @ vector, strict=True):
            best[section] = max(best.get(section, -1.0), float(score))
        return best

    def search_words(self, query: str, top_n: int) -> list[str]:
        words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in _STOPWORDS]
        if not words:
            return []
        match = " OR ".join(f'"{word}"' for word in dict.fromkeys(words))
        with self._lock:
            rows = self._db.execute(
                "SELECT rowid FROM q WHERE q MATCH ? ORDER BY bm25(q) LIMIT 400", (match,)
            ).fetchall()
        return self._best_sections((int(row[0]) - 1 for row in rows), top_n)
