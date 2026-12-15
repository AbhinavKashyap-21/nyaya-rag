from __future__ import annotations

import sys
from dataclasses import dataclass

import huggingface_hub.file_download as hf_file_download
from fastembed.rerank.cross_encoder import TextCrossEncoder

from app.ingestion.schemas import LegalChunk


@dataclass(slots=True)
class ScoredChunk:
    chunk: LegalChunk
    rrf_score: float
    rerank_score: float | None = None


class LegalCrossEncoderReranker:
    """Reranks fused retrieval candidates using a FastEmbed cross-encoder."""

    def __init__(
        self,
        model_name: str = "Xenova/ms-marco-MiniLM-L-6-v2",
        cache_dir: str | None = None,
    ) -> None:
        if sys.platform == "win32":
            hf_file_download.are_symlinks_supported = lambda *_a, **_kw: False
        self._encoder = TextCrossEncoder(model_name=model_name, cache_dir=cache_dir)

    def rerank(
        self,
        query: str,
        candidates: list[ScoredChunk],
        top_k: int = 5,
    ) -> list[ScoredChunk]:
        if not candidates or top_k <= 0:
            return []

        passages = [item.chunk.format_for_context() for item in candidates]
        raw_scores = list(self._encoder.rerank(query, passages))

        reranked: list[ScoredChunk] = []
        for candidate, score in zip(candidates, raw_scores, strict=True):
            reranked.append(
                ScoredChunk(
                    chunk=candidate.chunk,
                    rrf_score=candidate.rrf_score,
                    rerank_score=float(score),
                )
            )

        reranked.sort(
            key=lambda x: x.rerank_score if x.rerank_score is not None else float("-inf"),
            reverse=True,
        )
        return reranked[:top_k]