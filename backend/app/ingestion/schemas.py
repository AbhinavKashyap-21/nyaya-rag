from __future__ import annotations

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field, field_validator


class DocumentType(StrEnum):
    STATUTE = "statute"
    JUDGMENT = "judgment"


class LegalStatus(StrEnum):
    ACTIVE = "active"
    REPEALED = "repealed"
    AMENDED = "amended"


class StatutoryMapping(BaseModel):
    """Maps legacy colonial-era provisions (IPC/CrPC/IEA) to current codes (BNS/BNSS/BSA)."""

    legacy_code: str = Field(..., examples=["CRPC_1973"])
    legacy_section: str = Field(..., examples=["41"])
    legacy_chunk_id: str = Field(..., examples=["CRPC_1973_SEC_41_REPEALED"])
    current_code: str = Field(..., examples=["BNSS_2023"])
    current_section: str = Field(..., examples=["35"])
    current_chunk_id: str = Field(..., examples=["BNSS_2023_SEC_35_SUB_1"])
    notes: str | None = None


class ChunkMetadata(BaseModel):
    """Metadata stored alongside vectors in ChromaDB for temporal & structural filtering."""

    doc_type: DocumentType
    status: LegalStatus = LegalStatus.ACTIVE
    act_or_citation: str = Field(..., description="e.g., BNS_2023 or 2020_INSC_453")
    section_or_para: str = Field(..., description="e.g., 318(1) or 73")
    parent_heading: str | None = Field(
        default=None,
        description="Section title or judgment case name for contextual grounding",
    )
    year: int
    court: str | None = Field(default=None, description="e.g., Supreme Court of India")
    superseded_by: list[str] = Field(
        default_factory=list,
        description="Chunk IDs of replacing provisions if status is repealed",
    )
    supersedes: list[str] = Field(
        default_factory=list,
        description="Chunk IDs of legacy provisions replaced by this chunk",
    )
    corpus_version: str = Field(
        default="v1",
        description="Corpus release or ingestion version identifier",
    )
    ingested_at: str = Field(
        default_factory=lambda: datetime.now(UTC).isoformat(),
        description="UTC ISO-8601 timestamp when the chunk was ingested",
    )
    search_aliases: list[str] = Field(
        default_factory=list,
        description="Normalized citation and section aliases for lexical/dense retrieval",
    )
    source_extraction_method: str = Field(
        default="text_layer",
        description="Extraction provenance: 'text_layer' or 'ocr'",
    )

    def to_chroma_metadata(self) -> dict[str, str | int]:
        """Flattens metadata to ChromaDB-compatible primitive types."""
        return {
            "doc_type": self.doc_type.value,
            "status": self.status.value,
            "act_or_citation": self.act_or_citation,
            "section_or_para": self.section_or_para,
            "parent_heading": self.parent_heading or "",
            "year": self.year,
            "court": self.court or "",
            "superseded_by": ",".join(self.superseded_by),
            "supersedes": ",".join(self.supersedes),
            "corpus_version": self.corpus_version,
            "ingested_at": self.ingested_at,
            "search_aliases": "|".join(self.search_aliases),
            "source_extraction_method": self.source_extraction_method,
        }


class LegalChunk(BaseModel):
    """Atomic retrieval unit indexed in ChromaDB and verified by verifier.py."""

    chunk_id: str = Field(..., min_length=3)
    text: str = Field(..., min_length=10)
    metadata: ChunkMetadata

    @field_validator("chunk_id")
    @classmethod
    def validate_chunk_id_format(cls, value: str) -> str:
        normalized = value.strip().upper()
        if " " in normalized:
            raise ValueError(f"chunk_id must not contain spaces: {value}")
        return normalized

    def format_for_context(self) -> str:
        """Renders chunk with explicit ID header for LLM citation grounding."""
        header = (
            f"[{self.chunk_id}] | Type: {self.metadata.doc_type.value} | "
            f"Status: {self.metadata.status.value} | Year: {self.metadata.year}"
        )
        if self.metadata.parent_heading:
            header += f" | Title: {self.metadata.parent_heading}"
        return f"{header}\n{self.text}"


class EvalSummary(BaseModel):
    """Aggregated evaluation metrics persisted in SQLite and returned by /evals."""

    total_cases: int
    recall_at_k: float
    temporal_violation_rate: float
    abstention_accuracy: float
    abstention_precision: float
    abstention_recall: float
    p50_latency_ms: float = 0.0
    p95_latency_ms: float = 0.0
    mean_latency_ms: float = 0.0
    tp: int = 0
    fp: int = 0
    fn: int = 0
    tn: int = 0
    category_metrics: dict[str, dict[str, Any]] = Field(default_factory=dict)
    category_breakdown: dict[str, dict[str, Any]] = Field(default_factory=dict)


class CorpusStatsResponse(BaseModel):
    """Corpus composition breakdown by document type and legal status."""

    total_chunks: int
    by_doc_type: dict[str, int] = Field(default_factory=dict)
    by_status: dict[str, int] = Field(default_factory=dict)
    active_corpus_version: str | None = None
