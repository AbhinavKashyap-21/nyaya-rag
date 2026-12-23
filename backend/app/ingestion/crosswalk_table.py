"""Reads the "Corresponding Section Table" printed at the front of the 2023 criminal codes.

Each row pairs a provision of the new code (left) with the repealed one it replaces (right).
Rows are bounded by printed rules, and one row can pair several subsections, which line up by
height. ``python -m app.ingestion.build_crosswalk`` turns these pairs into the bundled JSON.
"""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

import fitz  # PyMuPDF

_TABLE_TITLE_RE = re.compile(r"corresponding\s+section\s+table", re.I)
_LABEL = r"\d{1,3}(?:\s?-\s?I\b|[A-Z]{1,2}\b)?"
_LEFT_RE = re.compile(rf"^(?P<sec>{_LABEL})(?P<sub>\s*\(\d+\))?(?P<tail>[\s.,(]|$)")
_RIGHT_RE = re.compile(rf"^(?P<sec>{_LABEL})(?P<sub>\s*\(\d+\))?\s*(?P<tail>[.\-(]|$|\s[A-Z“\"])")
_TABLE_END_RE = re.compile(r"^\s*Chapters\s+and\s+Sections\s*$|may\s+be\s+called\s+the", re.I | re.M)
_NEW_RE = re.compile(r"^New\s+(?:Sub-?\s*)?Section", re.I)


@dataclass(slots=True)
class CrosswalkPair:
    legacy_section: str
    legacy_title: str
    current_section: str | None
    current_title: str


@dataclass(slots=True)
class _Entry:
    section: str | None
    sub: str | None
    top: float
    bottom: float
    words: list[str] = field(default_factory=list)

    @property
    def title(self) -> str:
        text = re.sub(r"\s+", " ", " ".join(self.words)).strip()
        text = re.sub(rf"^{_LABEL}(?:\s*\(\w+\))*\s*[.\-]*\s*", "", text)
        return text.strip(" .")

    @property
    def label(self) -> str:
        return f"{self.section}({self.sub})" if self.sub else str(self.section)


def _rules(page: fitz.Page) -> list[fitz.Rect]:
    return [d["rect"] for d in page.get_drawings() if d["rect"].height < 3 and d["rect"].width > 3]


def _row_edges(page: fitz.Page) -> list[float]:
    """Heights of the horizontal rules that separate table rows, plus the page's own edges.

    Some pages draw a rule as many short dashes, so rules count by their combined width.
    """
    coverage: dict[int, float] = {}
    for rect in _rules(page):
        coverage[round(rect.y0)] = coverage.get(round(rect.y0), 0.0) + rect.width
    merged: list[float] = [0.0]
    for height in sorted(coverage):
        near = sum(w for y, w in coverage.items() if abs(y - height) <= 1)
        if near > page.rect.width * 0.6 and height - merged[-1] > 4:
            merged.append(float(height))
    merged.append(float(page.rect.height))
    return merged


def _column_split(page: fitz.Page) -> float | None:
    starts = [
        r.x0 for r in _rules(page) if r.width > 100 and r.x0 > page.rect.width * 0.35
    ]
    return min(starts) if starts else None


def _entries(
    lines: list[tuple[float, float, str]], pattern: re.Pattern[str], is_left: bool
) -> list[_Entry]:
    entries: list[_Entry] = []
    for top, bottom, text in lines:
        # "35(3), 35(4)" on one line is two provisions.
        for piece in re.split(r",\s*(?=\d+\()", text) if is_left else [text]:
            match = pattern.match(piece)
            is_marker = _NEW_RE.match(piece) is not None or piece.strip().lower() == "deleted"
            if match is not None or is_marker:
                section = None
                sub = None
                if match is not None and not is_marker:
                    section = re.sub(r"\s", "", match.group("sec"))
                    sub = re.sub(r"[()\s]", "", match.group("sub") or "") or None
                entries.append(_Entry(section, sub, top, bottom, [piece]))
            elif entries:
                entries[-1].words.append(piece)
                entries[-1].bottom = bottom
    return entries


def _distance(a: _Entry, b: _Entry) -> float:
    return max(0.0, a.top - b.bottom, b.top - a.bottom)


def _pair_row(left: list[_Entry], right: list[_Entry]) -> Iterator[CrosswalkPair]:
    for legacy in right:
        if legacy.section is None:
            continue
        # A subsection beats the section heading above it when both touch the same height.
        target = min(left, key=lambda e: (round(_distance(e, legacy) / 4), e.sub is None, e.top))
        # "46(1)" beneath a paired "46." restates it; the heading already carries the mapping.
        heading = next((e for e in right if e.section == legacy.section and e.sub is None), None)
        if legacy.sub is not None and heading is not None:
            continue
        current_title = next(
            (e.title for e in left if e.section == target.section and e.title), target.title
        )
        yield CrosswalkPair(
            legacy_section=legacy.label if legacy.sub else str(legacy.section),
            legacy_title=legacy.title,
            current_section=target.label if target.section is not None else None,
            current_title=current_title,
        )


def read_crosswalk_table(pdf_path: Path) -> list[CrosswalkPair]:
    """Returns every legacy-to-current pair printed in the PDF's comparison table."""
    pairs: list[CrosswalkPair] = []
    started = False
    carried: list[_Entry] = []
    split: float | None = None
    with fitz.open(pdf_path) as doc:
        for number, page in enumerate(doc):
            if number > 0 and _TABLE_TITLE_RE.search(page.get_text()):
                started = True
            if not started:
                continue
            edges = _row_edges(page)
            split = _column_split(page) or split
            if _TABLE_END_RE.search(page.get_text()) or split is None:
                break
            columns: tuple[dict[int, list[tuple[float, float, str]]], ...] = ({}, {})
            grouped: dict[tuple[int, int], list[tuple[float, float, str]]] = {}
            for x0, y0, _x1, y1, word, *_ in page.get_text("words"):
                side = 0 if x0 < split - 2 else 1
                grouped.setdefault((side, round(y0)), []).append((x0, y1, word))
            for (side, top), words in sorted(grouped.items()):
                words.sort()
                middle = (top + words[0][1]) / 2
                row = sum(1 for edge in edges if edge <= middle)
                if row < len(edges):
                    text = " ".join(w[2] for w in words)
                    columns[side].setdefault(row, []).append((float(top), words[0][1], text))
            first_row = min((r for r in (*columns[0], *columns[1])), default=1)
            for row in range(1, len(edges)):
                left = _entries(columns[0].get(row, []), _LEFT_RE, is_left=True)
                right = _entries(columns[1].get(row, []), _RIGHT_RE, is_left=False)
                if not left and not columns[0].get(row) and row <= first_row + 1:
                    left = carried  # the row continues from the previous page
                if left:
                    carried = left
                    pairs.extend(_pair_row(left, right))
    return pairs
