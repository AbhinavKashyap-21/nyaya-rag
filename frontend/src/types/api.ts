/** "law" quotes the sections found and uses no AI. */
export type ResponseMode = "law" | "research" | "irac" | "moot_pack";

/** Matches `QueryRequest` in backend/app/main.py */
export interface QueryRequest {
  question: string;
  user_id?: string;
  bypass_cache?: boolean;
  include_repealed?: boolean;
  as_of_year?: number;
  response_mode?: ResponseMode;
}

export interface CrosswalkBadge {
  chunk_id: string;
  status: string;
  supersedes: string[];
  superseded_by: string[];
  summary: string;
}

/** One section of an Act, or one paragraph of a judgment, word for word. */
export interface LawSection {
  section_id: string;
  title: string;
  repealed: boolean;
  passages: { chunk_id: string; text: string }[];
}

/** Matches `QueryResponse` in backend/app/main.py */
export interface QueryResponse {
  answer: string;
  abstained: boolean;
  verified: boolean;
  cited_chunk_ids: string[];
  verification_reason: string;
  repealed_excluded?: boolean;
  crosswalks?: CrosswalkBadge[];
  llm_provider_used?: string;
  /** Filled for "law" answers and when an AI answer was held back. */
  law?: LawSection[];
  /** What was searched for, when the question was not in English. */
  english_question?: string | null;
}

/** Matches `CorpusStatsResponse` in backend/app/ingestion/schemas.py */
export interface CorpusStatsResponse {
  total_chunks: number;
  by_doc_type: Record<string, number>;
  by_status: Record<string, number>;
  active_corpus_version: string | null;
}

/** Matches `HealthResponse` in backend/app/main.py */
export interface HealthResponse {
  status: string;
  service: string;
  database_ready: boolean;
  corpus_indexed_preview: number;
  dense_count: number;
  sparse_count: number;
  active_corpus_version?: string | null;
  corpus_stats?: CorpusStatsResponse | null;
}

/** Matches `ChunkDetailResponse` in backend/app/main.py */
export interface ChunkDetailResponse {
  chunk_id: string;
  doc_type: string;
  status: string;
  act_or_citation: string;
  section_or_para: string;
  parent_heading: string | null;
  year: number;
  court: string | null;
  superseded_by: string[];
  supersedes: string[];
  text: string;
}

/** Matches `EvalRunRequest` in backend/app/main.py */
export interface EvalRunRequest {
  dataset_path?: string;
  top_k: number;
  max_cases?: number;
}

export interface CategoryMetric {
  total_cases: number;
  recall_at_k: number;
  citation_precision?: number;
  temporal_violation_rate: number;
  abstention_accuracy: number;
  false_abstentions?: number;
  missed_abstentions?: number;
  p50_latency_ms: number;
}

export interface EvalSummary {
  total_cases: number;
  recall_at_k: number;
  temporal_violation_rate: number;
  abstention_accuracy: number;
  abstention_precision: number;
  abstention_recall: number;
  p50_latency_ms?: number;
  p95_latency_ms?: number;
  mean_latency_ms?: number;
  tp?: number;
  fp?: number;
  fn?: number;
  tn?: number;
  category_metrics?: Record<string, CategoryMetric>;
  category_breakdown?: Record<string, CategoryMetric>;
}

/** Matches `CaseEvalResult` in evals/run_evals.py */
export interface CaseEvalResult {
  case_id: string;
  category?: string;
  question: string;
  must_abstain: boolean;
  actual_abstained: boolean;
  verified: boolean;
  recall_at_k: number | null;
  citation_precision?: number | null;
  temporal_violation: boolean;
  hit_expected_ids: string[];
  hit_forbidden_ids: string[];
  cited_chunk_ids: string[];
  reason: string;
  latency_ms?: number;
}

/** Matches `EvalRunResponse` in backend/app/main.py */
export interface EvalRunResponse {
  summary: EvalSummary;
  cases: CaseEvalResult[];
}

/** Matches `EvalRunHistoryItem` in backend/app/main.py */
export interface EvalRunHistoryItem {
  id: number;
  created_at: string;
  dataset_path: string;
  top_k: number;
  total_cases: number;
  recall_at_k: number;
  temporal_violation_rate: number;
  abstention_accuracy: number;
  abstention_precision: number;
  abstention_recall: number;
  p50_latency_ms: number;
  p95_latency_ms: number;
  mean_latency_ms?: number;
  tp: number;
  fp: number;
  fn: number;
  tn: number;
  category_metrics?: Record<string, CategoryMetric>;
  category_breakdown?: Record<string, CategoryMetric>;
}

/** Matches `EvalHistoryResponse` in backend/app/main.py */
export interface EvalHistoryResponse {
  count: number;
  runs: EvalRunHistoryItem[];
}

export type ThemeMode = "light" | "dark";

export type ChunkKind = "statute" | "judgment" | "unknown";

export type ChunkStatusHint = "active" | "repealed" | "amended" | "precedent" | "unspecified";

export interface ParsedChunkMeta {
  chunkId: string;
  kind: ChunkKind;
  actOrCitationCode: string;
  displayTitle: string;
  year: number | null;
  sectionOrPara: string | null;
  subsection: string | null;
  court: string | null;
  statusHint: ChunkStatusHint;
  statusLabel: string;
  rawSegments: string[];
}

export type AnswerSegment =
  | { type: "text"; content: string }
  | { type: "citation"; chunkId: string; raw: string };

export type ErrorCategory = "network" | "cors" | "http" | "timeout" | "validation";

export interface ApiErrorInfo {
  category: ErrorCategory;
  title: string;
  message: string;
  statusCode: number | null;
  detail: string | null;
}

export interface HistoryEntry {
  id: string;
  question: string;
  userId: string;
  timestamp: string;
  response: QueryResponse;
  latencyMs: number;
  /** Absent on entries saved before these were recorded. */
  mode?: ResponseMode;
  asOfYear?: number;
  includeRepealed?: boolean;
}
