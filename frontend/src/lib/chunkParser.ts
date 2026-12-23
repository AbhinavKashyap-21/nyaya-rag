import type {
  AnswerSegment,
  ChunkDetailResponse,
  ChunkStatusHint,
  ParsedChunkMeta,
} from "../types/api";
import { citationOf } from "../utils/citations";

/** Matches `CHUNK_CITATION_PATTERN` in backend/app/agents/verifier.py */
const CHUNK_CITATION_REGEX = /\[([A-Z0-9_]+)\]/g;

const STATUTE_NAME_MAP: Readonly<Record<string, string>> = {
  BNS: "Bharatiya Nyaya Sanhita",
  BNSS: "Bharatiya Nagarik Suraksha Sanhita",
  BSA: "Bharatiya Sakshya Adhiniyam",
  IPC: "Indian Penal Code",
  CRPC: "Code of Criminal Procedure",
  IEA: "Indian Evidence Act",
  CPC: "Code of Civil Procedure",
  COI: "Constitution of India",
  IT: "Information Technology Act",
  PMLA: "Prevention of Money Laundering Act",
  NI: "Negotiable Instruments Act",
  NDPS: "NDPS Act",
};

const COURT_CODE_MAP: Readonly<Record<string, string>> = {
  INSC: "Supreme Court of India",
  SC: "Supreme Court of India",
  SCC: "Supreme Court of India",
  DHC: "Delhi High Court",
  BHC: "Bombay High Court",
  MHC: "Madras High Court",
  CHC: "Calcutta High Court",
  KHC: "Karnataka High Court",
  ALLHC: "Allahabad High Court",
};

const LEGACY_CODES = new Set(["IPC", "CRPC", "IEA"]);

/**
 * Splits an answer string into plain text runs and clickable inline `[CHUNK_ID]` markers.
 */
export function parseAnswerSegments(answer: string): AnswerSegment[] {
  const segments: AnswerSegment[] = [];
  CHUNK_CITATION_REGEX.lastIndex = 0;

  let cursor = 0;
  let match: RegExpExecArray | null = CHUNK_CITATION_REGEX.exec(answer);

  while (match !== null) {
    const start = match.index;
    const raw = match[0];
    const idGroup = match[1];

    if (start > cursor) {
      segments.push({
        type: "text",
        content: answer.slice(cursor, start),
      });
    }

    if (idGroup !== undefined) {
      segments.push({
        type: "citation",
        chunkId: idGroup.trim().toUpperCase(),
        raw,
      });
    }

    cursor = start + raw.length;
    match = CHUNK_CITATION_REGEX.exec(answer);
  }

  if (cursor < answer.length) {
    segments.push({
      type: "text",
      content: answer.slice(cursor),
    });
  }

  return segments;
}

/**
 * Extracts unique inline chunk IDs appearing in `answer` in appearance order.
 */
export function extractInlineChunkIds(answer: string): string[] {
  const seen = new Set<string>();
  const ordered: string[] = [];

  for (const segment of parseAnswerSegments(answer)) {
    if (segment.type === "citation" && !seen.has(segment.chunkId)) {
      seen.add(segment.chunkId);
      ordered.push(segment.chunkId);
    }
  }

  return ordered;
}

/**
 * Parses structured metadata from deterministic Nyaya-RAG chunk ID conventions:
 * - Statutes: `BNSS_2023_SEC_35_SUB_1`, `CRPC_1973_SEC_41_REPEALED`, `BNS_2023_SEC_2`
 * - Judgments: `2020_INSC_453_PARA_73`, `2023_SCC_12_PARA_4`
 */
export function parseChunkId(rawId: string): ParsedChunkMeta {
  const chunkId = rawId.trim().toUpperCase();
  const rawSegments = chunkId.split("_").filter(Boolean);

  // 1. Neutral citation judgment pattern: e.g., 2020_INSC_453_PARA_73
  const judgmentMatch = /^(\d{4})_([A-Z]+)_(\d+)(?:_(PARA|PAGE)_([A-Z0-9]+))?(?:_V\d+)?$/.exec(
    chunkId,
  );
  if (judgmentMatch !== null) {
    const yearStr = judgmentMatch[1];
    const courtCode = judgmentMatch[2] ?? "INSC";
    const docketNum = judgmentMatch[3] ?? "";
    const paraNum = judgmentMatch[5] ?? null;
    const unit = judgmentMatch[4] === "PAGE" ? "PDF page" : "Para";
    const year = yearStr !== undefined ? Number.parseInt(yearStr, 10) : null;
    const court = COURT_CODE_MAP[courtCode] ?? `${courtCode} Court`;
    const citationLabel = citationOf(`${yearStr ?? ""}_${courtCode}_${docketNum}`);

    return {
      chunkId,
      kind: "judgment",
      actOrCitationCode: citationLabel,
      displayTitle: paraNum !== null ? `${citationLabel}, ${unit} ${paraNum}` : citationLabel,
      year,
      sectionOrPara: paraNum !== null ? `${unit} ${paraNum}` : null,
      subsection: null,
      court,
      statusHint: "precedent",
      statusLabel: "Binding Precedent",
      rawSegments,
    };
  }

  // 2. Statute pattern: e.g., BNSS_2023_SEC_35_SUB_1_ACTIVE / CRPC_1973_SEC_41_REPEALED
  const statuteMatch =
    /^([A-Z]+)_(\d{4})_SEC_([A-Z0-9]+)(?:_SUB_([A-Z0-9]+))?(?:_(?:PROVISO|EXPLANATION|STATE_AMENDMENTS)_[A-Z0-9]+)?(?:_(ACTIVE|REPEALED|AMENDED))?(?:_(?:PROVISO|EXPLANATION)_[A-Z0-9]+)?$/.exec(
      chunkId,
    );
  if (statuteMatch !== null) {
    const actCode = statuteMatch[1] ?? "STATUTE";
    const yearStr = statuteMatch[2];
    const secNum = statuteMatch[3] ?? null;
    const subNum = statuteMatch[4] ?? null;
    const suffix = statuteMatch[5] ?? null;
    const year = yearStr !== undefined ? Number.parseInt(yearStr, 10) : null;

    const fullName = STATUTE_NAME_MAP[actCode] ?? actCode;
    const actOrCitationCode = `${actCode}_${yearStr ?? ""}`.replace(/_$/, "");

    let statusHint: ChunkStatusHint = "active";
    let statusLabel = "Active Provision";

    if (suffix === "REPEALED") {
      statusHint = "repealed";
      statusLabel = "Repealed";
    } else if (suffix === "AMENDED") {
      statusHint = "amended";
      statusLabel = "Amended";
    } else if (suffix === "ACTIVE") {
      statusHint = LEGACY_CODES.has(actCode) ? "repealed" : "active";
      statusLabel = LEGACY_CODES.has(actCode) ? "Legacy Code (Check Replacement)" : "Active Provision";
    } else if (LEGACY_CODES.has(actCode)) {
      statusHint = "repealed";
      statusLabel = "Legacy / Repealed Code";
    }

    const sectionDisplay =
      secNum !== null ? (subNum !== null ? `Section ${secNum}(${subNum})` : `Section ${secNum}`) : null;

    return {
      chunkId,
      kind: "statute",
      actOrCitationCode,
      displayTitle:
        sectionDisplay !== null
          ? `${fullName}, ${yearStr ?? ""} — ${sectionDisplay}`
          : `${fullName}, ${yearStr ?? ""}`,
      year,
      sectionOrPara: secNum !== null ? `Section ${secNum}` : null,
      subsection: subNum !== null ? `(${subNum})` : null,
      court: null,
      statusHint,
      statusLabel,
      rawSegments,
    };
  }

  // 3. Fallback for custom or non-standard chunk IDs
  const trailingStatus = rawSegments.at(-1);
  let statusHint: ChunkStatusHint = "unspecified";
  let statusLabel = "Indexed Chunk";

  if (trailingStatus === "REPEALED") {
    statusHint = "repealed";
    statusLabel = "Repealed";
  } else if (trailingStatus === "ACTIVE") {
    statusHint = "active";
    statusLabel = "Active";
  } else if (trailingStatus === "AMENDED") {
    statusHint = "amended";
    statusLabel = "Amended";
  }

  return {
    chunkId,
    kind: "unknown",
    actOrCitationCode: rawSegments[0] ?? chunkId,
    displayTitle: chunkId.replace(/_/g, " "),
    year: null,
    sectionOrPara: null,
    subsection: null,
    court: null,
    statusHint,
    statusLabel,
    rawSegments,
  };
}

/**
 * Formats a chunk ID such as `CRPC_1973_SEC_41_REPEALED` into `CrPC 1973 s. 41`.
 */
export function formatCrosswalkRef(rawId: string): string {
  const m = /^([A-Z]+)_(\d{4})_SEC_([A-Z0-9]+)(?:_SUB_([A-Z0-9]+))?/.exec(
    rawId.trim().toUpperCase(),
  );
  if (m === null) return rawId;
  const actRaw = m[1] ?? "";
  const actLabel = actRaw === "CRPC" ? "CrPC" : actRaw;
  const year = m[2] ?? "";
  const sec = m[3] ?? "";
  const sub = m[4];
  const secStr = sub !== undefined ? `s. ${sec}(${sub})` : `s. ${sec}`;
  return `${actLabel} ${year} ${secStr}`.trim();
}

/**
 * Formats a clean, law-student-ready pinpoint citation string:
 * - Statutes: `Bharatiya Sakshya Adhiniyam, 2023, s. 63(4)`
 * - Judgments: `2020 INSC 453, ¶ 73` (with case title if available)
 */
export function formatPinpointCitation(
  meta: ParsedChunkMeta,
  detail?: ChunkDetailResponse,
): string {
  const effectiveKind = detail?.doc_type ?? meta.kind;

  if (effectiveKind === "judgment") {
    const rawCitation = citationOf(detail?.act_or_citation ?? meta.actOrCitationCode);
    const rawPara = (detail?.section_or_para ?? meta.sectionOrPara ?? "")
      .replace(/^Para\s+/i, "")
      .trim();
    const caseTitle = detail?.parent_heading?.trim();
    const isPage = /^(PDF )?page /i.test(rawPara);
    const paraPart =
      rawPara.length === 0 || rawPara === "HEADER_META"
        ? ""
        : isPage
          ? `, PDF ${rawPara.replace(/^PDF /, "")}`
          : `, ¶ ${rawPara}`;

    if (
      caseTitle !== undefined &&
      caseTitle.length > 0 &&
      caseTitle.toUpperCase() !== rawCitation.toUpperCase()
    ) {
      return `${caseTitle}, ${rawCitation}${paraPart}`;
    }
    return `${rawCitation}${paraPart}`;
  }

  if (effectiveKind === "statute") {
    const codePrefix = (detail?.act_or_citation ?? meta.actOrCitationCode)
      .split("_")[0]
      ?.toUpperCase();
    const fullName =
      (codePrefix !== undefined ? STATUTE_NAME_MAP[codePrefix] : undefined) ??
      codePrefix ??
      meta.actOrCitationCode;
    const year = detail?.year ?? meta.year;
    const rawSec = detail?.section_or_para ?? meta.sectionOrPara?.replace(/^Section\s+/i, "") ?? "";
    const secWithSub =
      detail?.section_or_para !== undefined
        ? detail.section_or_para
        : meta.subsection !== null
          ? `${rawSec}${meta.subsection}`
          : rawSec;

    const yearPart = year !== null ? `, ${year}` : "";
    const secPart = secWithSub.length > 0 ? `, s. ${secWithSub}` : "";
    return `${fullName}${yearPart}${secPart}`;
  }

  return meta.displayTitle;
}
