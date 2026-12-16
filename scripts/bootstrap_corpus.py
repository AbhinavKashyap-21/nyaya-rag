from __future__ import annotations

import logging
import os
import tarfile
import tempfile
from pathlib import Path

import httpx

logger = logging.getLogger("nyaya.bootstrap")


def _safe_extract(tar: tarfile.TarFile, dest: Path) -> None:
    dest_resolved = dest.resolve()
    for member in tar.getmembers():
        target = (dest_resolved / member.name).resolve()
        if target != dest_resolved and dest_resolved not in target.parents:
            raise ValueError(f"Unsafe tar member path: {member.name}")
    tar.extractall(path=dest_resolved)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="[bootstrap] %(message)s")
    chroma_dir = Path(os.getenv("NYAYA_CHROMA_DIR", "./data/chroma"))
    fts_marker = chroma_dir / "nyaya_rag_corpus_fts.db"
    if fts_marker.exists():
        logger.info("Corpus already present at %s; skipping download.", chroma_dir)
        return

    archive_url = (os.getenv("NYAYA_CORPUS_ARCHIVE_URL") or "").strip()
    if not archive_url:
        logger.info("NYAYA_CORPUS_ARCHIVE_URL not set; starting with existing/empty corpus.")
        return

    chroma_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Downloading pre-indexed corpus from %s ...", archive_url)
    with tempfile.NamedTemporaryFile(suffix=".tar.gz", delete=False) as tmp:
        tmp_path = Path(tmp.name)

    try:
        with httpx.stream("GET", archive_url, follow_redirects=True, timeout=120.0) as resp:
            resp.raise_for_status()
            with tmp_path.open("wb") as out:
                for chunk in resp.iter_bytes():
                    out.write(chunk)

        with tarfile.open(tmp_path, mode="r:gz") as tar:
            _safe_extract(tar, chroma_dir)
        logger.info("Extracted corpus into %s.", chroma_dir)
    finally:
        tmp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
