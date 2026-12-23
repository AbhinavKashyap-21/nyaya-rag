"""The IPC/CrPC/Evidence Act to BNS/BNSS/BSA crosswalk, loaded from the bundled JSON."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

CROSSWALK_JSON_PATH = Path(__file__).with_name("statutory_crosswalk.json")


@dataclass(frozen=True, slots=True)
class CrosswalkRow:
    """One legacy provision and the provision that replaced it (None if it was dropped)."""

    legacy_act: str
    legacy_section: str
    title: str
    current_act: str
    current_section: str | None

    @property
    def legacy_id(self) -> str:
        return f"{_section_id(self.legacy_act, self.legacy_section)}_REPEALED"

    @property
    def current_id(self) -> str | None:
        if self.current_section is None:
            return None
        return _section_id(self.current_act, self.current_section)

    def to_json(self) -> list[str | None]:
        return [
            self.legacy_act,
            self.legacy_section,
            self.title,
            self.current_act,
            self.current_section,
        ]


def _section_id(act: str, section: str) -> str:
    base, _, sub = section.partition("(")
    suffix = f"_SUB_{sub.rstrip(')')}" if sub else ""
    return f"{act}_SEC_{base.replace('-', '')}{suffix}"


def section_base_id(chunk_id: str) -> str:
    """Drops the subsection: ``IPC_1860_SEC_376_SUB_3_REPEALED`` to ``IPC_1860_SEC_376_REPEALED``."""
    return re.sub(r"_SUB_[A-Z0-9]+", "", chunk_id)


@lru_cache(maxsize=1)
def load_crosswalk_rows() -> tuple[CrosswalkRow, ...]:
    raw = json.loads(CROSSWALK_JSON_PATH.read_text(encoding="utf-8"))
    return tuple(CrosswalkRow(*item) for item in raw)


def build_link_index(rows: tuple[CrosswalkRow, ...]) -> dict[str, list[str]]:
    """Maps every provision ID to its counterparts, in both directions.

    Section-level IDs list all counterparts of the section. Subsection IDs list only their own,
    plus any that map to the section as a whole.
    """
    index: dict[str, list[str]] = {}

    def link(source: str, target: str) -> None:
        targets = index.setdefault(source, [])
        if target not in targets:
            targets.append(target)

    pairs = [(row.legacy_id, row.current_id) for row in rows if row.current_id is not None]
    directed = [(a, b) for a, b in pairs] + [(b, a) for a, b in pairs]
    for source, target in directed:
        link(source, target)
        link(section_base_id(source), target)
    subsections: dict[str, list[str]] = {}
    for key in index:
        subsections.setdefault(section_base_id(key), []).append(key)
    for source, target in directed:
        if source == section_base_id(source):
            for other in subsections[source]:
                link(other, target)
    return index
