from __future__ import annotations

import re
from pathlib import Path

import fitz  # PyMuPDF

from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus
from app.ingestion.statute_parser import disambiguate_chunk_ids


class JudgmentParser:
    """Parses court judgment PDFs into paragraph-level chunks (e.g., 2020_INSC_453_PARA_73)."""

    # Handles [73], (73), 73., 73), and optional indentation
    PARA_PATTERN = re.compile(
        r"(?m)^\s*(?:\[(?P<bracket_num>\d+)\]|\((?P<paren_num>\d+)\)|(?P<dot_num>\d+)[.)])\s+"
    )
    RUNNING_HEADER_FOOTER_PATTERN = re.compile(
        r"^(?:"
        r"\d+"
        r"|Page\s+\d+(?:\s*(?:of|/)\s*\d+)?"
        r"|(?:p\.?\s*)?\d+\s+of\s+\d+"
        r"|SUPREME\s+COURT\s+REPORTS.*"
        r"|REPORTABLE|NON-REPORTABLE"
        r"|\[?\d{4}\]?\s*\d+\s+S\.?\s*C\.?\s*R\..*"
        r"|Neutral\s+Citation\s*(?:No\.?)?\s*:?\s*\d{4}[_: ]INSC[_: ]\d+.*"
        r"|Signature\s+Not\s+Verified.*"
        r"|Digitally\s+signed\s+by.*"
        r"|Electronically\s+signed.*"
        r"|QR\s*Code.*"
        r")$",
        re.IGNORECASE,
    )

    def __init__(
        self,
        neutral_citation: str,
        case_title: str,
        year: int,
        court: str = "Supreme Court of India",
        min_paragraph_chars: int = 80,
    ) -> None:
        # Accept the canonical forms ``YYYY INSC NNN`` and ``YYYY:INSC:NNN``
        # (as well as underscore-separated filenames), but always emit one ID.
        normalized_space = re.sub(r"[_:]+", " ", neutral_citation.upper()).strip()
        normalized_space = re.sub(r"\s+", " ", normalized_space)
        citation_match = re.fullmatch(r"(\d{4})\s+([A-Z]+)\s+(\d+)", normalized_space)
        if citation_match:
            normalized_space = " ".join(citation_match.groups())
        self.display_citation = normalized_space
        self.neutral_citation = self.display_citation.replace(" ", "_")
        self.case_title = case_title
        self.year = year
        self.court = court
        self.min_paragraph_chars = min_paragraph_chars

    NEUTRAL_CITATION_TEXT_PATTERN = re.compile(
        r"\b(?P<year>\d{4})[: ](?P<court>INSC|SCC|SC)[: ](?P<num>\d+)\b",
        re.IGNORECASE,
    )
    CASE_TITLE_TEXT_PATTERN = re.compile(
        r"(?m)^\s*(?P<title>[A-Z][^\n]{2,120}\s+(?:v\.|vs\.?|versus)\s+[^\n]{2,120})\s*$",
        re.IGNORECASE,
    )
    MULTILINE_VERSUS_TITLE_PATTERN = re.compile(
        r"(?im)^\s*(?P<app>[A-Z][^\n]{2,120})\s*\n\s*(?:v\.|vs\.?|versus)\s*\n\s*(?P<resp>[A-Z][^\n]{2,120})\s*$"
    )
    MULTILINE_PARTY_PATTERN = re.compile(
        r"(?im)^\s*(?P<app>[A-Z][^\n]{2,100}?)\s*(?:…|\.\.\.)?\s*APPELLANT(?:\(S\))?\s*\n"
        r"\s*(?:VERSUS|V\.|VS\.?)\s*\n"
        r"\s*(?P<resp>[A-Z][^\n]{2,100}?)\s*(?:…|\.\.\.)?\s*RESPONDENT(?:\(S\))?\s*$"
    )

    @classmethod
    def extract_header_metadata(cls, text: str) -> tuple[str | None, str | None, int | None]:
        """Extracts (neutral_citation, case_title, year) from judgment front-matter text."""
        head = text[:4000]
        citation: str | None = None
        year: int | None = None
        cit_match = cls.NEUTRAL_CITATION_TEXT_PATTERN.search(head)
        if cit_match is not None:
            year = int(cit_match.group("year"))
            citation = f"{year} {cit_match.group('court').upper()} {cit_match.group('num')}"

        title: str | None = None
        party_match = cls.MULTILINE_PARTY_PATTERN.search(head)
        if party_match is not None:
            app = re.sub(r"\s+", " ", party_match.group("app")).strip(" .…")
            resp = re.sub(r"\s+", " ", party_match.group("resp")).strip(" .…")
            title = f"{app.title()} v. {resp.title()}"
        else:
            vs_match = cls.MULTILINE_VERSUS_TITLE_PATTERN.search(head)
            if vs_match is not None:
                app = re.sub(r"\s+", " ", vs_match.group("app")).strip()
                resp = re.sub(r"\s+", " ", vs_match.group("resp")).strip()
                title = f"{app.title()} v. {resp.title()}"
            else:
                title_match = cls.CASE_TITLE_TEXT_PATTERN.search(head)
                if title_match is not None:
                    title = re.sub(r"\s+", " ", title_match.group("title")).strip()
        return citation, title, year

    def extract_clean_text_with_stats(self, pdf_path: Path) -> tuple[str, int]:
        doc = fitz.open(pdf_path)
        pages_text: list[str] = []
        page_count = len(doc)

        for page in doc:
            raw_page = page.get_text("text")
            kept_lines = [
                line
                for line in raw_page.splitlines()
                if not self.RUNNING_HEADER_FOOTER_PATTERN.match(line.strip())
            ]
            pages_text.append("\n".join(kept_lines))

        doc.close()
        raw_text = "\n".join(pages_text)
        raw_text = re.sub(r"-\n([a-z])", r"\1", raw_text)
        return raw_text, page_count

    def extract_clean_text(self, pdf_path: Path) -> str:
        clean_text, _ = self.extract_clean_text_with_stats(pdf_path)
        return clean_text

    def parse_pdf(self, pdf_path: Path) -> list[LegalChunk]:
        clean_text = self.extract_clean_text(pdf_path)
        return self.parse_text(clean_text)

    def _base_aliases(self, extra: str | None = None) -> list[str]:
        colon_variant = self.display_citation.replace(" ", ":")
        aliases = [
            self.display_citation,
            colon_variant,
            self.neutral_citation,
            self.case_title,
        ]
        if extra:
            aliases.append(extra)
        return list(dict.fromkeys(aliases))

    _REPORTER_FOLLOW_RE = re.compile(
        r"^(?:\d+\s+)?(?:SCC|SCR|INSC|AIR|SCALE|Cri\.?\s*L\.?\s*J\.?|MLJ)\b",
        re.IGNORECASE,
    )

    def parse_text(self, text: str) -> list[LegalChunk]:
        chunks: list[LegalChunk] = []
        raw_matches = list(self.PARA_PATTERN.finditer(text))
        matches: list[re.Match[str]] = []
        for match in raw_matches:
            para_str = (
                match.group("bracket_num")
                or match.group("paren_num")
                or match.group("dot_num")
            )
            if not para_str:
                continue
            para_int = int(para_str)
            # Exclude 4-digit citation years (e.g. [2018] 2 SCC 801, (2005) 3 SCC 601)
            if para_int <= 0 or para_int >= 1800:
                continue
            if self._REPORTER_FOLLOW_RE.match(text[match.end() : match.end() + 32].lstrip()):
                continue
            matches.append(match)

        # Capture front-matter (caption, bench, date) before the first numbered paragraph
        if matches and matches[0].start() > 0:
            front_matter = re.sub(r"\s+", " ", text[: matches[0].start()]).strip()
            if len(front_matter) >= 20:
                header_id = f"{self.neutral_citation}_HEADER_META"
                anchor = f"[Citation: {self.display_citation} | Case: {self.case_title} | Header Meta]"
                chunks.append(
                    LegalChunk(
                        chunk_id=header_id,
                        text=f"{anchor} {front_matter}",
                        metadata=ChunkMetadata(
                            doc_type=DocumentType.JUDGMENT,
                            status=LegalStatus.ACTIVE,
                            act_or_citation=self.neutral_citation,
                            section_or_para="HEADER_META",
                            parent_heading=self.case_title,
                            year=self.year,
                            court=self.court,
                            search_aliases=self._base_aliases(header_id),
                        ),
                    )
                )

        raw_paras: list[tuple[str, str]] = []
        for idx, match in enumerate(matches):
            para_num = (
                match.group("bracket_num")
                or match.group("paren_num")
                or match.group("dot_num")
            )
            if not para_num:
                continue

            start_pos = match.end()
            end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(text)
            para_body = re.sub(r"\s+", " ", text[start_pos:end_pos]).strip()
            if para_body:
                raw_paras.append((para_num, para_body))

        # Merge ultra-short transitional lines (< min_paragraph_chars) into adjacent substantive paragraph
        merged_paras: list[tuple[str, str]] = []
        pending_short: list[tuple[str, str]] = []

        for para_num, para_body in raw_paras:
            if len(para_body) < self.min_paragraph_chars:
                if merged_paras:
                    prev_num, prev_body = merged_paras[-1]
                    merged_paras[-1] = (prev_num, f"{prev_body} {para_body}".strip())
                else:
                    pending_short.append((para_num, para_body))
                continue

            if pending_short:
                prefix_text = " ".join(txt for _, txt in pending_short)
                para_body = f"{prefix_text} {para_body}".strip()
                pending_short.clear()
            merged_paras.append((para_num, para_body))

        if pending_short and not merged_paras:
            first_num = pending_short[0][0]
            merged_paras.append((first_num, " ".join(txt for _, txt in pending_short).strip()))

        for para_num, para_body in merged_paras:
            chunk_id = f"{self.neutral_citation}_PARA_{para_num}"
            anchor = (
                f"[Citation: {self.display_citation} | Case: {self.case_title} | Para {para_num}]"
            )
            chunks.append(
                LegalChunk(
                    chunk_id=chunk_id,
                    text=f"{anchor} {para_body}",
                    metadata=ChunkMetadata(
                        doc_type=DocumentType.JUDGMENT,
                        status=LegalStatus.ACTIVE,
                        act_or_citation=self.neutral_citation,
                        section_or_para=para_num,
                        parent_heading=self.case_title,
                        year=self.year,
                        court=self.court,
                        search_aliases=self._base_aliases(f"Para {para_num}"),
                    ),
                )
            )

        return disambiguate_chunk_ids(chunks)
