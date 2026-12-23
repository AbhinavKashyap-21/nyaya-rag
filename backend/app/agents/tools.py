from __future__ import annotations

import asyncio
import re
import time
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from itertools import pairwise
from typing import Any

from app.core.security import wrap_retrieved_evidence
from app.ingestion.crosswalk import load_crosswalk_rows
from app.ingestion.older_judgments import OLDER_JUDGMENTS
from app.ingestion.schemas import DocumentType, LegalChunk, StatutoryMapping
from app.retrieval.hybrid_search import HybridLegalRetriever, SearchFilters
from app.retrieval.section_index import section_of

DEFAULT_STATUTORY_CROSSWALK: tuple[StatutoryMapping, ...] = tuple(
    StatutoryMapping(
        legacy_code=row.legacy_act,
        legacy_section=row.legacy_section,
        legacy_chunk_id=row.legacy_id,
        current_code=row.current_act,
        current_section=row.current_section,
        current_chunk_id=row.current_id,
        notes=row.title,
    )
    for row in load_crosswalk_rows()
    if row.current_section is not None and row.current_id is not None
)

_ACT_ALIASES: tuple[tuple[str, str], ...] = (
    (r"\bINDIAN\s+PENAL\s+CODE\b", "IPC"),
    (r"\b(?:CODE\s+OF\s+CRIMINAL\s+PROCEDURE|CR\.?\s?P\.?\s?C)\b\.?", "CRPC"),
    (r"\b(?:INDIAN\s+)?EVIDENCE\s+ACT\b", "IEA"),
    (r"\b(?:BHARATIYA\s+)?NYAYA\s+SANHITA\b", "BNS"),
    (r"\b(?:BHARATIYA\s+)?NAGARIK\s+SURAKSHA\s+SANHITA\b", "BNSS"),
    (r"\b(?:BHARATIYA\s+)?SAKSHYA\s+ADHINIYAM\b", "BSA"),
)
_STATUTE_REF_TOKEN_RE = re.compile(
    r"\b(?P<act>IPC|CRPC|IEA|BNSS|BNS|BSA)\b|(?P<case>\b(?:INSC|SCC|SC)\s+\d+)"
    r"|\b(?P<sec>\d{1,3}[A-Z]{0,2})\b"
)
# Numbers people cite without naming the Act.
_WELL_KNOWN_SECTIONS: dict[str, str] = {
    "420": "IPC",
    "498A": "IPC",
    "304A": "IPC",
    "304B": "IPC",
    "120B": "IPC",
    "354A": "IPC",
    "41A": "CRPC",
    "65B": "IEA",
}
_MONTHS = (
    r"(?:JAN(?:UARY)?|FEB(?:RUARY)?|MAR(?:CH)?|APR(?:IL)?|MAY|JUNE?|JULY?|AUG(?:UST)?|"
    r"SEPT?(?:EMBER)?|OCT(?:OBER)?|NOV(?:EMBER)?|DEC(?:EMBER)?)"
)
_DATE_PATTERN = rf"\b{_MONTHS}\s+\d{{1,2}}\b|\b\d{{1,2}}(?:ST|ND|RD|TH)?\s+{_MONTHS}\b"
_REPEALED_ACT_YEARS: dict[str, int] = {"IPC": 1860, "CRPC": 1973, "IEA": 1872}
# How many extra subsections may join the sections that search found.
MAX_COMPANION_CHUNKS = 4
ASKS_PUNISHMENT_RE = re.compile(
    r"\b(?:punish\w*|sentence|penalt\w+|jail|imprison\w*|prison|how (?:many|long) years?)\b",
    re.IGNORECASE,
)
PUNISHED_RE = re.compile(r"\bshall(?: also)? be (?:punished|punishable|liable)", re.IGNORECASE)
_ANY_ACT_RE = re.compile(
    r"\b(?:ipc|cr\.?\s?p\.?\s?c|iea|bns|bnss|bsa|penal\s+code|code\s+of\s+criminal\s+procedure|"
    r"evidence\s+act|nyaya\s+sanhita|suraksha\s+sanhita|sakshya\s+adhiniyam)\b",
    re.IGNORECASE,
)
_OUTSIDE_LAW_RE = re.compile(
    r"\b(?:constitution(?:\s+of\s+india)?|article\s+\d+[a-z]?|n\.?d\.?p\.?s\.?(?:\s+act)?|"
    r"narcotic\s+drugs[\w\s]*act|negotiable\s+instruments\s+act|ni\s+act|pocso(?:\s+act)?|"
    r"protection\s+of\s+children[\w\s]*act|uapa|unlawful\s+activities[\w\s()]*act|pmla|"
    r"prevention\s+of\s+[\w\s]+?act|protection\s+of\s+women[\w\s]*act|"
    r"information\s+technology\s+act|it\s+act|motor\s+vehicles?\s+act|(?:hindu|special)\s+\w+\s+act|"
    r"(?:transfer\s+of\s+property|companies|contract|arms|copyright|patents?|consumer\s+protection|"
    r"income[\s-]tax|specific\s+relief|limitation|dowry\s+prohibition|domestic\s+violence|"
    r"juvenile\s+justice|contempt\s+of\s+courts?|arbitration[\w\s]*|right\s+to\s+information|"
    r"sale\s+of\s+goods|partnership|environment[\w\s]*)\s+act|"
    r"civil\s+procedure\s+code|code\s+of\s+civil\s+procedure|cpc|gst(?:\s+act)?)\b",
    re.IGNORECASE,
)
# Any word that asks for more than "what was held in this case".
_SPECIFIC_WORD_RE = re.compile(
    r"\b(?!(?:what|which|when|were|was|does|did|this|that|from|with|about|tell|supreme|court|"
    r"hold|held|holding|decide|decided|decision|ruling|rule|judge?ment|verdict|case|summari[sz]e|"
    r"summary|explain|describe|brief|important|landmark|guidelines?|doctrine|basic|structure|india|"
    r"significance|importance)\b)[a-z]{4,}\b",
    re.IGNORECASE,
)
_COMMON_PARTY_WORDS_TEXT = (
    "state union india court bank others another through versus supreme judgment jammu kashmir "
    "limited company corporation government singh kumar appeal criminal civil appellant "
    "respondent private central national board commissioner director police ministry insc "
    "andhra pradesh arunachal assam bihar chhattisgarh gujarat haryana himachal jharkhand karnataka "
    "kerala madhya maharashtra manipur meghalaya mizoram nagaland odisha orissa punjab rajasthan "
    "sikkim tamil nadu telangana tripura uttar uttarakhand west bengal delhi"
)
_COMMON_PARTY_WORDS = frozenset(_COMMON_PARTY_WORDS_TEXT.split())


@dataclass
class RetrievalSessionState:
    """Stores retrieved chunks and tool diagnostics for a single query run."""

    chunks_by_id: dict[str, LegalChunk] = field(default_factory=dict)
    tool_calls_made: int = 0
    mapping_hits: list[str] = field(default_factory=list)
    retrieval_ms: float = 0.0
    rerank_ms: float = 0.0

    def record_chunks(self, chunks: list[LegalChunk]) -> None:
        for chunk in chunks:
            self.chunks_by_id[chunk.chunk_id] = chunk


def _continuations(chunk: LegalChunk, section: list[LegalChunk]) -> list[LegalChunk]:
    """The rest of a provision too long for one passage. Half of it alone misstates the law."""
    return [c for c in section if c.chunk_id.startswith(f"{chunk.chunk_id}_PROVISO_")]


class LegalResearchToolset:
    """Provides ADK-compatible tool callables bound to a retriever and crosswalk."""

    def __init__(
        self,
        retriever: HybridLegalRetriever,
        mappings: list[StatutoryMapping] | None = None,
        max_synthesis_chunks: int = 6,
    ) -> None:
        self.retriever = retriever
        self.max_synthesis_chunks = max(1, max_synthesis_chunks)
        self.mappings: list[StatutoryMapping] = (
            mappings if mappings is not None else list(DEFAULT_STATUTORY_CROSSWALK)
        )
        self._state_var: ContextVar[RetrievalSessionState | None] = ContextVar(
            f"nyaya_retrieval_state_{id(self)}",
            default=None,
        )
        self._include_repealed_var: ContextVar[bool] = ContextVar(
            f"nyaya_include_repealed_{id(self)}",
            default=False,
        )
        self._as_of_year_var: ContextVar[int | None] = ContextVar(
            f"nyaya_as_of_year_{id(self)}",
            default=None,
        )

    @property
    def current_include_repealed(self) -> bool:
        return self._include_repealed_var.get()

    @property
    def current_as_of_year(self) -> int | None:
        return self._as_of_year_var.get()

    @property
    def current_state(self) -> RetrievalSessionState:
        """Returns the current async-task-local retrieval state, initializing if absent."""
        state = self._state_var.get()
        if state is None:
            state = RetrievalSessionState()
            self._state_var.set(state)
        return state

    def start_request_state(
        self,
        include_repealed: bool = False,
        as_of_year: int | None = None,
    ) -> tuple[
        RetrievalSessionState,
        tuple[Token[RetrievalSessionState | None], Token[bool], Token[int | None]],
    ]:
        """Binds request-local retrieval filters to the current async context."""
        state = RetrievalSessionState()
        state_token = self._state_var.set(state)
        repealed_token = self._include_repealed_var.set(include_repealed)
        year_token = self._as_of_year_var.set(as_of_year)
        return state, (state_token, repealed_token, year_token)

    def reset_request_state(
        self,
        token: tuple[Token[RetrievalSessionState | None], Token[bool], Token[int | None]],
    ) -> None:
        """Restores the previous ContextVar state after a request finishes."""
        state_token, repealed_token, year_token = token
        self._state_var.reset(state_token)
        self._include_repealed_var.reset(repealed_token)
        self._as_of_year_var.reset(year_token)

    def reset_state(self) -> RetrievalSessionState:
        """Rebinds a fresh RetrievalSessionState in the current context."""
        state = RetrievalSessionState()
        self._state_var.set(state)
        return state

    @staticmethod
    def _normalize_chunk_prefix(chunk_id: str) -> str:
        """Strips subsection and status suffixes so CRPC_1973_SEC_41_SUB_1_REPEALED -> CRPC_1973_SEC_41."""
        cleaned = re.sub(r"[^A-Z0-9_]+", "_", chunk_id.upper()).strip("_")
        cleaned = re.sub(r"_(?:ACTIVE|REPEALED|AMENDED)$", "", cleaned)
        cleaned = re.sub(r"_SUB_[A-Z0-9]+$", "", cleaned)
        return cleaned

    @staticmethod
    def _extract_statute_refs(citation: str) -> set[tuple[str, str]]:
        """Pairs each section number with the Act named nearest to it.

        "IPC 302 and 307" gives (IPC, 302) and (IPC, 307). Subsections, years and case citation
        numbers are ignored.
        """
        text = re.sub(rf"\([^)]*\)|_SUB_[A-Z0-9]+|{_DATE_PATTERN}", " ", citation.upper())
        for pattern, code in _ACT_ALIASES:
            text = re.sub(pattern, f" {code} ", text)
        acts: list[tuple[int, str]] = []
        sections: list[tuple[int, str]] = []
        for match in _STATUTE_REF_TOKEN_RE.finditer(re.sub(r"[^A-Z0-9]+", " ", text)):
            if match.group("act"):
                acts.append((match.start(), match.group("act")))
            elif match.group("sec"):
                sections.append((match.start(), match.group("sec")))
        if not acts:
            acts_by_number = {n: _WELL_KNOWN_SECTIONS.get(n) for _, n in sections}
            return {(act, n) for n, act in acts_by_number.items() if act is not None}
        return {
            (min(acts, key=lambda act: abs(act[0] - position))[1], section)
            for position, section in sections
        }

    def lookup_statutory_mapping(self, citation: str) -> dict[str, Any]:
        """Map legacy IPC, CrPC, or IEA provisions to current BNS, BNSS, or BSA sections.

        Args:
            citation: Legacy or current statute reference, such as 'Section 41 CrPC',
                '65B IEA', or 'CRPC_1973_SEC_41_SUB_1_REPEALED'.

        Returns:
            A structured dictionary containing matching mappings or a notice if none exist.
        """
        state = self.current_state
        state.tool_calls_made += 1
        refs = self._extract_statute_refs(citation)
        input_prefix = self._normalize_chunk_prefix(citation)

        matches: list[dict[str, str | None]] = []
        for item in self.mappings:
            prefixes = {
                self._normalize_chunk_prefix(item.legacy_chunk_id),
                self._normalize_chunk_prefix(item.current_chunk_id),
            }
            legacy_ref = (item.legacy_code.split("_")[0], item.legacy_section.split("(")[0].upper())
            current_ref = (
                item.current_code.split("_")[0],
                item.current_section.split("(")[0].upper(),
            )
            if input_prefix in prefixes or legacy_ref in refs or current_ref in refs:
                state.mapping_hits.append(f"{item.legacy_chunk_id}->{item.current_chunk_id}")
                matches.append(item.model_dump())

        return {
            "query": citation,
            "matches": matches,
            "count": len(matches),
        }

    def _with_rest_of_section(self, question: str, chunks: list[LegalChunk]) -> list[LegalChunk]:
        """Adds the other subsections of the best-ranked sections, right after each of them.

        Search returns one passage per section, often the definition, while the punishment or the
        exception sits in the next subsection.
        """
        result: list[LegalChunk] = []
        room = MAX_COMPANION_CHUNKS
        sections_left = 2
        seen = {chunk.chunk_id for chunk in chunks} | set(self.current_state.chunks_by_id)
        for chunk in chunks:
            result.append(chunk)
            section = section_of(chunk.chunk_id)
            if "_SEC_" not in section or sections_left == 0 or room <= 0:
                continue
            sections_left -= 1
            others = [
                c for c in self.retriever.get_section_chunks(section) if c.chunk_id not in seen
            ]
            rest = _continuations(chunk, others)
            result += rest
            room -= len(rest)
            others = [c for c in others if c not in rest]
            if ASKS_PUNISHMENT_RE.search(question) is not None:
                others = [c for c in others if PUNISHED_RE.search(c.text) is not None] or others
            # Leave a place for the second section, which is sometimes the right one.
            chosen = self.retriever.best_matches(question, others, max(1, room - sections_left))
            result += chosen
            room -= len(chosen)
        return result

    def pin_named_provisions(self, question: str) -> list[str]:
        """Loads the sections a question names outright, so search ranking can't miss them."""
        include_repealed = self.current_include_repealed
        chunks: list[LegalChunk] = []
        for act, number, subsection in self._named_provisions(question):
            repealed = act in _REPEALED_ACT_YEARS
            if repealed and not include_repealed:
                continue
            year = _REPEALED_ACT_YEARS.get(act, 2023)
            suffix = "_REPEALED" if repealed else ""
            base = f"{act}_{year}_SEC_{number}"
            exact = (
                self.retriever.get_chunk(f"{base}_SUB_{subsection}{suffix}") if subsection else None
            )
            section = self.retriever.get_section_chunks(f"{base}{suffix}")
            if exact is not None:
                chunks += [exact, *_continuations(exact, section)]
            else:
                # The first subsection usually defines the offence, so it always comes along.
                first = section[:1]
                if first:
                    first += _continuations(first[0], section)
                others = [c for c in section if c not in first]
                chunks += first + self.retriever.best_matches(question, others, 2)
        self.current_state.record_chunks(chunks)
        return [chunk.chunk_id for chunk in chunks]

    @classmethod
    def _named_provisions(cls, question: str) -> list[tuple[str, str, str]]:
        """(act, section, subsection) for each provision named, in the order they appear."""
        found: list[tuple[str, str, str]] = []
        for act, number in cls._extract_statute_refs(question):
            sub = re.search(rf"\b{number}\s*\(\s*(\d+[A-Z]?)\s*\)", question, re.IGNORECASE)
            found.append((act, number, sub.group(1).upper() if sub else ""))
        return sorted(found, key=lambda ref: question.upper().find(ref[1]))

    def named_cases(self, question: str) -> list[dict[str, Any]]:
        """Library judgments the question names by citation or by party.

        One surname is enough ("Khotkar"). First names are common in problem questions, so those
        need a second word of the name beside them.
        """
        text = question.lower()
        found: list[dict[str, Any]] = []
        for case in self.retriever.list_judgments():
            citation = re.escape(str(case["citation"]).lower()).replace(r"\ ", r"[ _]*")
            older = OLDER_JUDGMENTS.get(str(case["key"]))
            if (
                re.search(rf"(?<!\w){citation}\b", text)
                or self._names_a_party(str(case["title"]), text)
                or (older is not None and older.known_for and re.search(older.known_for, text))
            ):
                found.append(case)
        return found

    @staticmethod
    def _names_a_party(title: str, text: str) -> bool:
        for party in re.split(r"\bv\.?\s|\bvs\.?\s", title.lower()):
            words = re.findall(r"[a-z]{4,}", re.sub(r"\s*(?:&|and)\s+(?:ors|anr)\b.*", "", party))
            if not words:
                continue
            if words[-1] not in _COMMON_PARTY_WORDS and re.search(rf"\b{words[-1]}\b", text):
                return True
            if any(
                re.search(rf"\b{first}\s+{second}\b", text)
                for first, second in pairwise(words)
                if not {first, second} <= _COMMON_PARTY_WORDS
            ):
                return True
        return False

    def find_library_gap(self, question: str) -> str | None:
        """Explains why the library cannot answer, or returns None if it might.

        Only clear cases count: an Act, section number or judgment that is named and not here.
        """
        refs = self._extract_statute_refs(question) if _ANY_ACT_RE.search(question) else set()
        outside = _OUTSIDE_LAW_RE.search(question)
        cases = self.named_cases(question)
        if outside is not None and not cases and not _ANY_ACT_RE.search(question):
            return f"The library doesn't include the {outside.group(0).strip()}."
        cited = re.search(
            r"\b\d{4}\s+INSC\s+\d+\b|\(?\d{4}\)?\s+\d+\s+SCC\s+\d+", question, re.IGNORECASE
        )
        versus = re.search(
            r"\b[A-Z][\w.]+(?:\s+[A-Z][\w.]*)*\s+(?:v\.?|vs\.?|versus)\s+[A-Z]", question
        )
        if (cited is not None or versus is not None) and not cases and not refs:
            return "That judgment isn't in the library."
        if refs and not cases and all(self._is_missing_section(act, n) for act, n in refs):
            act, number = sorted(refs)[0]
            return f"The library has no section {number} in the {act}."
        return None

    def _is_missing_section(self, act: str, number: str) -> bool:
        legacy_or_current = {
            (code.split("_")[0], section.split("(")[0].upper())
            for item in self.mappings
            for code, section in (
                (item.legacy_code, item.legacy_section),
                (item.current_code, item.current_section),
            )
        }
        if (act, number) in legacy_or_current:
            return False
        repealed = act in _REPEALED_ACT_YEARS
        section_id = f"{act}_{_REPEALED_ACT_YEARS.get(act, 2023)}_SEC_{number}"
        return not self.retriever.get_section_chunks(section_id + ("_REPEALED" if repealed else ""))

    def search_legal_corpus(
        self,
        query: str,
        doc_type: str | None = None,
        include_repealed: bool = False,
        top_k: int = 5,
        as_of_year: int | None = None,
    ) -> dict[str, Any]:
        """Search indexed Indian statutes and court judgments using hybrid dense+sparse retrieval.

        Args:
            query: Focused legal search query with section numbers, case names, or legal issues.
            doc_type: Optional filter: 'statute' or 'judgment'. Leave None to search both.
            include_repealed: Set True only when historical or legacy repealed law is requested.
            top_k: Number of reranked chunks to return (1 to 10).

        Returns:
            Retrieved chunks with chunk_id, metadata, and grounded text excerpts.
        """
        state = self.current_state
        state.tool_calls_made += 1
        parsed_doc_type: DocumentType | None = None
        if doc_type in {"statute", "judgment"}:
            parsed_doc_type = DocumentType(doc_type)

        effective_include_repealed = include_repealed or self.current_include_repealed
        effective_as_of_year = as_of_year if as_of_year is not None else self.current_as_of_year
        bounded_top_k = max(1, min(top_k, self.max_synthesis_chunks))
        filters = SearchFilters(
            include_repealed=effective_include_repealed,
            doc_type=parsed_doc_type,
            max_year=effective_as_of_year,
        )
        t0 = time.perf_counter()
        scored = self.retriever.retrieve(
            query=query,
            filters=filters,
            candidate_k=max(20, bounded_top_k * 3),
            top_k=bounded_top_k,
        )
        state.retrieval_ms += (time.perf_counter() - t0) * 1000.0
        state.rerank_ms += getattr(self.retriever, "last_rerank_ms", 0.0)

        chunks = [item.chunk for item in scored]
        state.record_chunks(self._with_rest_of_section(query, chunks))

        return {
            "query": query,
            "result_count": len(chunks),
            "results": [
                {
                    "chunk_id": item.chunk.chunk_id,
                    "doc_type": item.chunk.metadata.doc_type.value,
                    "status": item.chunk.metadata.status.value,
                    "year": item.chunk.metadata.year,
                    "parent_heading": item.chunk.metadata.parent_heading,
                    "rerank_score": item.rerank_score,
                    "text": wrap_retrieved_evidence(item.chunk.chunk_id, item.chunk.text),
                }
                for item in scored
            ],
        }

    async def search_statute_and_precedent(
        self,
        statute_query: str,
        precedent_query: str,
        include_repealed: bool = False,
        top_k: int = 5,
        as_of_year: int | None = None,
        cases: list[dict[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Concurrently search active statutes and judicial precedent for multi-hop questions.

        Args:
            statute_query: Focused query targeting statutory sections (e.g., BNS/BNSS/BSA).
            precedent_query: Focused query targeting court judgments (e.g., 2020 INSC 453).
            include_repealed: Set True only when historical repealed provisions are needed.
            top_k: Number of chunks to return per branch (1 to 10).
            cases: Library judgments to keep the precedent search to, when the question names one.

        Returns:
            Combined statute and judgment retrieval results with chunk IDs and excerpts.
        """
        state = self.current_state
        state.tool_calls_made += 1
        effective_include_repealed = include_repealed or self.current_include_repealed
        effective_as_of_year = as_of_year if as_of_year is not None else self.current_as_of_year
        per_branch_cap = max(1, self.max_synthesis_chunks // 2)
        bounded_top_k = max(1, min(top_k, per_branch_cap))
        candidate_k = max(20, bounded_top_k * 4)
        judgment_top_k = bounded_top_k + 1 if cases else bounded_top_k

        statute_filters = SearchFilters(
            include_repealed=effective_include_repealed,
            doc_type=DocumentType.STATUTE,
            max_year=effective_as_of_year,
        )
        judgment_filters = SearchFilters(
            include_repealed=effective_include_repealed,
            doc_type=DocumentType.JUDGMENT,
            max_year=effective_as_of_year,
            citations=tuple(str(case["key"]) for case in cases or []),
        )
        for case in cases or []:
            # The names match every paragraph equally and hide the actual question.
            for word in re.findall(r"[A-Za-z]{4,}", str(case["title"])):
                precedent_query = re.sub(rf"\b{word}\b", " ", precedent_query, flags=re.IGNORECASE)
        named = [OLDER_JUDGMENTS[c["key"]] for c in cases or [] if c["key"] in OLDER_JUDGMENTS]
        if named and not _SPECIFIC_WORD_RE.search(precedent_query):
            precedent_query = " ".join(case.about for case in named)

        t0 = time.perf_counter()
        statute_scored, judgment_scored = await asyncio.gather(
            asyncio.to_thread(
                self.retriever.retrieve,
                statute_query,
                statute_filters,
                candidate_k,
                bounded_top_k,
            ),
            asyncio.to_thread(
                self.retriever.retrieve,
                precedent_query,
                judgment_filters,
                candidate_k,
                judgment_top_k,
            ),
        )
        state.retrieval_ms += (time.perf_counter() - t0) * 1000.0
        state.rerank_ms += getattr(self.retriever, "last_rerank_ms", 0.0)

        statute_chunks = [item.chunk for item in statute_scored]
        judgment_chunks = [item.chunk for item in judgment_scored]
        # A named case is what the question is about, so its paragraphs go first.
        statutes = self._with_rest_of_section(statute_query, statute_chunks)
        for group in (judgment_chunks, statutes) if cases else (statutes, judgment_chunks):
            state.record_chunks(group)

        def _serialize(items: list[LegalChunk]) -> list[dict[str, Any]]:
            return [
                {
                    "chunk_id": c.chunk_id,
                    "doc_type": c.metadata.doc_type.value,
                    "status": c.metadata.status.value,
                    "act_or_citation": c.metadata.act_or_citation,
                    "section_or_para": c.metadata.section_or_para,
                    "year": c.metadata.year,
                    "parent_heading": c.metadata.parent_heading,
                    "text": wrap_retrieved_evidence(c.chunk_id, c.text),
                }
                for c in items
            ]

        return {
            "statute_query": statute_query,
            "precedent_query": precedent_query,
            "statute_results": _serialize(statute_chunks),
            "judgment_results": _serialize(judgment_chunks),
            "total_results": len(statute_chunks) + len(judgment_chunks),
        }
