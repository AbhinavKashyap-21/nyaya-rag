"""CLI ingestion runner for Bare Act and Supreme Court judgment PDFs.

Run from repository root:
    python -m backend.app.ingest_corpus ^
        --active-statutes-dir data/pdfs/active_statutes ^
        --repealed-statutes-dir data/pdfs/repealed_statutes ^
        --judgments-dir data/pdfs/judgments ^
        --corpus-version v2026.12-full
"""

from __future__ import annotations

import argparse
import importlib
import io
import json
import re
import sys
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import fitz  # PyMuPDF

_BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.core.config import get_settings  # noqa: E402
from app.ingestion.judgment_parser import JudgmentParser  # noqa: E402
from app.ingestion.older_judgments import OLDER_JUDGMENTS  # noqa: E402
from app.ingestion.older_judgments import parse_pdf as parse_older_judgment  # noqa: E402
from app.ingestion.schemas import LegalChunk, LegalStatus  # noqa: E402
from app.ingestion.statute_parser import (  # noqa: E402
    CORE_CRIMINAL_CROSSWALK,
    StatuteParser,
    find_missing_sections,
)
from app.retrieval.hybrid_search import HybridLegalRetriever, deduplicate_chunks  # noqa: E402

_STATUTE_CODE_HINTS: tuple[tuple[str, str, int, LegalStatus], ...] = (
    ("BNSS", "BNSS_2023", 2023, LegalStatus.ACTIVE),
    ("BHARATIYA NAGARIK SURAKSHA SANHITA", "BNSS_2023", 2023, LegalStatus.ACTIVE),
    ("BNS", "BNS_2023", 2023, LegalStatus.ACTIVE),
    ("BHARATIYA NYAYA SANHITA", "BNS_2023", 2023, LegalStatus.ACTIVE),
    ("BSA", "BSA_2023", 2023, LegalStatus.ACTIVE),
    ("BHARATIYA SAKSHYA ADHINIYAM", "BSA_2023", 2023, LegalStatus.ACTIVE),
    ("CRPC", "CRPC_1973", 1973, LegalStatus.REPEALED),
    ("CODE OF CRIMINAL PROCEDURE", "CRPC_1973", 1973, LegalStatus.REPEALED),
    ("IPC", "IPC_1860", 1860, LegalStatus.REPEALED),
    ("INDIAN PENAL CODE", "IPC_1860", 1860, LegalStatus.REPEALED),
    ("IEA", "IEA_1872", 1872, LegalStatus.REPEALED),
    ("INDIAN EVIDENCE ACT", "IEA_1872", 1872, LegalStatus.REPEALED),
)

_NEUTRAL_CITATION_RE = re.compile(
    r"(?P<year>\d{4})[_ :](?P<court>INSC|SCC|SC)[_ :](?P<num>\d+)",
    re.I,
)
_LOW_TEXT_CHARS_PER_PAGE = 100.0


@dataclass(slots=True)
class FileParseSummary:
    path: Path
    doc_type: str
    label: str
    chunk_count: int
    extracted_chars: int
    sample_ids: list[str]
    page_count: int = 1
    chars_per_page: float = 0.0
    extraction_method: str = "text_layer"
    status: str = "ok"
    error: str | None = None


def extract_text_with_ocr(pdf_path: Path) -> tuple[str, int, str | None]:
    """Optional local OCR fallback using PyMuPDF rasterization + pytesseract + Pillow."""
    try:
        pytesseract = importlib.import_module("pytesseract")
        pil_image = importlib.import_module("PIL.Image")
    except Exception as exc:  # noqa: BLE001
        return "", 0, f"OCR dependencies unavailable ({exc})"

    doc = fitz.open(pdf_path)
    page_count = len(doc)
    pages_text: list[str] = []
    try:
        for page in doc:
            pix = page.get_pixmap(dpi=200)
            img = pil_image.open(io.BytesIO(pix.tobytes("png")))
            text = str(pytesseract.image_to_string(img))
            pages_text.append(text)
    except Exception as exc:  # noqa: BLE001
        return "", page_count, f"OCR failed ({exc})"
    finally:
        doc.close()

    return "\n".join(pages_text), page_count, None


@dataclass(slots=True)
class CorpusCoverageReport:
    by_act: dict[str, int]
    by_judgment: dict[str, int]
    active_chunks: int
    repealed_chunks: int
    flagged_files: list[FileParseSummary]
    missing_sections: dict[str, list[int]]


def format_section_ranges(numbers: list[int]) -> str:
    """Formats ``[42, 43, 44, 50]`` as ``42-44, 50``."""
    ranges: list[list[int]] = []
    for number in numbers:
        if ranges and number == ranges[-1][1] + 1:
            ranges[-1][1] = number
        else:
            ranges.append([number, number])
    return ", ".join(str(a) if a == b else f"{a}-{b}" for a, b in ranges)


def infer_statute_metadata(pdf_path: Path) -> tuple[str, int, LegalStatus]:
    stem_upper = pdf_path.stem.upper()
    is_repealed = "REPEALED" in stem_upper

    for hint, default_code, default_year, default_status in _STATUTE_CODE_HINTS:
        if hint in stem_upper or hint in stem_upper.replace("_", " "):
            canonical_prefix = default_code.split("_")[0]
            year_match = re.search(r"\b(18\d{2}|19\d{2}|20\d{2})\b", stem_upper)
            year = int(year_match.group(1)) if year_match else default_year
            status = LegalStatus.REPEALED if is_repealed else default_status
            return f"{canonical_prefix}_{year}", year, status

    year_match = re.search(r"\b(18\d{2}|19\d{2}|20\d{2})\b", stem_upper)
    year = int(year_match.group(1)) if year_match else datetime.now(UTC).year
    clean_code = re.sub(r"[^A-Z0-9]+", "_", stem_upper).strip("_") or "STATUTE"
    status = LegalStatus.REPEALED if is_repealed else LegalStatus.ACTIVE
    return clean_code, year, status


def infer_judgment_metadata(pdf_path: Path) -> tuple[str, str, int]:
    stem = pdf_path.stem
    match = _NEUTRAL_CITATION_RE.search(stem)
    if match is not None:
        year = int(match.group("year"))
        court = match.group("court").upper()
        num = match.group("num")
        neutral_citation = f"{year} {court} {num}"
        remainder = stem[match.end() :].replace("_", " ").strip(" -")
        case_title = remainder if remainder else neutral_citation
        return neutral_citation, case_title, year

    year_match = re.search(r"\b(19\d{2}|20\d{2})\b", stem)
    year = int(year_match.group(1)) if year_match else datetime.now(UTC).year
    clean_citation = re.sub(r"[^A-Z0-9]+", "_", stem.upper()).strip("_") or "JUDGMENT"
    return clean_citation, stem.replace("_", " "), year


def _load_crosswalk(path: Path | None) -> dict[str, list[str]]:
    merged = {k: list(v) for k, v in CORE_CRIMINAL_CROSSWALK.items()}
    if path is not None:
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError(f"Crosswalk JSON must be an object: {path}")
        for k, vals in raw.items():
            if isinstance(vals, list):
                merged[str(k)] = [str(v) for v in vals]
    return merged


def _ingest_statutes_from_dir(
    statutes_dir: Path,
    *,
    forced_status: LegalStatus | None,
    corpus_version: str,
    ingested_at: str,
    crosswalk: dict[str, list[str]],
    all_chunks: list[LegalChunk],
    summaries: list[FileParseSummary],
    enable_ocr: bool = False,
) -> None:
    if not statutes_dir.exists():
        raise FileNotFoundError(f"Statutes directory not found: {statutes_dir}")

    for pdf_path in sorted(statutes_dir.glob("*.pdf")):
        act_code, year, inferred_status = infer_statute_metadata(pdf_path)
        status = forced_status if forced_status is not None else inferred_status
        try:
            parser = StatuteParser(
                act_code=act_code,
                year=year,
                status=status,
                crosswalk=crosswalk,
            )
            clean_text, page_count = parser.extract_clean_text_with_stats(pdf_path)
            extraction_method = "text_layer"
            ocr_note: str | None = None
            extracted_chars = len(clean_text.strip())
            chars_per_page = extracted_chars / max(page_count, 1)

            if chars_per_page < _LOW_TEXT_CHARS_PER_PAGE and enable_ocr:
                ocr_text, ocr_pages, ocr_err = extract_text_with_ocr(pdf_path)
                ocr_chars = len(ocr_text.strip())
                ocr_cpp = ocr_chars / max(ocr_pages or page_count, 1)
                if ocr_err is None and ocr_cpp >= _LOW_TEXT_CHARS_PER_PAGE:
                    clean_text = ocr_text
                    page_count = ocr_pages or page_count
                    extracted_chars = ocr_chars
                    chars_per_page = ocr_cpp
                    extraction_method = "ocr"
                else:
                    ocr_note = ocr_err or f"OCR yielded insufficient text ({ocr_cpp:.1f} chars/page)"

            parsed = parser.parse_text(clean_text)
            stamped = [
                c.model_copy(
                    update={
                        "metadata": c.metadata.model_copy(
                            update={
                                "corpus_version": corpus_version,
                                "ingested_at": ingested_at,
                                "source_extraction_method": extraction_method,
                            }
                        )
                    }
                )
                for c in parsed
            ]
            all_chunks.extend(stamped)
            is_low_text = chars_per_page < _LOW_TEXT_CHARS_PER_PAGE or len(stamped) == 0
            file_status = "low_text" if is_low_text else "ok"
            low_text_msg = (
                f"Low extractable text ({chars_per_page:.1f} chars/page) or 0 sections (scanned PDF?)"
            )
            if ocr_note:
                low_text_msg = f"{low_text_msg}; {ocr_note}"
            summaries.append(
                FileParseSummary(
                    path=pdf_path,
                    doc_type="statute",
                    label=act_code,
                    chunk_count=len(stamped),
                    extracted_chars=extracted_chars,
                    page_count=page_count,
                    chars_per_page=round(chars_per_page, 1),
                    extraction_method=extraction_method,
                    sample_ids=[c.chunk_id for c in stamped[:3]],
                    status=file_status,
                    error=low_text_msg if file_status == "low_text" else None,
                )
            )
        except Exception as exc:  # noqa: BLE001
            summaries.append(
                FileParseSummary(
                    path=pdf_path,
                    doc_type="statute",
                    label=act_code,
                    chunk_count=0,
                    extracted_chars=0,
                    sample_ids=[],
                    status="error",
                    error=str(exc),
                )
            )


def parse_directories(
    statutes_dir: Path | None = None,
    judgments_dir: Path | None = None,
    corpus_version: str = "v2026.12",
    crosswalk_path: Path | None = None,
    *,
    active_statutes_dir: Path | None = None,
    repealed_statutes_dir: Path | None = None,
    enable_ocr: bool = False,
) -> tuple[list[LegalChunk], list[FileParseSummary]]:
    all_chunks: list[LegalChunk] = []
    summaries: list[FileParseSummary] = []
    ingested_at = datetime.now(UTC).isoformat()
    crosswalk = _load_crosswalk(crosswalk_path)

    for dir_path, forced_status in (
        (statutes_dir, None),
        (active_statutes_dir, LegalStatus.ACTIVE),
        (repealed_statutes_dir, LegalStatus.REPEALED),
    ):
        if dir_path is not None:
            _ingest_statutes_from_dir(
                dir_path,
                forced_status=forced_status,
                corpus_version=corpus_version,
                ingested_at=ingested_at,
                crosswalk=crosswalk,
                all_chunks=all_chunks,
                summaries=summaries,
                enable_ocr=enable_ocr,
            )

    if judgments_dir is not None:
        if not judgments_dir.exists():
            raise FileNotFoundError(f"Judgments directory not found: {judgments_dir}")
        for pdf_path in sorted(judgments_dir.glob("*.pdf")):
            citation, case_title, year = infer_judgment_metadata(pdf_path)
            citation_key = citation.replace(" ", "_")
            try:
                if pdf_path.stem in OLDER_JUDGMENTS:
                    citation_key = pdf_path.stem
                    older, page_count, extracted_chars = parse_older_judgment(pdf_path)
                    stamp = {"corpus_version": corpus_version, "ingested_at": ingested_at}
                    all_chunks.extend(
                        c.model_copy(update={"metadata": c.metadata.model_copy(update=stamp)})
                        for c in older
                    )
                    summaries.append(
                        FileParseSummary(
                            path=pdf_path,
                            doc_type="judgment",
                            label=citation_key,
                            chunk_count=len(older),
                            extracted_chars=extracted_chars,
                            page_count=page_count,
                            chars_per_page=round(extracted_chars / max(page_count, 1), 1),
                            sample_ids=[c.chunk_id for c in older[:3]],
                        )
                    )
                    continue
                probe_parser = JudgmentParser(
                    neutral_citation=citation,
                    case_title=case_title,
                    year=year,
                )
                clean_text, page_count = probe_parser.extract_clean_text_with_stats(pdf_path)
                detected_cit, detected_title, detected_year = JudgmentParser.extract_header_metadata(
                    clean_text
                )
                final_cit = detected_cit or citation
                final_title = detected_title or case_title
                final_year = detected_year or year
                citation_key = final_cit.replace(" ", "_")

                j_parser = (
                    probe_parser
                    if (final_cit == citation and final_title == case_title and final_year == year)
                    else JudgmentParser(
                        neutral_citation=final_cit,
                        case_title=final_title,
                        year=final_year,
                    )
                )
                parsed = j_parser.parse_text(clean_text)
                stamped = [
                    c.model_copy(
                        update={
                            "metadata": c.metadata.model_copy(
                                update={
                                    "corpus_version": corpus_version,
                                    "ingested_at": ingested_at,
                                }
                            )
                        }
                    )
                    for c in parsed
                ]
                all_chunks.extend(stamped)
                extracted_chars = len(clean_text.strip())
                chars_per_page = extracted_chars / max(page_count, 1)
                is_low_text = chars_per_page < _LOW_TEXT_CHARS_PER_PAGE or len(stamped) == 0
                file_status = "low_text" if is_low_text else "ok"
                summaries.append(
                    FileParseSummary(
                        path=pdf_path,
                        doc_type="judgment",
                        label=citation_key,
                        chunk_count=len(stamped),
                        extracted_chars=extracted_chars,
                        page_count=page_count,
                        chars_per_page=round(chars_per_page, 1),
                        sample_ids=[c.chunk_id for c in stamped[:3]],
                        status=file_status,
                        error=(
                            f"Low extractable text ({chars_per_page:.1f} chars/page) or 0 paragraphs (scanned PDF?)"
                            if file_status == "low_text"
                            else None
                        ),
                    )
                )
            except Exception as exc:  # noqa: BLE001
                summaries.append(
                    FileParseSummary(
                        path=pdf_path,
                        doc_type="judgment",
                        label=citation_key,
                        chunk_count=0,
                        extracted_chars=0,
                        sample_ids=[],
                        status="error",
                        error=str(exc),
                    )
                )

    return all_chunks, summaries


def build_coverage_report(
    chunks: list[LegalChunk],
    summaries: list[FileParseSummary],
) -> CorpusCoverageReport:
    by_act: dict[str, int] = {}
    by_judgment: dict[str, int] = {}
    active_chunks = 0
    repealed_chunks = 0

    for chunk in chunks:
        key = chunk.metadata.act_or_citation
        if chunk.metadata.doc_type.value == "statute":
            by_act[key] = by_act.get(key, 0) + 1
        else:
            by_judgment[key] = by_judgment.get(key, 0) + 1

        if chunk.metadata.status == LegalStatus.REPEALED:
            repealed_chunks += 1
        else:
            active_chunks += 1

    flagged = [s for s in summaries if s.status != "ok"]
    return CorpusCoverageReport(
        by_act=dict(sorted(by_act.items())),
        by_judgment=dict(sorted(by_judgment.items())),
        active_chunks=active_chunks,
        repealed_chunks=repealed_chunks,
        flagged_files=flagged,
        missing_sections={
            act: missing for act in sorted(by_act) if (missing := find_missing_sections(act, chunks))
        },
    )


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    settings = get_settings()
    parser = argparse.ArgumentParser(
        description="Ingest Bare Act and Supreme Court judgment PDFs into Nyaya-RAG."
    )
    parser.add_argument(
        "--statutes-dir",
        type=Path,
        default=None,
        help="Directory of statute PDFs (status inferred from filename).",
    )
    parser.add_argument(
        "--active-statutes-dir",
        type=Path,
        default=None,
        help="Directory of active Bare Act PDFs (BNS, BNSS, BSA).",
    )
    parser.add_argument(
        "--repealed-statutes-dir",
        type=Path,
        default=None,
        help="Directory of repealed Bare Act PDFs (IPC, CrPC, IEA).",
    )
    parser.add_argument(
        "--judgments-dir",
        type=Path,
        default=None,
        help="Directory of Supreme Court judgment PDFs.",
    )
    parser.add_argument(
        "--crosswalk",
        type=Path,
        default=None,
        help="Optional JSON crosswalk overriding default IPC/CrPC/IEA mappings.",
    )
    parser.add_argument(
        "--persist-dir",
        type=Path,
        default=settings.nyaya_chroma_dir,
        help="ChromaDB & FTS5 persistence directory.",
    )
    parser.add_argument(
        "--collection-name",
        type=str,
        default="nyaya_rag_corpus",
        help="Target ChromaDB collection name.",
    )
    parser.add_argument(
        "--corpus-version",
        type=str,
        default="v2026.12",
        help="Corpus version tag stamped onto ingested chunks.",
    )
    parser.add_argument("--batch-size", type=int, default=128, help="Embedding & upsert batch size.")
    parser.add_argument(
        "--ocr",
        action="store_true",
        help="Attempt optional local OCR fallback (pytesseract + Pillow) on low-text/scanned PDFs.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Parse PDFs and print counts/sample IDs without writing to Chroma/FTS.",
    )
    parser.add_argument(
        "--fail-on-error",
        action="store_true",
        help="Exit non-zero if any PDF fails to parse or yields zero chunks.",
    )
    parser.add_argument(
        "--require-complete",
        action="store_true",
        help="Stop before indexing if any known Act is missing sections.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    if (
        args.statutes_dir is None
        and args.active_statutes_dir is None
        and args.repealed_statutes_dir is None
        and args.judgments_dir is None
    ):
        raise SystemExit(
            "Provide --statutes-dir, --active-statutes-dir, --repealed-statutes-dir, and/or --judgments-dir."
        )

    t0 = time.perf_counter()
    chunks, summaries = parse_directories(
        statutes_dir=args.statutes_dir,
        judgments_dir=args.judgments_dir,
        corpus_version=args.corpus_version,
        crosswalk_path=args.crosswalk,
        active_statutes_dir=args.active_statutes_dir,
        repealed_statutes_dir=args.repealed_statutes_dir,
        enable_ocr=args.ocr,
    )

    for item in summaries:
        samples = ", ".join(item.sample_ids) if item.sample_ids else "none"
        if item.status == "ok":
            print(
                f"[{item.doc_type}] {item.path.name}: {item.chunk_count} chunks "
                f"({item.chars_per_page:.1f} chars/page, sample: {samples})"
            )
        else:
            print(
                f"[{item.doc_type}][WARN:{item.status}] {item.path.name}: "
                f"{item.chunk_count} chunks ({item.chars_per_page:.1f} chars/page) — {item.error}"
            )

    coverage = build_coverage_report(chunks, summaries)
    if coverage.by_act:
        print("Statute coverage:", ", ".join(f"{k}={v}" for k, v in coverage.by_act.items()))
    if coverage.by_judgment:
        print(
            "Judgment coverage:",
            ", ".join(f"{k}={v}" for k, v in coverage.by_judgment.items()),
        )
    print(
        f"Status totals: ACTIVE={coverage.active_chunks}, REPEALED={coverage.repealed_chunks}"
    )

    for act, missing in coverage.missing_sections.items():
        print(f"[WARN:incomplete] {act} is missing {len(missing)} section(s): {format_section_ranges(missing)}")
    if args.require_complete and coverage.missing_sections:
        raise SystemExit("Stopped before indexing: some Acts are incomplete (see warnings above).")

    unique_chunks, duplicate_ids = deduplicate_chunks(chunks, corpus_version=args.corpus_version)
    if duplicate_ids:
        print(
            f"[WARN:dedup] Deduplicated {len(duplicate_ids)} repeated chunk_id(s): "
            f"{', '.join(duplicate_ids[:10])}"
        )

    chunks_indexed = 0
    if not args.dry_run and unique_chunks:
        retriever = HybridLegalRetriever(
            collection_name=args.collection_name,
            persist_directory=str(args.persist_dir),
            reranker=None,
        )
        retriever.index_chunks(
            unique_chunks,
            batch_size=args.batch_size,
            corpus_version=args.corpus_version,
            activate=True,
        )
        chunks_indexed = len(unique_chunks)

    elapsed = round(time.perf_counter() - t0, 2)
    print(
        f"Summary: files_processed={len(summaries)} flagged_files={len(coverage.flagged_files)} "
        f"chunks_parsed={len(chunks)} chunks_deduped={len(unique_chunks)} "
        f"chunks_indexed={chunks_indexed} corpus_version={args.corpus_version} "
        f"dry_run={args.dry_run} elapsed_sec={elapsed}"
    )

    if args.fail_on_error and coverage.flagged_files:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
