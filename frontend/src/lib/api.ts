import type {
  ApiErrorInfo,
  ChunkDetailResponse,
  CorpusStatsResponse,
  CrosswalkListResponse,
  EvalHistoryResponse,
  EvalRunRequest,
  EvalRunResponse,
  HealthResponse,
  QueryRequest,
  QueryResponse,
} from "../types/api";

const RAW_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").trim().replace(/\/+$/, "");

/** Builds the target URL using `VITE_API_BASE_URL` if set, otherwise relative path for Vite proxy. */
export function resolveApiUrl(path: string): string {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  return RAW_BASE_URL.length > 0 ? `${RAW_BASE_URL}${normalizedPath}` : normalizedPath;
}

export function getApiBaseLabel(): string {
  return RAW_BASE_URL.length > 0 ? RAW_BASE_URL : "Vite Proxy → localhost:8000";
}

export class NyayaApiError extends Error {
  public readonly info: ApiErrorInfo;

  constructor(info: ApiErrorInfo) {
    super(info.message);
    this.name = "NyayaApiError";
    this.info = info;
  }
}

function extractFastApiDetail(bodyText: string): string | null {
  if (!bodyText.trim()) return null;
  try {
    const parsed: unknown = JSON.parse(bodyText);
    if (typeof parsed === "object" && parsed !== null && "detail" in parsed) {
      const detail = (parsed as { detail: unknown }).detail;
      if (typeof detail === "string") return detail;
      if (Array.isArray(detail)) {
        return detail
          .map((item) => {
            if (typeof item === "object" && item !== null && "msg" in item) {
              const msg = (item as { msg: unknown }).msg;
              return typeof msg === "string" ? msg : JSON.stringify(item);
            }
            return JSON.stringify(item);
          })
          .join("; ");
      }
      return JSON.stringify(detail);
    }
  } catch {
    return bodyText.slice(0, 300);
  }
  return bodyText.slice(0, 300);
}

function normalizeFetchError(err: unknown, url: string): ApiErrorInfo {
  if (err instanceof NyayaApiError) {
    return err.info;
  }

  if (err instanceof DOMException && err.name === "AbortError") {
    return {
      category: "timeout",
      title: "Request cancelled or timed out",
      message: "The legal research request was aborted before completing.",
      statusCode: null,
      detail: null,
    };
  }

  // Browsers throw TypeError for network failures, refused connections, and CORS blocks.
  if (err instanceof TypeError) {
    const isCrossOrigin = RAW_BASE_URL.length > 0;
    return {
      category: isCrossOrigin ? "cors" : "network",
      title: isCrossOrigin ? "Network or CORS error" : "Cannot reach Nyaya-RAG API",
      message: isCrossOrigin
        ? `The browser blocked or could not reach ${url}. Verify the FastAPI server is running and enables CORS for this origin, or clear VITE_API_BASE_URL to use the Vite dev proxy.`
        : "Unable to connect to the FastAPI backend through the dev proxy (http://localhost:8000). Ensure uvicorn is running and try again.",
      statusCode: null,
      detail: err.message,
    };
  }

  return {
    category: "network",
    title: "Unexpected client error",
    message: err instanceof Error ? err.message : "An unknown error occurred while querying the API.",
    statusCode: null,
    detail: null,
  };
}

function isQueryResponse(value: unknown): value is QueryResponse {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate["answer"] === "string" &&
    typeof candidate["abstained"] === "boolean" &&
    typeof candidate["verified"] === "boolean" &&
    Array.isArray(candidate["cited_chunk_ids"]) &&
    candidate["cited_chunk_ids"].every((id) => typeof id === "string") &&
    typeof candidate["verification_reason"] === "string"
  );
}

function isHealthResponse(value: unknown): value is HealthResponse {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate["status"] === "string" &&
    typeof candidate["service"] === "string" &&
    typeof candidate["database_ready"] === "boolean" &&
    typeof candidate["corpus_indexed_preview"] === "number" &&
    typeof candidate["dense_count"] === "number" &&
    typeof candidate["sparse_count"] === "number"
  );
}

function isChunkDetailResponse(value: unknown): value is ChunkDetailResponse {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate["chunk_id"] === "string" &&
    typeof candidate["doc_type"] === "string" &&
    typeof candidate["status"] === "string" &&
    typeof candidate["act_or_citation"] === "string" &&
    typeof candidate["section_or_para"] === "string" &&
    typeof candidate["year"] === "number" &&
    typeof candidate["text"] === "string" &&
    Array.isArray(candidate["superseded_by"]) &&
    Array.isArray(candidate["supersedes"])
  );
}

function isEvalRunResponse(value: unknown): value is EvalRunResponse {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return (
    typeof candidate["summary"] === "object" &&
    candidate["summary"] !== null &&
    Array.isArray(candidate["cases"])
  );
}

function isEvalHistoryResponse(value: unknown): value is EvalHistoryResponse {
  if (typeof value !== "object" || value === null) return false;
  const candidate = value as Record<string, unknown>;
  return typeof candidate["count"] === "number" && Array.isArray(candidate["runs"]);
}

export async function fetchEvalHistory(
  limit = 20,
  signal?: AbortSignal,
): Promise<EvalHistoryResponse> {
  const url = resolveApiUrl(`/evals/history?limit=${encodeURIComponent(String(limit))}`);
  try {
    const init: RequestInit = {
      method: "GET",
      headers: { Accept: "application/json" },
    };
    if (signal !== undefined) {
      init.signal = signal;
    }
    const response = await fetch(url, init);
    if (!response.ok) {
      const text = await response.text().catch(() => "");
      const detail = extractFastApiDetail(text);
      throw new NyayaApiError({
        category: "http",
        title: `History fetch failed (HTTP ${response.status})`,
        message: detail ?? `GET /evals/history returned HTTP ${response.status}.`,
        statusCode: response.status,
        detail,
      });
    }
    const data: unknown = await response.json();
    if (!isEvalHistoryResponse(data)) {
      throw new NyayaApiError({
        category: "validation",
        title: "Malformed eval history payload",
        message: "The backend returned an unexpected /evals/history response shape.",
        statusCode: response.status,
        detail: null,
      });
    }
    return data;
  } catch (err) {
    throw new NyayaApiError(normalizeFetchError(err, url));
  }
}

export async function fetchHealth(signal?: AbortSignal): Promise<HealthResponse> {
  const url = resolveApiUrl("/health");
  try {
    const init: RequestInit = {
      method: "GET",
      headers: { Accept: "application/json" },
    };
    if (signal !== undefined) {
      init.signal = signal;
    }
    const response = await fetch(url, init);
    if (!response.ok) {
      const text = await response.text().catch(() => "");
      throw new NyayaApiError({
        category: "http",
        title: `Health check failed (${response.status})`,
        message: `GET /health returned HTTP ${response.status}.`,
        statusCode: response.status,
        detail: extractFastApiDetail(text),
      });
    }
    const data: unknown = await response.json();
    if (!isHealthResponse(data)) {
      throw new NyayaApiError({
        category: "validation",
        title: "Malformed health payload",
        message: "The backend returned an unexpected /health response shape.",
        statusCode: response.status,
        detail: null,
      });
    }
    return data;
  } catch (err) {
    throw new NyayaApiError(normalizeFetchError(err, url));
  }
}

export async function submitQuery(
  payload: QueryRequest,
  signal?: AbortSignal,
): Promise<QueryResponse> {
  const url = resolveApiUrl("/query");
  try {
    const body: QueryRequest = {
      question: payload.question.trim(),
      user_id: payload.user_id?.trim() || "researcher",
      include_repealed: payload.include_repealed ?? false,
      ...(payload.as_of_year !== undefined ? { as_of_year: payload.as_of_year } : {}),
    };

    const init: RequestInit = {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(body),
    };
    if (signal !== undefined) {
      init.signal = signal;
    }

    const response = await fetch(url, init);

    if (!response.ok) {
      const text = await response.text().catch(() => "");
      const detail = extractFastApiDetail(text);
      const isValidation = response.status === 422;
      throw new NyayaApiError({
        category: isValidation ? "validation" : "http",
        title: isValidation
          ? "Invalid query payload (422)"
          : `Request failed (HTTP ${response.status})`,
        message:
          response.status === 503
            ? "Nyaya-RAG backend services are still initializing or unavailable."
            : response.status >= 500
              ? detail === null && RAW_BASE_URL.length === 0
                ? "The dev proxy received HTTP 500. Ensure FastAPI is running on http://localhost:8000 (with GOOGLE_API_KEY set) and check the backend terminal."
                : "The FastAPI server encountered an error while processing this legal query."
              : detail ?? `POST /query returned HTTP ${response.status}.`,
        statusCode: response.status,
        detail,
      });
    }

    const data: unknown = await response.json();
    if (!isQueryResponse(data)) {
      throw new NyayaApiError({
        category: "validation",
        title: "Unexpected response schema",
        message: "The backend response does not match the QueryResponse contract.",
        statusCode: response.status,
        detail: JSON.stringify(data).slice(0, 300),
      });
    }

    return data;
  } catch (err) {
    throw new NyayaApiError(normalizeFetchError(err, url));
  }
}

export async function fetchCorpusStats(signal?: AbortSignal): Promise<CorpusStatsResponse> {
  const url = resolveApiUrl("/corpus/stats");
  try {
    const init: RequestInit = {
      method: "GET",
      headers: { Accept: "application/json" },
    };
    if (signal !== undefined) {
      init.signal = signal;
    }
    const response = await fetch(url, init);
    if (!response.ok) {
      const text = await response.text().catch(() => "");
      const detail = extractFastApiDetail(text);
      throw new NyayaApiError({
        category: "http",
        title: `Corpus stats failed (HTTP ${response.status})`,
        message: detail ?? `GET /corpus/stats returned HTTP ${response.status}.`,
        statusCode: response.status,
        detail,
      });
    }
    return (await response.json()) as CorpusStatsResponse;
  } catch (err) {
    throw new NyayaApiError(normalizeFetchError(err, url));
  }
}
export async function fetchChunkDetail(
  chunkId: string,
  signal?: AbortSignal,
): Promise<ChunkDetailResponse> {
  const normalized = chunkId.trim().toUpperCase();
  const url = resolveApiUrl(`/chunks/${encodeURIComponent(normalized)}`);
  try {
    const init: RequestInit = {
      method: "GET",
      headers: { Accept: "application/json" },
    };
    if (signal !== undefined) {
      init.signal = signal;
    }
    const response = await fetch(url, init);
    if (!response.ok) {
      const text = await response.text().catch(() => "");
      const detail = extractFastApiDetail(text);
      throw new NyayaApiError({
        category: "http",
        title:
          response.status === 404
            ? `Chunk not found (${normalized})`
            : `Chunk lookup failed (${response.status})`,
        message: detail ?? `GET /chunks/${normalized} returned HTTP ${response.status}.`,
        statusCode: response.status,
        detail,
      });
    }
    const data: unknown = await response.json();
    if (!isChunkDetailResponse(data)) {
      throw new NyayaApiError({
        category: "validation",
        title: "Malformed chunk payload",
        message: "The backend returned an unexpected /chunks response shape.",
        statusCode: response.status,
        detail: null,
      });
    }
    return data;
  } catch (err) {
    throw new NyayaApiError(normalizeFetchError(err, url));
  }
}

export async function fetchCrosswalkMappings(
  query?: string,
  signal?: AbortSignal,
): Promise<CrosswalkListResponse> {
  const qs = query && query.trim().length > 0 ? `?q=${encodeURIComponent(query.trim())}` : "";
  const url = resolveApiUrl(`/crosswalk${qs}`);
  try {
    const init: RequestInit = {
      method: "GET",
      headers: { Accept: "application/json" },
    };
    if (signal !== undefined) {
      init.signal = signal;
    }
    const response = await fetch(url, init);
    if (!response.ok) {
      const text = await response.text().catch(() => "");
      const detail = extractFastApiDetail(text);
      throw new NyayaApiError({
        category: "http",
        title: `Crosswalk lookup failed (HTTP ${response.status})`,
        message: detail ?? `GET /crosswalk returned HTTP ${response.status}.`,
        statusCode: response.status,
        detail,
      });
    }
    return (await response.json()) as CrosswalkListResponse;
  } catch (err) {
    throw new NyayaApiError(normalizeFetchError(err, url));
  }
}

export async function runEvaluations(
  payload: EvalRunRequest,
  signal?: AbortSignal,
): Promise<EvalRunResponse> {
  const url = resolveApiUrl("/evals");
  try {
    const init: RequestInit = {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      body: JSON.stringify(payload),
    };
    if (signal !== undefined) {
      init.signal = signal;
    }
    const response = await fetch(url, init);
    if (!response.ok) {
      const text = await response.text().catch(() => "");
      const detail = extractFastApiDetail(text);
      throw new NyayaApiError({
        category: "http",
        title: `Evaluation run failed (HTTP ${response.status})`,
        message: detail ?? `POST /evals returned HTTP ${response.status}.`,
        statusCode: response.status,
        detail,
      });
    }
    const data: unknown = await response.json();
    if (!isEvalRunResponse(data)) {
      throw new NyayaApiError({
        category: "validation",
        title: "Malformed evals payload",
        message: "The backend returned an unexpected /evals response shape.",
        statusCode: response.status,
        detail: null,
      });
    }
    return data;
  } catch (err) {
    throw new NyayaApiError(normalizeFetchError(err, url));
  }
}
