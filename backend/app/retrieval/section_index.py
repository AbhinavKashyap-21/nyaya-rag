"""An in-memory companion to the vector and keyword indexes, built from the same chunks.

It adds two signals they lack: stemmed keyword search that weighs section titles heavily, and
similarity between the question and the section title alone. Titles are short, so embedding all of
them takes seconds, and the vectors are kept on disk beside the index.
"""

from __future__ import annotations

import hashlib
import logging
import re
import sqlite3
import threading
from collections.abc import Callable, Iterable
from pathlib import Path

import numpy as np

logger = logging.getLogger(__name__)

_STOPWORDS_TEXT = (
    "a an the is are was were be been of to in on at by for from with and or not no it its this that "
    "these those what which who whom whose when where how why can could may might shall should will "
    "would must do does did has have had i my me he she his her him they them their we you your if as "
    "any some than then there under about into out up without someone something whether after before "
    "during else so section sec act law"
)
_STOPWORDS = frozenset(_STOPWORDS_TEXT.split())
_TITLE_WEIGHT = 4
_UNIT_RE = re.compile(r"[A-Z0-9]+_\d{4}_SEC_\d+[A-Z]*")

Embed = Callable[[list[str]], Iterable[np.ndarray]]


def section_of(chunk_id: str) -> str:
    """The section a chunk belongs to. A judgment paragraph stands alone."""
    match = _UNIT_RE.match(chunk_id)
    if match is None:
        return chunk_id
    return f"{match.group(0)}_REPEALED" if chunk_id.endswith("_REPEALED") else match.group(0)


def chunk_body(text: str) -> str:
    """The provision's own words, without the ``[Act | Section | Title]`` header."""
    return text.partition("] ")[2] or text


class SectionIndex:
    def __init__(
        self,
        chunks: Iterable[tuple[str, str, str]],
        embed: Embed,
        cache_path: Path | None = None,
    ) -> None:
        """``chunks`` holds (chunk_id, title, text)."""
        self._lock = threading.Lock()
        self._ids: list[str] = []
        titles: list[str] = []
        # An empty name is a temporary file that SQLite deletes on close; it keeps memory low.
        self._db = sqlite3.connect("", check_same_thread=False)
        self._db.execute(
            "CREATE VIRTUAL TABLE sections USING fts5("
            "chunk_id UNINDEXED, title, body, tokenize='porter unicode61')"
        )
        for cid, title, text in chunks:
            self._ids.append(cid)
            titles.append(title)
            self._db.execute(
                "INSERT INTO sections VALUES (?, ?, ?)",
                (cid, f"{title} {cid.replace('_', ' ')}", chunk_body(text)),
            )
        self._db.commit()
        self._openings: dict[str, str] = {}
        for chunk_id in sorted(self._ids, key=lambda cid: (len(cid), cid)):
            self._openings.setdefault(section_of(chunk_id), chunk_id)
        self._titles = self._load_title_vectors(titles, embed, cache_path)

    @staticmethod
    def _load_title_vectors(titles: list[str], embed: Embed, cache_path: Path | None) -> np.ndarray:
        unique = sorted(set(titles))
        digest = hashlib.sha256("\n".join(unique).encode()).hexdigest()
        vectors: np.ndarray | None = None
        if cache_path is not None and cache_path.exists():
            try:
                with np.load(cache_path) as saved:
                    if str(saved["digest"]) == digest:
                        vectors = saved["vectors"]
            except (OSError, ValueError, KeyError):
                logger.warning("Ignoring an unreadable title cache at %s", cache_path)
        if vectors is None:
            vectors = np.array(list(embed(unique)), dtype=np.float32).reshape(len(unique), -1)
            norms = np.linalg.norm(vectors, axis=1, keepdims=True)
            vectors = vectors / np.where(norms == 0, 1.0, norms)
            if cache_path is not None:
                try:
                    np.savez(cache_path, digest=np.array(digest), vectors=vectors)
                except OSError:
                    logger.warning("Could not save the title cache to %s", cache_path)
        row = {title: i for i, title in enumerate(unique)}
        order = np.array([row[title] for title in titles], dtype=np.intp)
        blank = np.array([not title.strip() for title in titles])
        by_chunk: np.ndarray = vectors[order]
        by_chunk[blank] = 0.0
        return by_chunk

    def first_passages(self, sections: list[str], allowed: set[str] | None) -> list[str]:
        """The opening passage of each section, skipping sections that aren't allowed."""
        found = (self._openings.get(section) for section in sections)
        return [cid for cid in found if cid is not None and (allowed is None or cid in allowed)]

    def search_words(self, query: str, allowed: set[str] | None, top_n: int) -> list[str]:
        words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in _STOPWORDS]
        if not words:
            return []
        match = " OR ".join(f'"{word}"' for word in dict.fromkeys(words))
        with self._lock:
            rows = self._db.execute(
                "SELECT chunk_id FROM sections WHERE sections MATCH ? "
                f"ORDER BY bm25(sections, 0, {_TITLE_WEIGHT}, 1)",
                (match,),
            ).fetchall()
        found = (str(row[0]) for row in rows)
        return [cid for cid in found if allowed is None or cid in allowed][:top_n]

    def title_closeness(self, vector: np.ndarray) -> dict[str, float]:
        """Each section's similarity to the question by title alone. Untitled passages are absent."""
        if not self._ids:
            return {}
        scores = self._titles @ (vector / (float(np.linalg.norm(vector)) or 1.0))
        titled = self._titles.any(axis=1)
        found: dict[str, float] = {}
        for i in np.flatnonzero(titled):
            section = section_of(self._ids[int(i)])
            found[section] = max(found.get(section, -1.0), float(scores[i]))
        return found

    def search_titles(self, vector: np.ndarray, allowed: set[str] | None, top_n: int) -> list[str]:
        if not self._ids:
            return []
        scores = self._titles @ (vector / (float(np.linalg.norm(vector)) or 1.0))
        found: list[str] = []
        for i in np.argsort(-scores, kind="stable"):
            if scores[i] <= 0 or len(found) >= top_n:
                break
            cid = self._ids[int(i)]
            if allowed is None or cid in allowed:
                found.append(cid)
        return found


def fuse_by_section(
    rankings: list[tuple[list[str], float]],
    k: int = 5,
    section_only: tuple[tuple[list[str], float], ...] = (),
) -> list[tuple[str, float]]:
    """Reciprocal rank fusion where every passage of a section votes for that section.

    Returns one passage per section, the one the rankings liked best, with the section's score.
    Without this, two searches that find different subsections of the right section cancel out.
    Rankings in ``section_only`` know the section but not the passage, so they barely sway which
    passage is returned.
    """
    totals: dict[str, float] = {}
    passages: dict[str, dict[str, float]] = {}
    ballots = [(*r, 1.0) for r in rankings] + [(*r, 0.01) for r in section_only]
    for ranking, weight, passage_share in ballots:
        seen: set[str] = set()
        for chunk_id in ranking:
            section = section_of(chunk_id)
            if section in seen:
                continue
            seen.add(section)
            vote = weight / (k + len(seen))
            totals[section] = totals.get(section, 0.0) + vote
            votes = passages.setdefault(section, {})
            votes[chunk_id] = votes.get(chunk_id, 0.0) + vote * passage_share
    ordered = sorted(totals, key=lambda s: totals[s], reverse=True)
    return [(max(passages[s], key=lambda c: passages[s][c]), totals[s]) for s in ordered]
