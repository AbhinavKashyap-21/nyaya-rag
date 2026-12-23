"""Font-aware text extraction for Bare Act PDFs.

Plain text extraction loses the signals that separate a section from its neighbours: the bold
marginal title printed above ``62.`` reads as the last sentence of section 61, and footnotes read
as numbered sections. This module uses font weight and size to rewrite every section header into
one canonical line, ``62. Title.—body``, and to drop footnotes and their superscript markers.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

UNTITLED = "Provision"

_SUPERSCRIPT_MAX_SIZE = 8.0
_BOLD_FLAG = 16
_ITALIC_FLAG = 2

# "171-I." is printed with a hyphen so that the I does not read as a 1.
_SECTION_START_RE = re.compile(r"^\s*(?P<open>\[?)\s*(?P<num>\d{1,3}(?:-(?=I\.))?[A-Z]{0,2})\s*(?:\.|(?=\s[“\"]))")
_FOOTNOTE_RE = re.compile(
    r"^\s*(?:\d{1,2}|\*)\s*\.?\s*(?:Subs\b|Ins\b|Added\b|Omitted\b|Rep\b|The\s|Certain\b|Clause\b|"
    r"Section\b|Sub-section\b|Explanation\b|Proviso\b|Now\b|See\b|Cf\b|For\b|In\b|This\b|"
    r"Original\b|Extended\b|Words?\b|Brackets\b|Paragraph\b|Second\b|First\b|Illustration\b)"
)
_BODY_MARKER_RE = re.compile(r"^\s*(?:Explanation|Illustration|Exception|Provided|\()", re.I)
_CHAPTER_RE = re.compile(r"^\s*(?:CHAPTER|PART)[\s-]+[IVXLC0-9]+", re.I)


@dataclass(slots=True)
class _Span:
    text: str
    size: float
    bold: bool
    italic: bool


@dataclass(slots=True)
class _Line:
    spans: list[_Span]
    x0: float
    y0: float

    @property
    def text(self) -> str:
        return "".join(s.text for s in self.spans)

    @property
    def is_blank(self) -> bool:
        return not self.text.strip()

    @property
    def is_styled(self) -> bool:
        """True when every word on the line is bold or italic, as titles and headings are."""
        worded = [s for s in self.spans if re.search(r"\w", s.text)]
        return bool(worded) and all(s.bold or s.italic for s in worded)

    @property
    def is_plain_bold(self) -> bool:
        worded = [s for s in self.spans if re.search(r"\w", s.text)]
        return bool(worded) and all(s.bold and not s.italic for s in worded)


def _clean(text: str) -> str:
    return text.replace("\xa0", " ").replace("\xad", "")


def _page_lines(page: Any) -> list[_Line]:
    lines: list[_Line] = []
    for block in page.get_text("dict")["blocks"]:
        for raw in block.get("lines", []):
            spans: list[_Span] = []
            for raw_span in raw["spans"]:
                text = _clean(str(raw_span["text"]))
                size = float(raw_span["size"])
                if size < _SUPERSCRIPT_MAX_SIZE and re.fullmatch(r"\s*[\d*]{1,3}\s*", text):
                    continue
                font = str(raw_span["font"])
                flags = int(raw_span["flags"])
                spans.append(
                    _Span(
                        text=text,
                        size=size,
                        bold=bool(flags & _BOLD_FLAG) or "Bold" in font,
                        italic=bool(flags & _ITALIC_FLAG) or "Italic" in font,
                    )
                )
            if spans:
                lines.append(_Line(spans=spans, x0=raw["bbox"][0], y0=raw["bbox"][1]))
    return lines


def _dominant_size(lines: list[_Line]) -> float:
    weights: dict[float, int] = {}
    for line in lines:
        for span in line.spans:
            key = round(span.size, 1)
            weights[key] = weights.get(key, 0) + len(span.text.strip())
    return max(weights, key=lambda k: weights[k]) if weights else 0.0


def _drop_footnotes(lines: list[_Line], body_size: float) -> list[_Line]:
    """Cuts the footnote block: the first small-type amendment note and everything below it."""
    for idx, line in enumerate(lines):
        worded = [s for s in line.spans if s.text.strip()]
        if not worded or max(s.size for s in worded) >= body_size - 0.5:
            continue
        if _FOOTNOTE_RE.match(line.text) is not None:
            tail_is_small = all(
                max((s.size for s in rest.spans if s.text.strip()), default=0.0) < body_size - 0.5
                or re.fullmatch(r"\s*\d*\s*", rest.text)
                for rest in lines[idx:]
            )
            if tail_is_small:
                return lines[:idx]
    return lines


def _split_header(
    line: _Line, after_bold_title: bool = False
) -> tuple[str, str, str, bool] | None:
    """Returns (number, bold title on this line, remaining text, title still open) for a header.

    A few section numbers are printed in regular weight; those count only right below a bold title.
    """
    match = _SECTION_START_RE.match(line.text)
    if match is None:
        return None
    consumed = 0
    title_end = match.end()
    number_is_bold = False
    for span in line.spans:
        start, consumed = consumed, consumed + len(span.text)
        if start < match.end("num") and consumed > match.start("num"):
            number_is_bold = number_is_bold or span.bold
        if consumed <= match.end():
            continue
        if span.bold or not re.search(r"\w", span.text):
            title_end = consumed
            continue
        # The number and body can share one regular-weight span only in marginal layouts.
        title_end = max(match.end(), start)
        break
    if not number_is_bold:
        if after_bold_title and re.match(r"\s*(?:\(1\)|[A-Z])", line.text[match.end() :]):
            return match.group("num").replace("-", ""), "", line.text[match.end() :], False
        return None
    title = line.text[match.end() : title_end]
    if re.search(r"\w", title) is None:
        # Marginal layout: the title sits above, so everything after the number is body text.
        rest = line.text[match.end() :]
        return match.group("num").replace("-", ""), "", rest, not rest.strip()
    title, dash, tail = _split_at_dash(title)
    rest = tail + line.text[title_end:]
    return match.group("num").replace("-", ""), title + dash, rest, not dash and not rest.strip()


def _split_at_dash(title: str) -> tuple[str, str, str]:
    match = re.search(r"[—–―]+", title)
    if match is None:
        return title, "", ""
    return title[: match.start()], match.group(0), title[match.end() :]


def _tidy_title(raw: str) -> str:
    title = re.sub(r"\s+", " ", raw).strip()
    return title.strip(" .—–―-").strip()


def _next_text_index(lines: list[_Line], start: int) -> int | None:
    for idx in range(start, len(lines)):
        if not lines[idx].is_blank:
            return idx
    return None


def _append_heading(out: list[str], run: list[_Line]) -> str:
    """Emits the chapter heading in a run of styled lines and returns the marginal title."""
    title_lines: list[str] = []
    chapter: list[str] = []
    in_chapter = False
    for line in run:
        text = re.sub(r"\s+", " ", line.text).strip()
        if _CHAPTER_RE.match(text):
            in_chapter = True
            chapter = [text]
            title_lines = []
        elif in_chapter and text.upper() == text:
            chapter.append(text)
        elif line.is_plain_bold and re.match(r"^[A-Z]\s*\.\s*[—–-]", text) is None:
            in_chapter = False
            title_lines.append(text)
        else:
            # Italic cross-headings such as "Of criminal conspiracy" belong to no section.
            in_chapter = False
            title_lines = []
    if chapter:
        out.append(re.sub(r"\s+", " ", " ".join(chapter)))
    return _tidy_title(" ".join(title_lines))


def extract_structured_text(doc: Any, is_noise_line: Any) -> str:
    """Extracts a statute PDF as text with one canonical ``N. Title.—body`` line per section.

    Documents that carry no bold section numbers come back as ordinary line-by-line text.
    """
    pages = [_page_lines(page) for page in doc]
    body_size = _dominant_size([line for page in pages for line in page])
    lines: list[_Line] = []
    for page in pages:
        lines.extend(
            line
            for line in _drop_footnotes(page, body_size)
            if not is_noise_line(line.text.strip())
        )

    out: list[str] = []
    pending: list[_Line] = []
    idx = 0
    while idx < len(lines):
        line = lines[idx]
        if line.is_blank:
            idx += 1
            continue
        header = _split_header(
            line, after_bold_title=bool(pending) and pending[-1].is_plain_bold
        )
        if header is None:
            if line.is_styled and _BODY_MARKER_RE.match(line.text) is None:
                pending.append(line)
            else:
                out.extend(p.text for p in pending)
                pending = []
                out.append(line.text)
            idx += 1
            continue

        number, inline_title, rest, is_open = header
        if is_open and not inline_title:
            follower_idx = _next_text_index(lines, idx + 1)
            if follower_idx is not None and _split_header(lines[follower_idx]) is not None:
                # "...under sections 148, 149 and / 150." is a wrapped title, not section 150.
                pending.append(line)
                idx += 1
                continue
        while is_open:
            follower_idx = _next_text_index(lines, idx + 1)
            if follower_idx is None or _split_header(lines[follower_idx]) is not None:
                break
            follower = lines[follower_idx]
            taken = 0
            for span in follower.spans:
                if not span.bold and re.search(r"\w", span.text):
                    break
                taken += len(span.text)
            if not inline_title or re.search(r"\w", follower.text[:taken]) is None:
                break
            more, dash, tail = _split_at_dash(follower.text[:taken])
            inline_title = f"{inline_title.rstrip()} {more}"
            rest = tail + follower.text[taken:]
            is_open = not dash and not rest.strip()
            idx = follower_idx

        marginal_title = _append_heading(out, pending)
        pending = []
        title = _tidy_title(inline_title)
        if not title and marginal_title:
            title = marginal_title
        elif marginal_title:
            out.append(marginal_title)
        rest = re.sub(r"^[\s.—–―-]+", "", rest).strip()
        if not title:
            # Some headings repeat the number: "1. Short title." above "1. (1) This Act...".
            repeated = re.fullmatch(rf"{number}\. (.+)\.—", out[-1]) if out else None
            if repeated is not None:
                title = repeated.group(1)
                out.pop()
            else:
                title = UNTITLED
        out.append(f"{number}. {title}.—{rest}")
        idx += 1

    out.extend(p.text for p in pending)
    return "\n".join(out)
