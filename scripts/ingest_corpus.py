"""CLI ingestion pipeline for Nyaya-RAG.

Parses BNS/BNSS/BSA (and optional legacy IPC/CrPC/IEA) statute PDFs plus
Supreme Court judgment PDFs into ChromaDB and writes a deterministic chunk
manifest JSON file.

Examples:
    # Ingest BNS, BNSS, BSA PDFs + a judgment PDF:
    python scripts/ingest_corpus.py ^
        --bns-pdf data/pdfs/bns_2023.pdf ^
        --bnss-pdf data/pdfs/bnss_2023.pdf ^
        --bsa-pdf data/pdfs/bsa_2023.pdf ^
        --judgment "data/pdfs/2020_INSC_453.pdf::2020 INSC 453::Arjun Panditrao Khotkar::2020"

    # Ingest from a JSON source config without writing to ChromaDB (dry run):
    python scripts/ingest_corpus.py --config data/sources.json --dry-run
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field


def _configure_sys_path() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    backend_dir = repo_root / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))


_configure_sys_path()

from app.ingestion.judgment_parser import JudgmentParser  # noqa: E402
from app.ingestion.schemas import LegalChunk, LegalStatus  # noqa: E402
from app.ingestion.statute_parser import StatuteParser  # noqa: E402
from app.retrieval.hybrid_search import HybridLegalRetriever  # noqa: E402


class StatuteSource(BaseModel):
    act_code: str
    year: int
    status: LegalStatus = LegalStatus.ACTIVE
    pdf_path: Path


class JudgmentSource(BaseModel):
    neutral_citation: str
    case_title: str
    year: int
    court: str = "Supreme Court of India"
    pdf_path: Path


class IngestionConfig(BaseModel):
    statutes: list[StatuteSource] = Field(default_factory=list)
    judgments: list[JudgmentSource] = Field(default_factory=list)
    crosswalk: dict[str, list[str]] = Field(default_factory=dict)


def _parse_judgment_spec(spec: str) -> JudgmentSource:
    parts = spec.split("::")
    if len(parts) not in {4, 5}:
        raise ValueError(
            "Invalid --judgment format. Expected "
            "'<pdf_path>::<neutral_citation>::<case_title>::<year>[::<court>]'."
        )
    pdf_path, neutral_citation, case_title, year_str = parts[:4]
    court = parts[4] if len(parts) == 5 else "Supreme Court of India"
    return JudgmentSource(
        pdf_path=Path(pdf_path),
        neutral_citation=neutral_citation.strip(),
        case_title=case_title.strip(),
        year=int(year_str.strip()),
        court=court.strip(),
    )


def _load_crosswalk(path: Path | None) -> dict[str, list[str]]:
    if path is None:
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError(f"Crosswalk JSON must be an object: {path}")
    return {str(k): [str(v) for v in vals] for k, vals in raw.items()}


def collect_chunks(config: IngestionConfig) -> list[LegalChunk]:
    """Parses all configured statute and judgment PDFs into sorted unique chunks."""
    by_id: dict[str, LegalChunk] = {}

    for src in config.statutes:
        if not src.pdf_path.exists():
            raise FileNotFoundError(f"Statute PDF not found: {src.pdf_path}")
        parser = StatuteParser(
            act_code=src.act_code,
            year=src.year,
            status=src.status,
            crosswalk=config.crosswalk,
        )
        for chunk in parser.parse_pdf(src.pdf_path):
            by_id[chunk.chunk_id] = chunk

    for j_src in config.judgments:
        if not j_src.pdf_path.exists():
            raise FileNotFoundError(f"Judgment PDF not found: {j_src.pdf_path}")
        j_parser = JudgmentParser(
            neutral_citation=j_src.neutral_citation,
            case_title=j_src.case_title,
            year=j_src.year,
            court=j_src.court,
        )
        for chunk in j_parser.parse_pdf(j_src.pdf_path):
            by_id[chunk.chunk_id] = chunk

    return [by_id[cid] for cid in sorted(by_id)]


def build_deterministic_manifest(chunks: list[LegalChunk]) -> dict[str, Any]:
    """Builds a deterministic JSON-serializable manifest ordered by chunk_id."""
    records: list[dict[str, Any]] = []
    for chunk in sorted(chunks, key=lambda c: c.chunk_id):
        text_sha256 = hashlib.sha256(chunk.text.encode("utf-8")).hexdigest()
        records.append(
            {
                "chunk_id": chunk.chunk_id,
                "text_sha256": text_sha256,
                "char_length": len(chunk.text),
                "metadata": chunk.metadata.model_dump(mode="json"),
            }
        )

    canonical_payload = json.dumps(records, sort_keys=True, separators=(",", ":"))
    manifest_sha256 = hashlib.sha256(canonical_payload.encode("utf-8")).hexdigest()

    return {
        "schema_version": "1.0",
        "total_chunks": len(records),
        "manifest_sha256": manifest_sha256,
        "chunks": records,
    }


def write_manifest(manifest: dict[str, Any], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(
        json.dumps(manifest, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _build_config_from_args(args: argparse.Namespace) -> IngestionConfig:
    if args.config is not None:
        raw_cfg = json.loads(args.config.read_text(encoding="utf-8"))
        config = IngestionConfig.model_validate(raw_cfg)
    else:
        config = IngestionConfig()

    if args.crosswalk is not None:
        config.crosswalk.update(_load_crosswalk(args.crosswalk))

    flag_statutes: list[tuple[Path | None, str, int, LegalStatus]] = [
        (args.bns_pdf, "BNS_2023", 2023, LegalStatus.ACTIVE),
        (args.bnss_pdf, "BNSS_2023", 2023, LegalStatus.ACTIVE),
        (args.bsa_pdf, "BSA_2023", 2023, LegalStatus.ACTIVE),
        (args.ipc_pdf, "IPC_1860", 1860, LegalStatus.REPEALED),
        (args.crpc_pdf, "CRPC_1973", 1973, LegalStatus.REPEALED),
        (args.iea_pdf, "IEA_1872", 1872, LegalStatus.REPEALED),
    ]
    for pdf_path, act_code, year, status in flag_statutes:
        if pdf_path is not None:
            config.statutes.append(
                StatuteSource(
                    act_code=act_code,
                    year=year,
                    status=status,
                    pdf_path=pdf_path,
                )
            )

    for spec in args.judgment:
        config.judgments.append(_parse_judgment_spec(spec))

    return config


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Parse BNS/BNSS/BSA and Supreme Court PDFs into ChromaDB and a chunk manifest."
    )
    parser.add_argument("--config", type=Path, default=None, help="Optional JSON ingestion config.")
    parser.add_argument("--crosswalk", type=Path, default=None, help="Optional crosswalk JSON file.")
    parser.add_argument("--bns-pdf", type=Path, default=None, help="Path to BNS 2023 PDF.")
    parser.add_argument("--bnss-pdf", type=Path, default=None, help="Path to BNSS 2023 PDF.")
    parser.add_argument("--bsa-pdf", type=Path, default=None, help="Path to BSA 2023 PDF.")
    parser.add_argument("--ipc-pdf", type=Path, default=None, help="Path to repealed IPC 1860 PDF.")
    parser.add_argument(
        "--crpc-pdf", type=Path, default=None, help="Path to repealed CrPC 1973 PDF."
    )
    parser.add_argument("--iea-pdf", type=Path, default=None, help="Path to repealed IEA 1872 PDF.")
    parser.add_argument(
        "--judgment",
        action="append",
        default=[],
        help="Judgment spec: '<pdf_path>::<neutral_citation>::<case_title>::<year>[::<court>]'.",
    )
    parser.add_argument(
        "--chroma-dir",
        type=Path,
        default=Path(os.getenv("NYAYA_CHROMA_DIR", "./data/chroma")),
        help="ChromaDB persistence directory.",
    )
    parser.add_argument(
        "--manifest-out",
        type=Path,
        default=Path("./data/chunk_manifest.json"),
        help="Output path for the deterministic chunk manifest JSON.",
    )
    parser.add_argument(
        "--batch-size",
        type=int,
        default=128,
        help="Batch size for ChromaDB upsert.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse PDFs and write manifest without indexing into ChromaDB.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    config = _build_config_from_args(args)
    if not config.statutes and not config.judgments:
        raise SystemExit("No PDF sources provided. Pass --config, --bns-pdf, or --judgment.")

    chunks = collect_chunks(config)
    manifest = build_deterministic_manifest(chunks)
    write_manifest(manifest, args.manifest_out)
    print(
        f"Wrote deterministic manifest ({manifest['total_chunks']} chunks, "
        f"sha256={manifest['manifest_sha256'][:12]}...) to {args.manifest_out}"
    )

    if args.dry_run:
        return

    retriever = HybridLegalRetriever(persist_directory=str(args.chroma_dir))
    retriever.index_chunks(chunks, batch_size=args.batch_size)
    print(f"Indexed {len(chunks)} chunks into ChromaDB at {args.chroma_dir}")


if __name__ == "__main__":
    main()
