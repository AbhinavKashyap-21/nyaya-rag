"""Online SQLite backup utility for WAL-mode Nyaya-RAG databases.

Uses `sqlite3.Connection.backup()` so live WAL-mode databases (`nyaya_rag.db`
and `*_fts.db`) can be backed up safely while FastAPI is running.

Examples:
    python scripts/backup_sqlite.py --source data/nyaya_rag.db --dest-dir backups
    python scripts/backup_sqlite.py --db-dir data --dest-dir backups --keep-last 7
"""

from __future__ import annotations

import argparse
import sqlite3
from datetime import UTC, datetime
from pathlib import Path


def backup_database(source_path: Path, dest_path: Path) -> Path:
    """Performs an atomic online backup of `source_path` to `dest_path`."""
    if not source_path.exists():
        raise FileNotFoundError(f"Source SQLite database not found: {source_path}")

    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_dest = dest_path.with_suffix(dest_path.suffix + ".tmp")

    src_conn = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True, timeout=30.0)
    dst_conn = sqlite3.connect(tmp_dest, timeout=30.0)
    try:
        with dst_conn:
            src_conn.backup(dst_conn)
    finally:
        dst_conn.close()
        src_conn.close()

    tmp_dest.replace(dest_path)
    return dest_path


def prune_old_backups(dest_dir: Path, stem_prefix: str, keep_last: int) -> list[Path]:
    """Removes oldest backups matching `<stem_prefix>_*.db` beyond `keep_last`."""
    if keep_last <= 0 or not dest_dir.exists():
        return []
    candidates = sorted(
        dest_dir.glob(f"{stem_prefix}_*.db"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    removed: list[Path] = []
    for old_file in candidates[keep_last:]:
        old_file.unlink(missing_ok=True)
        removed.append(old_file)
    return removed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Online SQLite backup for Nyaya-RAG.")
    parser.add_argument(
        "--source",
        type=Path,
        default=None,
        help="Single SQLite .db file to back up.",
    )
    parser.add_argument(
        "--db-dir",
        type=Path,
        default=Path("./data"),
        help="Directory scanned recursively for .db files when --source is omitted.",
    )
    parser.add_argument(
        "--dest-dir",
        type=Path,
        default=Path("./backups"),
        help="Destination directory for timestamped backups.",
    )
    parser.add_argument(
        "--keep-last",
        type=int,
        default=7,
        help="Number of recent backups per database to retain (0 = keep all).",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    sources: list[Path] = []
    if args.source is not None:
        sources = [args.source]
    elif args.db_dir.exists():
        sources = sorted(args.db_dir.rglob("*.db"))

    if not sources:
        raise SystemExit("No SQLite .db files found to back up.")

    timestamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    for src in sources:
        dest = args.dest_dir / f"{src.stem}_{timestamp}.db"
        out = backup_database(src, dest)
        pruned = prune_old_backups(args.dest_dir, src.stem, args.keep_last)
        print(f"Backed up {src} -> {out} (pruned {len(pruned)} old backup(s))")


if __name__ == "__main__":
    main()
