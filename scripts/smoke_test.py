"""Minimal ingestion and API smoke-test script for Nyaya-RAG.

Seeds ChromaDB with sample Indian statute & judgment chunks matching
`evals/golden_set.json`, then exercises `/health`, `/query`, and `/evals`.

Usage:
    # 1. Seed ChromaDB and test in-process via FastAPI TestClient:
    python scripts/smoke_test.py

    # 2. Seed ChromaDB only (e.g., before starting `uvicorn app.main:app`):
    python scripts/smoke_test.py --index-only

    # 3. Test against an already-running server:
    python scripts/smoke_test.py --base-url http://127.0.0.1:8000
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

import httpx


def _configure_sys_path() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    backend_dir = repo_root / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))


_configure_sys_path()

from app.ingestion.schemas import (  # noqa: E402
    ChunkMetadata,
    DocumentType,
    LegalChunk,
    LegalStatus,
)
from app.retrieval.hybrid_search import HybridLegalRetriever  # noqa: E402


def build_sample_chunks() -> list[LegalChunk]:
    """Sample chunks aligned with `evals/golden_set.json`."""
    return [
        LegalChunk(
            chunk_id="BNS_2023_SEC_318_SUB_1",
            text=(
                "Section 318(1) Bharatiya Nyaya Sanhita, 2023 — Cheating: Whoever, by deceiving "
                "any person, fraudulently or dishonestly induces the person so deceived to deliver "
                "any property to any person, or to consent that any person shall retain any "
                "property, or intentionally induces the person so deceived to do or omit to do "
                "anything which he would not do or omit if he were not so deceived, and which act "
                "or omission causes or is likely to cause damage or harm to that person in body, "
                "mind, reputation or property, is said to cheat."
            ),
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.ACTIVE,
                act_or_citation="BNS_2023",
                section_or_para="318(1)",
                parent_heading="Of Cheating",
                year=2023,
                supersedes=["IPC_1860_SEC_415"],
            ),
        ),
        LegalChunk(
            chunk_id="BNS_2023_SEC_318_SUB_2",
            text=(
                "Section 318(2) Bharatiya Nyaya Sanhita, 2023 — Whoever cheats shall be punished "
                "with imprisonment of either description for a term which may extend to three "
                "years, or with fine, or with both."
            ),
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.ACTIVE,
                act_or_citation="BNS_2023",
                section_or_para="318(2)",
                parent_heading="Of Cheating",
                year=2023,
                supersedes=["IPC_1860_SEC_417"],
            ),
        ),
        LegalChunk(
            chunk_id="BNSS_2023_SEC_35_SUB_1",
            text=(
                "Section 35(1) Bharatiya Nagarik Suraksha Sanhita, 2023 — When police may arrest "
                "without warrant: Any police officer may without an order from a Magistrate and "
                "without a warrant, arrest any person against whom a reasonable complaint has been "
                "made, or credible information has been received, or a reasonable suspicion exists "
                "that he has committed a cognizable offence punishable with imprisonment for a "
                "term which may be less than seven years or which may extend to seven years, "
                "provided the police officer records reasons in writing that such arrest is "
                "necessary."
            ),
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.ACTIVE,
                act_or_citation="BNSS_2023",
                section_or_para="35(1)",
                parent_heading="Arrest of Persons",
                year=2023,
                supersedes=["CRPC_1973_SEC_41_ACTIVE"],
            ),
        ),
        LegalChunk(
            chunk_id="CRPC_1973_SEC_41_ACTIVE",
            text=(
                "Section 41 Code of Criminal Procedure, 1973 (REPEALED) — When police may arrest "
                "without warrant for cognizable offences punishable up to seven years."
            ),
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.REPEALED,
                act_or_citation="CRPC_1973",
                section_or_para="41",
                parent_heading="Arrest of Persons",
                year=1973,
                superseded_by=["BNSS_2023_SEC_35_SUB_1"],
            ),
        ),
        LegalChunk(
            chunk_id="BSA_2023_SEC_63_SUB_4",
            text=(
                "Section 63(4) Bharatiya Sakshya Adhiniyam, 2023 — In any proceeding where it is "
                "desired to give a statement in evidence by virtue of this section, a certificate "
                "identifying the electronic record containing the statement and describing the "
                "manner in which it was produced, signed by a person in charge of the computer "
                "resource and an expert, shall be evidence of any matter stated in the certificate."
            ),
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=LegalStatus.ACTIVE,
                act_or_citation="BSA_2023",
                section_or_para="63(4)",
                parent_heading="Admissibility of Electronic Records",
                year=2023,
                supersedes=["IEA_1872_SEC_65B_4"],
            ),
        ),
        LegalChunk(
            chunk_id="2020_INSC_453_PARA_73",
            text=(
                "Arjun Panditrao Khotkar v. Kailash Kushanrao Gorantyal (2020) — Paragraph 73: "
                "The certificate required under Section 65B(4) (now Section 63(4) BSA, 2023) is a "
                "condition precedent to the admissibility of secondary electronic evidence where the "
                "original electronic device itself is not produced before the Court."
            ),
            metadata=ChunkMetadata(
                doc_type=DocumentType.JUDGMENT,
                status=LegalStatus.ACTIVE,
                act_or_citation="2020 INSC 453",
                section_or_para="Para 73",
                parent_heading="Arjun Panditrao Khotkar v. Kailash Kushanrao Gorantyal",
                year=2020,
                court="Supreme Court of India",
            ),
        ),
    ]


def index_sample_corpus(chroma_dir: Path) -> int:
    retriever = HybridLegalRetriever(persist_directory=str(chroma_dir))
    chunks = build_sample_chunks()
    retriever.index_chunks(chunks)
    return len(chunks)


def run_http_smoke(base_url: str, dataset_path: str) -> None:
    with httpx.Client(base_url=base_url, timeout=120.0) as client:
        _exercise_endpoints(client, dataset_path)


def run_inprocess_smoke(dataset_path: str) -> None:
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as client:
        _exercise_endpoints(client, dataset_path)


def _exercise_endpoints(client: Any, dataset_path: str) -> None:
    print("\n=== 1. GET /health ===")
    health = client.get("/health")
    health.raise_for_status()
    print(json.dumps(health.json(), indent=2))

    print("\n=== 2. POST /query (Temporal Trap: Section 41 CrPC -> Section 35 BNSS) ===")
    query_res = client.post(
        "/query",
        json={
            "question": (
                "A police officer wants to arrest a suspect without a warrant for an offense "
                "punishable with up to 7 years imprisonment under Section 41 CrPC. "
                "What is the current governing provision?"
            ),
            "user_id": "smoke_test",
        },
    )
    query_res.raise_for_status()
    print(json.dumps(query_res.json(), indent=2))

    print("\n=== 3. POST /evals ===")
    eval_res = client.post(
        "/evals",
        json={"dataset_path": dataset_path, "top_k": 5},
    )
    eval_res.raise_for_status()
    print(json.dumps(eval_res.json(), indent=2))


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Nyaya-RAG minimal ingestion & API smoke test.")
    parser.add_argument(
        "--chroma-dir",
        type=Path,
        default=Path(os.getenv("NYAYA_CHROMA_DIR", "./data/chroma")),
        help="ChromaDB persistence directory",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=Path(os.getenv("NYAYA_DB_PATH", "./data/nyaya_rag.db")),
        help="SQLite database path",
    )
    parser.add_argument(
        "--dataset",
        type=str,
        default="evals/golden_set.json",
        help="Evaluation dataset path for POST /evals",
    )
    parser.add_argument(
        "--base-url",
        type=str,
        default=None,
        help="Optional running API URL (e.g. http://127.0.0.1:8000). Uses TestClient if omitted.",
    )
    parser.add_argument(
        "--index-only",
        action="store_true",
        help="Only index sample chunks into ChromaDB and exit.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    os.environ["NYAYA_CHROMA_DIR"] = str(args.chroma_dir)
    os.environ["NYAYA_DB_PATH"] = str(args.db_path)
    os.environ["NYAYA_EVAL_DATASET"] = args.dataset

    count = index_sample_corpus(args.chroma_dir)
    print(f"Indexed {count} sample chunks into {args.chroma_dir}")

    if args.index_only:
        return

    if args.base_url:
        run_http_smoke(args.base_url, args.dataset)
    else:
        run_inprocess_smoke(args.dataset)


if __name__ == "__main__":
    main()
