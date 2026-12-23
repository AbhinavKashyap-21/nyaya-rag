"""Regenerates the bundled statutory crosswalk from the comparison tables in the 2023 code PDFs.

Run from ``backend/`` after replacing a PDF:
    python -m app.ingestion.build_crosswalk --active-dir ../data/pdfs/active \
        --frontend-json ../frontend/src/lib/crosswalkData.json
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

from app.ingestion.crosswalk import CROSSWALK_JSON_PATH, CrosswalkRow
from app.ingestion.crosswalk_table import read_crosswalk_table

_PAIRS: tuple[tuple[str, str, str], ...] = (
    ("BNS2", "IPC_1860", "BNS_2023"),
    ("BNSS", "CRPC_1973", "BNSS_2023"),
    ("BSA", "IEA_1872", "BSA_2023"),
)

# Where the printed table pairs whole sections (or the wrong line), the operative subsection.
_REFINED: dict[tuple[str, str], str] = {
    ("IPC_1860", "302"): "103(1)",
    ("IPC_1860", "304A"): "106(1)",
    ("IPC_1860", "307"): "109(1)",
    ("CRPC_1973", "41"): "35(1)",
    ("CRPC_1973", "41A"): "35(3)",
    ("CRPC_1973", "357B"): "396(7)",
}

# Provisions the printed tables leave out. A None target means the new code has no counterpart.
_ADDED: tuple[CrosswalkRow, ...] = (
    CrosswalkRow("IPC_1860", "142", "Being member of unlawful assembly", "BNS_2023", "189(2)"),
    CrosswalkRow("IPC_1860", "309", "Attempt to commit suicide", "BNS_2023", None),
    CrosswalkRow("IPC_1860", "310", "Thug", "BNS_2023", None),
    CrosswalkRow("IPC_1860", "311", "Punishment for being a thug", "BNS_2023", None),
    CrosswalkRow(
        "IEA_1872", "65B(4)", "Certificate for electronic records", "BSA_2023", "63(4)"
    ),
)


def build_rows(active_dir: Path) -> list[CrosswalkRow]:
    rows: list[CrosswalkRow] = []
    for prefix, legacy_act, current_act in _PAIRS:
        candidates = sorted(active_dir.glob(f"{prefix}*.pdf"))
        if not candidates:
            raise FileNotFoundError(f"No PDF starting with {prefix} in {active_dir}")
        seen: set[tuple[str, str | None]] = set()
        for pair in read_crosswalk_table(candidates[0]):
            target = _REFINED.get((legacy_act, pair.legacy_section), pair.current_section)
            if (pair.legacy_section, target) in seen:
                continue
            seen.add((pair.legacy_section, target))
            title = re.sub(r"(?<=\w)- (?=\w)", "-", pair.legacy_title) or pair.current_title
            rows.append(
                CrosswalkRow(legacy_act, pair.legacy_section, title, current_act, target)
            )
        rows.extend(row for row in _ADDED if row.legacy_act == legacy_act)
    return rows


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--active-dir", type=Path, required=True)
    parser.add_argument("--frontend-json", type=Path, default=None)
    args = parser.parse_args(argv)

    rows = [row.to_json() for row in build_rows(args.active_dir)]
    text = "[\n" + ",\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n]\n"
    for path in (CROSSWALK_JSON_PATH, args.frontend_json):
        if path is not None:
            path.write_text(text, encoding="utf-8", newline="\n")
            print(f"Wrote {len(rows)} rows to {path}")


if __name__ == "__main__":
    main()
