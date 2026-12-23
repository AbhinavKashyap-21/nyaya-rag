from __future__ import annotations

import bisect
import re
from pathlib import Path

import fitz  # PyMuPDF

from app.ingestion.crosswalk import build_link_index, load_crosswalk_rows
from app.ingestion.schemas import ChunkMetadata, DocumentType, LegalChunk, LegalStatus
from app.ingestion.statute_layout import UNTITLED, extract_structured_text

_ACT_DISPLAY_NAMES: dict[str, str] = {
    "BNS": "Bharatiya Nyaya Sanhita",
    "BNSS": "Bharatiya Nagarik Suraksha Sanhita",
    "BSA": "Bharatiya Sakshya Adhiniyam",
    "IPC": "Indian Penal Code",
    "CRPC": "Code of Criminal Procedure",
    "IEA": "Indian Evidence Act",
}

CORE_CRIMINAL_CROSSWALK: dict[str, list[str]] = build_link_index(load_crosswalk_rows())


# Last numbered section of each Act, and numbers repealed so long ago that no text survives.
_SECTION_TOTALS: dict[str, int] = {
    "BNS_2023": 358,
    "BNSS_2023": 531,
    "BSA_2023": 170,
    "IPC_1860": 511,
    "CRPC_1973": 484,
    "IEA_1872": 167,
}
_REPEALED_WITHOUT_TEXT: dict[str, frozenset[int]] = {"IPC_1860": frozenset(range(161, 166))}


def find_missing_sections(act_code: str, chunks: list[LegalChunk]) -> list[int]:
    """Lists section numbers the Act has but the parsed chunks do not."""
    total = _SECTION_TOTALS.get(act_code)
    if total is None:
        return []
    found = {
        int(match.group(1))
        for chunk in chunks
        if chunk.metadata.act_or_citation == act_code
        and (match := re.match(r"(\d+)", chunk.metadata.section_or_para)) is not None
    }
    skipped = _REPEALED_WITHOUT_TEXT.get(act_code, frozenset())
    return [n for n in range(1, total + 1) if n not in found and n not in skipped]


def _format_act_label(act_code: str) -> str:
    parts = act_code.upper().split("_")
    short = parts[0]
    year = parts[1] if len(parts) > 1 else ""
    full = _ACT_DISPLAY_NAMES.get(short)
    if full and year:
        return f"Act: {full} ({short} {year})"
    return f"Act: {act_code.replace('_', ' ')}"


def _format_crosswalk_ref(chunk_id: str) -> str:
    m = re.match(
        r"^([A-Z]+)_(\d{4})_SEC_([A-Z0-9]+)(?:_SUB_([A-Z0-9]+))?",
        chunk_id.upper(),
    )
    if m is None:
        return chunk_id
    act, year, sec, sub = m.groups()
    sec_str = f"Sec. {sec}({sub})" if sub else f"Sec. {sec}"
    return f"{act} {year} {sec_str}"


def _crosswalk_search_aliases(chunk_id: str) -> list[str]:
    m = re.match(
        r"^([A-Z]+)_(\d{4})_SEC_([A-Z0-9]+)(?:_SUB_([A-Z0-9]+))?",
        chunk_id.upper(),
    )
    if m is None:
        return []
    act, _year, sec, sub = m.groups()
    if sub:
        return [f"{sec}({sub}) {act}", f"{act} {sec}({sub})", f"{act} {sec}"]
    return [f"{sec} {act}", f"{act} {sec}"]


def _split_into_windows(text: str, max_chars: int) -> list[str]:
    """Splits long text at line breaks into pieces of about ``max_chars``."""
    windows: list[str] = []
    current: list[str] = []
    size = 0
    for line in text.splitlines():
        if current and size + len(line) > max_chars:
            windows.append("\n".join(current))
            current, size = [], 0
        current.append(line)
        size += len(line) + 1
    if any(line.strip() for line in current):
        windows.append("\n".join(current))
    return windows


def disambiguate_chunk_ids(chunks: list[LegalChunk]) -> list[LegalChunk]:
    """Ensures distinct chunks never collide on chunk_id while dropping exact text duplicates."""
    seen_texts: dict[str, set[str]] = {}
    counts: dict[str, int] = {}
    result: list[LegalChunk] = []

    for chunk in chunks:
        base_id = chunk.chunk_id
        norm_text = re.sub(r"\s+", " ", chunk.text).strip()
        if base_id not in counts:
            counts[base_id] = 1
            seen_texts[base_id] = {norm_text}
            result.append(chunk)
            continue

        if norm_text in seen_texts[base_id]:
            continue

        counts[base_id] += 1
        seen_texts[base_id].add(norm_text)
        unique_id = f"{base_id}_V{counts[base_id]}"
        result.append(chunk.model_copy(update={"chunk_id": unique_id}))

    return result


class StatuteParser:
    """Parses Indian statutory PDFs into deterministic section/subsection chunks."""

    # Matches section headers like: "318. Cheating.—(1) Whoever..." or "  35. When police may arrest..."
    SECTION_PATTERN = re.compile(
        r"(?m)^\s*(?P<sec_num>\d+[A-Z]?)\.\s+(?P<title>[^.—–\n]+)"
        r"(?:\.[—–-]+|[—–-]+|\n\s*[.—–-]+)\s*(?P<body>.*)"
    )
    # One line per section, as statute_layout writes it. The title may hold periods ("“Year”. “Month”").
    CANONICAL_SECTION_PATTERN = re.compile(
        r"(?m)^(?P<sec_num>\d{1,3}[A-Z]{0,2})\.[ ](?P<title>[^\n—]{2,400}?)\.—(?P<body>.*)$"
    )
    # "[Trade Mark.] Rep. by the Trade and Merchandise Marks Act, 1958..."
    OMITTED_SECTION_PATTERN = re.compile(
        r"^\[?(?P<title>[^\]]{3,220})\]\s*[.—–]*\s*(?:Rep|Omitted)\b", re.DOTALL
    )
    STATE_AMENDMENT_PATTERN = re.compile(r"(?im)^\s*\[?\s*STATE\s+AMENDMENTS?\b")
    # Matches subsection boundaries like "(1) ", "(2) " at start of line or after newline
    WINDOW_CHARS = 1800
    SUBSECTION_PATTERN = re.compile(r"(?:^|\n)\s*\[?\((?P<sub_num>\d+[A-Za-z]{0,2})\)\s*")
    CHAPTER_PATTERN = re.compile(r"(?m)^(CHAPTER\s+[IVX0-9]+(?:\s*[:—–-]\s*|\s+)[^\n]+)")
    CLAUSE_SPLIT_PATTERN = re.compile(
        r"(?m)(?:^|\n)\s*(?P<kind>Provided\s+that|Explanation(?:\s*\d+)?\.?|Illustration(?:\s*\([a-z0-9]+\))?\.?)\b",
        re.IGNORECASE,
    )
    TOC_HEADER_PATTERN = re.compile(
        r"(?im)^\s*ARRANGEMENT\s+OF\s+(?:CLAUSES|SECTIONS)\b",
    )
    ENACTED_START_PATTERN = re.compile(
        r"(?im)^\s*(?:CHAPTER\s+[IVX0-9]+\b|BE\s+it\s+enacted\s+by\s+Parliament|An\s+Act\s+to\s+)"
    )
    SCHEDULE_HEADING_PATTERN = re.compile(
        r"(?m)^\s*(?:THE\s+)?(?:FIRST\s+|SECOND\s+)?SCHEDULE\s*$"
    )
    SCHEDULE_PART_PATTERN = re.compile(
        r"(?im)^\s*PART\s+(?P<part>[A-Z0-9]+)\s*(?:[.—–:-]+\s*(?P<title>[^\n]*))?$"
    )
    RUNNING_HEADER_FOOTER_PATTERN = re.compile(
        r"^(?:"
        r"\d+"
        r"|\d+/\d+"
        r"|\d{1,2}/\d{1,2}/\d{4}"
        r"|https?://\S+"
        r"|Page\s+\d+(?:\s+of\s+\d+)?"
        r"|P\s*a\s*g\s*e\s*\|\s*\d+"
        r"|HomePage"
        r"|Sections"
        r"|THE\s+GAZETTE\s+OF\s+INDIA(?:\s+EXTRAORDINARY)?"
        r"|EXTRAORDINARY"
        r"|PART\s+[IVX]+[\s—–-]*Section\s+\d+"
        r"|SEC\.\s*\d+\]\s*THE\s+GAZETTE\s+OF\s+INDIA.*"
        r")$",
        re.IGNORECASE,
    )
    ENACTED_SEC1_PATTERN = re.compile(
        r"(?im)^\s*1\.\s*(?:[^\n—]{2,120}\.—)?\(1\)\s+This\s+(?:Act|Sanhita|Adhiniyam)\s+may\s+be\s+called\b"
    )
    MARGINAL_SEC1_PATTERN = re.compile(
        r"(?im)^\s*1\.\s*\(1\)\s+This\s+(?:Act|Sanhita|Adhiniyam)\s+may\s+be\s+called\b"
    )
    BE_IT_ENACTED_PATTERN = re.compile(
        r"(?im)^\s*(?:BE\s+it\s+enacted\s+by\s+Parliament|Preamble\.\s*—\s*WHEREAS|It\s+is\s+hereby\s+enacted)"
    )
    MARGINAL_SECTION_PATTERN = re.compile(
        r"(?m)^\s*(?P<sec_num>\d+[A-Z]?)\.\s+(?P<body>(?:\(\d+[a-z]?\)\s+|[A-Z]).*)"
    )
    NAMED_SECTION_PATTERN = re.compile(
        r"(?m)^\s*Section\s+(?P<sec_num>\d+[A-Z]?)(?:\s*[–—-]\s*|\s{2,})(?P<title>[^\n]+)$"
    )

    def __init__(
        self,
        act_code: str,
        year: int,
        status: LegalStatus = LegalStatus.ACTIVE,
        crosswalk: dict[str, list[str]] | None = None,
        long_clause_threshold: int = 1200,
    ) -> None:
        self.act_code = act_code.upper()
        self.year = year
        self.status = status
        merged_crosswalk = {k: list(v) for k, v in CORE_CRIMINAL_CROSSWALK.items()}
        if crosswalk:
            merged_crosswalk.update(crosswalk)
        self.crosswalk = merged_crosswalk
        self.long_clause_threshold = long_clause_threshold

    def extract_clean_text_with_stats(self, pdf_path: Path) -> tuple[str, int]:
        """Extracts text with one canonical header line per section; returns (text, page_count)."""
        doc = fitz.open(pdf_path)
        page_count = len(doc)
        raw_text = extract_structured_text(
            doc,
            lambda line: self.RUNNING_HEADER_FOOTER_PATTERN.match(line) is not None,
        )
        doc.close()
        raw_text = re.sub(r"-\n([a-z])", r"\1", raw_text)
        return raw_text, page_count

    def extract_clean_text(self, pdf_path: Path) -> str:
        """Extracts full-page text via PyMuPDF and strips running Gazette headers/footers."""
        clean_text, _ = self.extract_clean_text_with_stats(pdf_path)
        return clean_text

    def parse_pdf(self, pdf_path: Path) -> list[LegalChunk]:
        clean_text = self.extract_clean_text(pdf_path)
        return self.parse_text(clean_text)

    def _strip_arrangement_of_clauses(self, text: str) -> str:
        # Prefer jumping directly to enacted Section 1.(1) when present (skips both TOC & comparison tables)
        sec1_match = self.ENACTED_SEC1_PATTERN.search(text)
        if sec1_match is not None:
            lookback_start = max(0, sec1_match.start() - 400)
            prefix = text[lookback_start : sec1_match.start()]
            chap_matches = list(self.CHAPTER_PATTERN.finditer(prefix))
            if chap_matches:
                return text[lookback_start + chap_matches[-1].start() :]
            # Include the marginal title line immediately above "1. (1)"
            lines_before = prefix.splitlines()
            if len(lines_before) >= 2:
                title_offset = len("\n".join(lines_before[:-1])) + 1
                return text[lookback_start + title_offset :]
            return text[sec1_match.start() :]

        toc_match = self.TOC_HEADER_PATTERN.search(text)
        if toc_match is None:
            return text
        after_toc = text[toc_match.end() :]
        be_enacted = self.BE_IT_ENACTED_PATTERN.search(after_toc)
        if be_enacted is not None:
            return after_toc[be_enacted.start() :]
        enacted_match = self.ENACTED_START_PATTERN.search(after_toc)
        if enacted_match is not None:
            return after_toc[enacted_match.start() :]
        # Fallback: locate the first enacted section header with an em-dash/dash
        sec_match = self.SECTION_PATTERN.search(after_toc)
        if sec_match is not None:
            return after_toc[sec_match.start() :]
        return text

    def _split_schedule(self, text: str) -> tuple[str, str]:
        sched_match = self.SCHEDULE_HEADING_PATTERN.search(text)
        if sched_match is None:
            return text, ""
        return text[: sched_match.start()].strip(), text[sched_match.start() :].strip()

    def _parse_schedule(self, schedule_text: str) -> list[LegalChunk]:
        if not schedule_text.strip():
            return []
        part_matches = list(self.SCHEDULE_PART_PATTERN.finditer(schedule_text))
        status_suffix = "_REPEALED" if self.status == LegalStatus.REPEALED else ""
        act_short = self.act_code.split("_")[0]
        chunks: list[LegalChunk] = []

        if not part_matches:
            windows = _split_into_windows(schedule_text, self.WINDOW_CHARS)
            for number, window in enumerate(windows, start=1):
                part = f"_{number}" if len(windows) > 1 else ""
                chunk_id = f"{self.act_code}_SCHEDULE{part}{status_suffix}"
                anchor = (
                    f"[{_format_act_label(self.act_code)} | Schedule | "
                    f"Status: {self.status.value.upper()}]"
                )
                window_text = re.sub(r"\s+", " ", window).strip()
                chunks.append(
                    LegalChunk(
                        chunk_id=chunk_id,
                        text=f"{anchor} {window_text}",
                        metadata=ChunkMetadata(
                            doc_type=DocumentType.STATUTE,
                            status=self.status,
                            act_or_citation=self.act_code,
                            section_or_para="SCHEDULE",
                            parent_heading="Schedule",
                            year=self.year,
                            search_aliases=[f"{act_short} Schedule", "Schedule", chunk_id],
                        ),
                    )
                )
            return chunks

        for idx, pm in enumerate(part_matches):
            part_code = pm.group("part").strip().upper()
            part_title = (pm.group("title") or "").strip()
            p_start = pm.end()
            p_end = part_matches[idx + 1].start() if idx + 1 < len(part_matches) else len(schedule_text)
            part_body = re.sub(r"\s+", " ", schedule_text[p_start:p_end]).strip()
            heading = f"Schedule Part {part_code}" + (f" — {part_title}" if part_title else "")
            chunk_id = f"{self.act_code}_SCHEDULE_PART_{part_code}{status_suffix}"
            anchor = (
                f"[{_format_act_label(self.act_code)} | {heading} | "
                f"Status: {self.status.value.upper()}]"
            )
            chunks.append(
                LegalChunk(
                    chunk_id=chunk_id,
                    text=f"{anchor} {part_body}".strip(),
                    metadata=ChunkMetadata(
                        doc_type=DocumentType.STATUTE,
                        status=self.status,
                        act_or_citation=self.act_code,
                        section_or_para=f"SCHEDULE_PART_{part_code}",
                        parent_heading=heading,
                        year=self.year,
                        search_aliases=[
                            f"{act_short} Schedule Part {part_code}",
                            f"Schedule Part {part_code}",
                            chunk_id,
                        ],
                    ),
                )
            )
        return chunks

    def parse_text(self, text: str) -> list[LegalChunk]:
        chunks: list[LegalChunk] = []
        clean_input = text.replace("\xa0", " ").replace("\xad", "")
        stripped_text = self._strip_arrangement_of_clauses(clean_input)
        body_text, schedule_text = self._split_schedule(stripped_text)

        # India Code PDFs occasionally wrap a section number onto its own line
        # before the title (for example, ``1.\nShort title.—``). Join only
        # that unambiguous header shape; preserve all other line boundaries for
        # subsection and proviso detection.
        normalized_text = re.sub(
            r"(?m)^\s*(\d+[A-Z]?)\.\s*\n\s*(?=[A-Z][^\n]{1,180}[.—–-])",
            r"\1. ",
            body_text,
        )
        canonical = self._in_section_order(
            list(self.CANONICAL_SECTION_PATTERN.finditer(normalized_text))
        )
        matches = list(self.SECTION_PATTERN.finditer(normalized_text))
        uses_canonical = len(canonical) >= max(3, len(matches))
        if uses_canonical:
            matches = canonical
        chapters = [
            (m.start(), re.sub(r"\s+", " ", m.group(1)).strip())
            for m in self.CHAPTER_PATTERN.finditer(normalized_text)
        ]

        # If inline Gazette headers ("1. Title.—...") didn't match, try Manupatra "Section N - Title" or marginal layout
        named_matches = list(self.NAMED_SECTION_PATTERN.finditer(normalized_text))
        if len(named_matches) > len(matches) and len(named_matches) >= 3:
            named_chunks = self._parse_named_sections(normalized_text, named_matches, chapters)
            if schedule_text:
                named_chunks.extend(self._parse_schedule(schedule_text))
            return disambiguate_chunk_ids(named_chunks)

        if not uses_canonical and (
            not matches or self.MARGINAL_SEC1_PATTERN.search(normalized_text) is not None
        ):
            marginal_chunks = self._parse_marginal_sections(normalized_text, chapters)
            if len(marginal_chunks) > len(matches):
                if schedule_text:
                    marginal_chunks.extend(self._parse_schedule(schedule_text))
                return disambiguate_chunk_ids(marginal_chunks)

        for idx, match in enumerate(matches):
            sec_num = match.group("sec_num").strip()
            sec_title = match.group("title").strip()
            sec_pos = match.start()
            chapter_label: str | None = None
            for chap_pos, chap_text in chapters:
                if chap_pos <= sec_pos:
                    chapter_label = chap_text
                else:
                    break

            start_pos = match.end()
            end_pos = matches[idx + 1].start() if idx + 1 < len(matches) else len(normalized_text)
            next_chapter = next((pos for pos, _ in chapters if start_pos <= pos < end_pos), end_pos)
            full_section_body = (
                match.group("body") + "\n" + normalized_text[start_pos:next_chapter]
            ).strip()
            if sec_title == UNTITLED:
                sec_title = self._title_from_arrangement(clean_input, sec_num) or UNTITLED
                omitted = self.OMITTED_SECTION_PATTERN.match(full_section_body)
                if omitted is not None:
                    sec_title = re.sub(r"\s+", " ", omitted.group("title")).strip(" .")
            chunks.extend(
                self._split_section(sec_num, sec_title, full_section_body, chapter_label)
            )

        if schedule_text:
            chunks.extend(self._parse_schedule(schedule_text))

        return disambiguate_chunk_ids(chunks)

    @staticmethod
    def _section_key(sec_num: str) -> tuple[int, str]:
        match = re.match(r"^(\d+)([A-Za-z]*)$", sec_num)
        return (int(match.group(1)), match.group(2).upper()) if match else (0, "")

    @classmethod
    def _in_section_order(
        cls, matches: list[re.Match[str]], group: str = "sec_num"
    ) -> list[re.Match[str]]:
        """Keeps the longest strictly increasing run of section (or subsection) numbers.

        An Act numbers its provisions in order, so anything outside that run is a stray numbered
        line or a wrapped cross-reference rather than a provision.
        """
        tail_keys: list[tuple[int, str]] = []
        tail_idx: list[int] = []
        previous: list[int] = [-1] * len(matches)
        for idx, match in enumerate(matches):
            key = cls._section_key(match.group(group))
            slot = bisect.bisect_left(tail_keys, key)
            previous[idx] = tail_idx[slot - 1] if slot > 0 else -1
            if slot == len(tail_keys):
                tail_keys.append(key)
                tail_idx.append(idx)
            else:
                tail_keys[slot] = key
                tail_idx[slot] = idx
        kept: list[re.Match[str]] = []
        cursor = tail_idx[-1] if tail_idx else -1
        while cursor >= 0:
            kept.append(matches[cursor])
            cursor = previous[cursor]
        kept.reverse()
        return kept

    @classmethod
    def _in_subsection_order(cls, matches: list[re.Match[str]]) -> list[re.Match[str]]:
        """Drops cross-references such as "sub-section / (1)" that wrapped onto a new line."""
        candidates = [
            m
            for m in matches
            if re.search(r"(?:section|clause)s?\s*$", m.string[: m.start()][-40:], re.I) is None
        ]
        return cls._in_section_order(candidates, group="sub_num")

    @staticmethod
    def _title_from_arrangement(text: str, sec_num: str) -> str | None:
        """Looks up a section's title in the arrangement of sections at the front of the Act."""
        match = re.search(
            rf"(?m)^\s*{re.escape(sec_num)}\.\s*\n?\s*(?P<title>[A-Z][^\n]{{3,160}}?)\.?\s*$", text
        )
        return match.group("title").strip() if match is not None else None

    @staticmethod
    def _sec_base_int(sec_num: str) -> int:
        digits = re.match(r"^(\d+)", sec_num)
        return int(digits.group(1)) if digits else 0

    def _extract_marginal_title(self, text: str, sec_start: int) -> str:
        prefix = text[max(0, sec_start - 260) : sec_start]
        lines = [ln.strip() for ln in prefix.splitlines() if ln.strip()]
        if not lines:
            return "Provision"
        candidate = lines[-1]
        if self.CHAPTER_PATTERN.match(candidate) or re.match(r"^PART\s+[IVX]+$", candidate, re.I):
            return "Provision"
        candidate = re.sub(r"^\d+\.\s*", "", candidate).rstrip(".—–- ").strip()
        return candidate if 2 <= len(candidate) <= 180 else "Provision"

    def _parse_named_sections(
        self,
        normalized_text: str,
        named_matches: list[re.Match[str]],
        chapters: list[tuple[int, str]],
    ) -> list[LegalChunk]:
        chunks: list[LegalChunk] = []
        for idx, match in enumerate(named_matches):
            sec_num = match.group("sec_num").strip()
            sec_title = re.sub(r"\s+", " ", match.group("title")).strip()
            sec_pos = match.start()
            chapter_label: str | None = None
            for chap_pos, chap_text in chapters:
                if chap_pos <= sec_pos:
                    chapter_label = chap_text
                else:
                    break
            start_pos = match.end()
            end_pos = (
                named_matches[idx + 1].start()
                if idx + 1 < len(named_matches)
                else len(normalized_text)
            )
            full_section_body = normalized_text[start_pos:end_pos].strip()
            chunks.extend(
                self._split_section(sec_num, sec_title, full_section_body, chapter_label)
            )
        return chunks

    def _parse_marginal_sections(
        self,
        normalized_text: str,
        chapters: list[tuple[int, str]],
    ) -> list[LegalChunk]:
        raw_matches = list(self.MARGINAL_SECTION_PATTERN.finditer(normalized_text))
        if not raw_matches:
            return []

        # Filter to monotonically increasing section numbers to ignore numbered illustrations/lists
        filtered: list[re.Match[str]] = []
        prev_num = 0
        for m in raw_matches:
            num_val = self._sec_base_int(m.group("sec_num"))
            if num_val == 0:
                continue
            if not filtered:
                if num_val <= 5:
                    filtered.append(m)
                    prev_num = num_val
            elif prev_num <= num_val <= prev_num + 5:
                filtered.append(m)
                prev_num = num_val

        chunks: list[LegalChunk] = []
        for idx, match in enumerate(filtered):
            sec_num = match.group("sec_num").strip()
            sec_title = self._extract_marginal_title(normalized_text, match.start())
            sec_pos = match.start()
            chapter_label: str | None = None
            for chap_pos, chap_text in chapters:
                if chap_pos <= sec_pos:
                    chapter_label = chap_text
                else:
                    break

            start_pos = match.end()
            end_pos = filtered[idx + 1].start() if idx + 1 < len(filtered) else len(normalized_text)
            full_section_body = (match.group("body") + "\n" + normalized_text[start_pos:end_pos]).strip()
            chunks.extend(
                self._split_section(sec_num, sec_title, full_section_body, chapter_label)
            )
        return chunks

    def _split_section(
        self,
        sec_num: str,
        sec_title: str,
        body: str,
        chapter_label: str | None = None,
    ) -> list[LegalChunk]:
        amendment = self.STATE_AMENDMENT_PATTERN.search(body)
        if amendment is not None and amendment.start() > 0:
            # State amendments restate subsection numbers, so they must not be read as this section's.
            central = self._split_section(
                sec_num, sec_title, body[: amendment.start()].strip(), chapter_label
            )
            suffix = "_REPEALED" if self.status == LegalStatus.REPEALED else ""
            pieces = _split_into_windows(body[amendment.start() :], self.WINDOW_CHARS)
            return central + [
                self._build_chunk(
                    chunk_id=f"{self.act_code}_SEC_{sec_num}_STATE_AMENDMENTS_{n}{suffix}",
                    sec_num=sec_num,
                    sub_num=None,
                    section_label=sec_num,
                    sec_title=f"{sec_title} (State amendments)",
                    content=piece,
                    chapter_label=chapter_label,
                )
                for n, piece in enumerate(pieces, start=1)
            ]

        sub_matches = self._in_subsection_order(list(self.SUBSECTION_PATTERN.finditer(body)))
        status_suffix = "_REPEALED" if self.status == LegalStatus.REPEALED else ""

        if not sub_matches:
            chunk_id = f"{self.act_code}_SEC_{sec_num}{status_suffix}"
            return self._build_with_long_clauses(
                parent_id=chunk_id,
                sec_num=sec_num,
                sub_num=None,
                section_label=sec_num,
                sec_title=sec_title,
                body=body,
                chapter_label=chapter_label,
            )

        chunks: list[LegalChunk] = []
        if sub_matches[0].start() > 0:
            preamble = body[: sub_matches[0].start()].strip()
            if len(preamble) >= 20:
                first_sub = sub_matches[0].group("sub_num")
                pre_sub = "1" if first_sub == "2" else "PRE"
                pre_id = f"{self.act_code}_SEC_{sec_num}_SUB_{pre_sub}{status_suffix}"
                chunks.extend(
                    self._build_with_long_clauses(
                        parent_id=pre_id,
                        sec_num=sec_num,
                        sub_num=pre_sub,
                        section_label=f"{sec_num}({pre_sub})",
                        sec_title=sec_title,
                        body=preamble,
                        chapter_label=chapter_label,
                    )
                )

        for idx, sub_match in enumerate(sub_matches):
            sub_num = sub_match.group("sub_num")
            sub_start = sub_match.start()
            sub_end = sub_matches[idx + 1].start() if idx + 1 < len(sub_matches) else len(body)
            sub_text = body[sub_start:sub_end].strip()

            chunk_id = f"{self.act_code}_SEC_{sec_num}_SUB_{sub_num}{status_suffix}"
            chunks.extend(
                self._build_with_long_clauses(
                    parent_id=chunk_id,
                    sec_num=sec_num,
                    sub_num=sub_num,
                    section_label=f"{sec_num}({sub_num})",
                    sec_title=sec_title,
                    body=sub_text,
                    chapter_label=chapter_label,
                )
            )

        return chunks

    def _build_with_long_clauses(
        self,
        *,
        parent_id: str,
        sec_num: str,
        sub_num: str | None,
        section_label: str,
        sec_title: str,
        body: str,
        chapter_label: str | None,
    ) -> list[LegalChunk]:
        clause_matches = list(self.CLAUSE_SPLIT_PATTERN.finditer(body))
        if not clause_matches:
            return [
                self._build_chunk(
                    chunk_id=parent_id,
                    sec_num=sec_num,
                    sub_num=sub_num,
                    section_label=section_label,
                    sec_title=sec_title,
                    content=body,
                    chapter_label=chapter_label,
                )
            ]

        primary_parts: list[str] = [body[: clause_matches[0].start()].strip()]
        child_chunks: list[LegalChunk] = []
        proviso_idx = 0
        explanation_idx = 0

        for idx, cm in enumerate(clause_matches):
            c_start = cm.start()
            c_end = clause_matches[idx + 1].start() if idx + 1 < len(clause_matches) else len(body)
            clause_text = body[c_start:c_end].strip()
            kind_lower = cm.group("kind").lower()

            # Split only long provisos/explanations; keep short clauses & illustrations attached
            if len(clause_text) > self.long_clause_threshold and (
                "provided" in kind_lower or "explanation" in kind_lower
            ):
                if "provided" in kind_lower:
                    proviso_idx += 1
                    child_id = f"{parent_id}_PROVISO_{proviso_idx}"
                    child_title = f"{sec_title} (Proviso {proviso_idx})"
                else:
                    explanation_idx += 1
                    child_id = f"{parent_id}_EXPLANATION_{explanation_idx}"
                    child_title = f"{sec_title} (Explanation {explanation_idx})"

                child_chunks.append(
                    self._build_chunk(
                        chunk_id=child_id,
                        sec_num=sec_num,
                        sub_num=sub_num,
                        section_label=section_label,
                        sec_title=child_title,
                        content=clause_text,
                        chapter_label=chapter_label,
                    )
                )
            else:
                primary_parts.append(clause_text)

        merged_primary = " ".join(part for part in primary_parts if part).strip() or body
        primary_chunk = self._build_chunk(
            chunk_id=parent_id,
            sec_num=sec_num,
            sub_num=sub_num,
            section_label=section_label,
            sec_title=sec_title,
            content=merged_primary,
            chapter_label=chapter_label,
        )
        return [primary_chunk, *child_chunks]

    def _resolve_crosswalk(self, chunk_id: str, sec_num: str) -> list[str]:
        if chunk_id in self.crosswalk:
            return list(self.crosswalk[chunk_id])
        status_suffix = "_REPEALED" if self.status == LegalStatus.REPEALED else ""
        base_id = f"{self.act_code}_SEC_{sec_num}{status_suffix}"
        # A subsection without its own entry inherits only links made to the section as a whole:
        # BNS 103(2) does not replace IPC 302 just because BNS 103(1) does.
        return [
            target
            for target in self.crosswalk.get(base_id, [])
            if base_id in self.crosswalk.get(target, [base_id])
        ]

    def _build_chunk(
        self,
        *,
        chunk_id: str,
        sec_num: str,
        sub_num: str | None,
        section_label: str,
        sec_title: str,
        content: str,
        chapter_label: str | None,
    ) -> LegalChunk:
        linked_ids = self._resolve_crosswalk(chunk_id, sec_num)
        superseded_by = linked_ids if self.status == LegalStatus.REPEALED else []
        supersedes = linked_ids if self.status == LegalStatus.ACTIVE else []

        # Amendment brackets in a title would end the "[Act | Section | Status]" header early.
        sec_title = re.sub(r"[\[\]]", "", sec_title).strip()
        act_short = self.act_code.split("_")[0]
        header_parts = [_format_act_label(self.act_code)]
        if chapter_label:
            header_parts.append(re.sub(r"[\[\]]", "", chapter_label))
        header_parts.append(f"Section {section_label} — {sec_title}")
        header_parts.append(f"Status: {self.status.value.upper()}")
        if supersedes:
            header_parts.append(
                "Crosswalk: Replaces: " + ", ".join(_format_crosswalk_ref(x) for x in supersedes)
            )
        elif superseded_by:
            header_parts.append(
                "Crosswalk: Replaced by: "
                + ", ".join(_format_crosswalk_ref(x) for x in superseded_by)
            )

        anchor_header = f"[{' | '.join(header_parts)}]"
        normalized_body = re.sub(r"\s+", " ", content).strip()

        aliases = [
            f"Section {section_label} {act_short}",
            f"Sec. {section_label}",
            f"Sec {section_label}",
            section_label,
            f"{act_short} {sec_num}",
            chunk_id,
        ]
        if sub_num is not None:
            aliases.append(f"{act_short} {sec_num}({sub_num})")
        for linked in linked_ids:
            aliases.extend(_crosswalk_search_aliases(linked))

        return LegalChunk(
            chunk_id=chunk_id,
            text=f"{anchor_header} {normalized_body}",
            metadata=ChunkMetadata(
                doc_type=DocumentType.STATUTE,
                status=self.status,
                act_or_citation=self.act_code,
                section_or_para=section_label,
                parent_heading=sec_title,
                year=self.year,
                superseded_by=superseded_by,
                supersedes=supersedes,
                search_aliases=list(dict.fromkeys(aliases)),
            ),
        )
