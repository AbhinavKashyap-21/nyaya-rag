import { resolveApiUrl } from "./api";

/** Message is safe to show to a reader. */
export class StudyApiError extends Error {}

async function request<T>(path: string, isValid: (v: unknown) => v is T, body?: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(resolveApiUrl(path), {
      ...(body !== undefined
        ? { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }
        : {}),
      ...(signal !== undefined ? { signal } : {}),
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "AbortError") throw err;
    throw new StudyApiError("The server can’t be reached. Check your connection and try again.");
  }
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = typeof data === "object" && data !== null ? (data as { detail?: unknown }).detail : null;
    if (response.status === 429) throw new StudyApiError("Too many requests. Wait a minute, then try again.");
    throw new StudyApiError(
      typeof detail === "string" ? detail : "That didn’t work. Try again in a moment.",
    );
  }
  if (!isValid(data)) throw new StudyApiError("The server sent an unexpected reply. Try again.");
  return data;
}

/** Saves a reader's pick. Call it only once they have agreed to share. */
export const sharePick = (question: string, shown: string[], rightSection: string | null): Promise<unknown> =>
  request("/feedback", (v): v is unknown => v !== undefined, {
    question: question.slice(0, 1000),
    shown,
    right_section: rightSection,
    agreed_to_share: true,
  });

const isObject = (v: unknown): v is Record<string, unknown> => typeof v === "object" && v !== null;

export interface Counter {
  argument: string;
  bench_question: string;
  sources: { chunk_id: string; text: string }[];
}
export const fetchCounter = (
  body: { proposition: string; argument: string; previous: string[] },
  signal?: AbortSignal,
): Promise<Counter> =>
  request(
    "/study/counter",
    (v): v is Counter => isObject(v) && typeof v["argument"] === "string" && Array.isArray(v["sources"]),
    body,
    signal,
  );

export const translateText = (text: string, language: string, signal?: AbortSignal): Promise<{ text: string }> =>
  request(
    "/study/translate",
    (v): v is { text: string } => isObject(v) && typeof v["text"] === "string",
    { text, language },
    signal,
  );

export interface JudgmentSummary {
  citation: string;
  title: string;
  year: number;
  paragraphs: number;
}
export const fetchJudgments = (): Promise<JudgmentSummary[]> =>
  request("/judgments", (v): v is JudgmentSummary[] => Array.isArray(v));

export interface JudgmentParagraph {
  chunk_id: string;
  label: string;
  text: string;
  /** A headnote or a passage quoted from elsewhere, so not this court’s own paragraph. */
  quoted: boolean;
}
export interface JudgmentDetail {
  citation: string;
  title: string;
  paragraphs: JudgmentParagraph[];
}
export const fetchJudgment = (citation: string): Promise<JudgmentDetail> =>
  request(
    `/judgments/${encodeURIComponent(citation)}`,
    (v): v is JudgmentDetail => isObject(v) && Array.isArray(v["paragraphs"]),
  );
