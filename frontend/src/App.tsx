import { BookText } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";

import { AnswerPanel } from "./components/AnswerPanel";
import { ChunkInspector } from "./components/ChunkInspector";
import { CrosswalkModal } from "./components/CrosswalkModal";
import { ErrorBanner } from "./components/ErrorBanner";
import { EvalModal } from "./components/EvalModal";
import { Footer } from "./components/Footer";
import { HistorySidebar } from "./components/HistorySidebar";
import { LoadingPipeline } from "./components/LoadingPipeline";
import { OpeningSplash } from "./components/OpeningSplash";
import { QueryWorkbench } from "./components/QueryWorkbench";
import { ServiceDownScreen } from "./components/ServiceDownScreen";
import { TopBar } from "./components/TopBar";
import {
  NyayaApiError,
  fetchChunkDetail,
  fetchCorpusStats,
  fetchHealth,
  getApiBaseLabel,
  submitQuery,
} from "./lib/api";
import { DEFAULT_USER_ID, QUESTION_MIN_LENGTH } from "./lib/constants";
import type {
  ApiErrorInfo,
  ChunkDetailResponse,
  CorpusStatsResponse,
  HealthResponse,
  HistoryEntry,
  ResponseMode,
  ThemeMode,
} from "./types/api";

const HISTORY_STORAGE_KEY = "nyaya-session-history-v1";
const THEME_STORAGE_KEY = "nyaya-theme";
const MAX_HISTORY_ITEMS = 18;

function loadInitialTheme(): ThemeMode {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "dark" || saved === "light") return saved;
  } catch {
    // ignore storage errors
  }
  return "light";
}

function loadSessionHistory(): HistoryEntry[] {
  try {
    const raw = sessionStorage.getItem(HISTORY_STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    return Array.isArray(parsed) ? (parsed as HistoryEntry[]) : [];
  } catch {
    return [];
  }
}

function loadUrlParams(): { q: string; chunk: string | null } {
  try {
    const params = new URLSearchParams(window.location.search);
    const q = (params.get("q") ?? "").trim().replace(/^["']+|["']+$/g, "").trim();
    const rawChunk = params.get("chunk")?.trim().toUpperCase() ?? "";
    return { q, chunk: rawChunk.length > 0 ? rawChunk : null };
  } catch {
    return { q: "", chunk: null };
  }
}

export function App() {
  const [urlInitial] = useState(loadUrlParams);
  const [theme, setTheme] = useState<ThemeMode>(loadInitialTheme);
  const [question, setQuestion] = useState(() => urlInitial.q);
  const [userId, setUserId] = useState(DEFAULT_USER_ID);
  const [includeRepealed, setIncludeRepealed] = useState(false);
  const [asOfYear, setAsOfYear] = useState<number | undefined>(2026);
  const [responseMode, setResponseMode] = useState<ResponseMode>("research");
  const [crosswalkModalOpen, setCrosswalkModalOpen] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<ApiErrorInfo | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>(loadSessionHistory);
  const [activeEntry, setActiveEntry] = useState<HistoryEntry | null>(() => {
    const initial = loadSessionHistory();
    if (urlInitial.q.length > 0) {
      return initial.find((item) => item.question === urlInitial.q) ?? null;
    }
    return initial[0] ?? null;
  });

  const [selectedChunkId, setSelectedChunkId] = useState<string | null>(() => urlInitial.chunk);
  const [focusNonce, setFocusNonce] = useState(() => (urlInitial.chunk !== null ? 1 : 0));
  const [expandedIds, setExpandedIds] = useState<Set<string>>(() =>
    urlInitial.chunk !== null ? new Set([urlInitial.chunk]) : new Set(),
  );

  const [chunkCache, setChunkCache] = useState<Record<string, ChunkDetailResponse>>({});
  const [loadingChunkIds, setLoadingChunkIds] = useState<Set<string>>(() => new Set());
  const [chunkErrors, setChunkErrors] = useState<Record<string, string>>({});

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [corpusStats, setCorpusStats] = useState<CorpusStatsResponse | null>(null);
  const [healthStatus, setHealthStatus] = useState<"checking" | "online" | "offline">("checking");
  const [healthError, setHealthError] = useState<ApiErrorInfo | null>(null);
  const [viewOfflineHistory, setViewOfflineHistory] = useState(false);
  const [evalModalOpen, setEvalModalOpen] = useState(false);

  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const activeAbortRef = useRef<AbortController | null>(null);
  const lastSubmittedRef = useRef<{ question: string; userId: string } | null>(null);
  const didBootQueryRef = useRef(false);

  useEffect(() => {
    document.documentElement.setAttribute("data-theme", theme);
    try {
      localStorage.setItem(THEME_STORAGE_KEY, theme);
    } catch {
      // ignore storage errors
    }
  }, [theme]);

  useEffect(() => {
    try {
      sessionStorage.setItem(HISTORY_STORAGE_KEY, JSON.stringify(history));
    } catch {
      // ignore storage errors
    }
  }, [history]);

  const checkHealth = useCallback(async () => {
    setHealthStatus("checking");
    try {
      const data = await fetchHealth();
      setHealth(data);
      if (data.corpus_stats !== undefined && data.corpus_stats !== null) {
        setCorpusStats(data.corpus_stats);
      } else {
        void fetchCorpusStats()
          .then((stats) => setCorpusStats(stats))
          .catch(() => undefined);
      }
      setHealthError(null);
      setHealthStatus("online");
      setViewOfflineHistory(false);
    } catch (err) {
      setHealth(null);
      setCorpusStats(null);
      setHealthError(
        err instanceof NyayaApiError
          ? err.info
          : {
              category: "network",
              title: "Backend unreachable",
              message: err instanceof Error ? err.message : "Failed to reach /health.",
              statusCode: 503,
              detail: null,
            },
      );
      setHealthStatus("offline");
    }
  }, []);

  useEffect(() => {
    void checkHealth();
  }, [checkHealth]);

  const loadChunkDetail = useCallback(
    async (rawId: string) => {
      const normalized = rawId.trim().toUpperCase();
      if (!normalized || chunkCache[normalized] !== undefined || loadingChunkIds.has(normalized)) {
        return;
      }

      setLoadingChunkIds((prev) => {
        const next = new Set(prev);
        next.add(normalized);
        return next;
      });
      setChunkErrors((prev) => {
        if (prev[normalized] === undefined) return prev;
        const next = { ...prev };
        delete next[normalized];
        return next;
      });

      try {
        const detail = await fetchChunkDetail(normalized);
        setChunkCache((prev) => ({ ...prev, [normalized]: detail }));
      } catch (err) {
        const msg =
          err instanceof NyayaApiError
            ? err.info.message
            : err instanceof Error
              ? err.message
              : "Failed to load verbatim chunk.";
        setChunkErrors((prev) => ({ ...prev, [normalized]: msg }));
      } finally {
        setLoadingChunkIds((prev) => {
          const next = new Set(prev);
          next.delete(normalized);
          return next;
        });
      }
    },
    [chunkCache, loadingChunkIds],
  );

  // Global keyboard shortcuts: `/` to focus composer, `Escape` to clear selected citation
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (evalModalOpen) return;

      if (e.key === "Escape" && selectedChunkId !== null) {
        setSelectedChunkId(null);
        return;
      }

      if (e.key !== "/" || e.metaKey || e.ctrlKey || e.altKey) return;
      const target = e.target;
      const isEditing =
        target instanceof HTMLInputElement ||
        target instanceof HTMLTextAreaElement ||
        (target instanceof HTMLElement && target.isContentEditable);

      if (!isEditing) {
        e.preventDefault();
        textareaRef.current?.focus();
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [selectedChunkId, evalModalOpen]);

  // Sync active query (?q=) and selected citation (?chunk=) with URL params
  useEffect(() => {
    try {
      const url = new URL(window.location.href);
      const activeQ = activeEntry?.question ?? "";
      if (activeQ.length > 0) {
        url.searchParams.set("q", activeQ);
      } else {
        url.searchParams.delete("q");
      }

      if (selectedChunkId !== null && selectedChunkId.length > 0) {
        url.searchParams.set("chunk", selectedChunkId);
      } else {
        url.searchParams.delete("chunk");
      }

      const nextUrl = `${url.pathname}${url.search}${url.hash}`;
      window.history.replaceState(null, "", nextUrl);
    } catch {
      // ignore history API errors
    }
  }, [activeEntry, selectedChunkId]);

  const executeQuery = useCallback(
    async (
      rawQuestion: string,
      rawUserId: string,
      withRepealed = false,
      requestedAsOfYear = asOfYear,
      requestedMode = responseMode,
      bypassCache = false,
    ) => {
      const trimmedQuestion = rawQuestion.trim();
      const normalizedUserId = rawUserId.trim() || DEFAULT_USER_ID;

      if (trimmedQuestion.length < QUESTION_MIN_LENGTH) {
        setError({
          category: "validation",
          title: "Question too short",
          message: `Please enter at least ${QUESTION_MIN_LENGTH} characters before submitting.`,
          statusCode: null,
          detail: null,
        });
        return;
      }

      activeAbortRef.current?.abort();
      const controller = new AbortController();
      activeAbortRef.current = controller;
      lastSubmittedRef.current = { question: trimmedQuestion, userId: normalizedUserId };

      setIsLoading(true);
      setError(null);

      const startedAt = performance.now();

      try {
        const response = await submitQuery(
          {
            question: trimmedQuestion,
            user_id: normalizedUserId,
            bypass_cache: bypassCache,
            include_repealed: withRepealed,
            response_mode: requestedMode,
            ...(requestedAsOfYear !== undefined ? { as_of_year: requestedAsOfYear } : {}),
          },
          controller.signal,
        );
        const latencyMs = Math.max(0, performance.now() - startedAt);
        const entry: HistoryEntry = {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          question: trimmedQuestion,
          userId: normalizedUserId,
          timestamp: new Date().toISOString(),
          response,
          latencyMs,
        };

        setSelectedChunkId(null);
        setExpandedIds(new Set());
        setActiveEntry(entry);
        setHistory((prev) => [entry, ...prev].slice(0, MAX_HISTORY_ITEMS));
        void checkHealth();
      } catch (err) {
        if (controller.signal.aborted) {
          return;
        }
        if (err instanceof NyayaApiError) {
          setError(err.info);
        } else {
          setError({
            category: "network",
            title: "Query failed",
            message: err instanceof Error ? err.message : "An unexpected error occurred.",
            statusCode: null,
            detail: null,
          });
        }
      } finally {
        if (activeAbortRef.current === controller) {
          activeAbortRef.current = null;
          setIsLoading(false);
        }
      }
    },
    [asOfYear, checkHealth, responseMode],
  );

  const handleSubmit = () => {
    const isSamePrompt =
      activeEntry !== null && activeEntry.question.trim() === question.trim();
    void executeQuery(
      question,
      userId,
      includeRepealed,
      asOfYear,
      responseMode,
      isSamePrompt,
    );
  };

  useEffect(() => {
    if (didBootQueryRef.current) return;
    didBootQueryRef.current = true;

    if (urlInitial.chunk !== null) {
      void loadChunkDetail(urlInitial.chunk);
    }
    if (urlInitial.q.length >= QUESTION_MIN_LENGTH && activeEntry === null) {
      void executeQuery(urlInitial.q, DEFAULT_USER_ID, includeRepealed);
    }
  }, [urlInitial, activeEntry, loadChunkDetail, executeQuery, includeRepealed]);

  const handleSelectSample = (sampleQuestion: string) => {
    setQuestion(sampleQuestion);
    textareaRef.current?.focus();
    void executeQuery(sampleQuestion, userId, includeRepealed);
  };

  const handleCancel = () => {
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    setIsLoading(false);
  };

  const handleRetry = () => {
    const last = lastSubmittedRef.current;
    if (last !== null) {
      void executeQuery(last.question, last.userId, includeRepealed, asOfYear, responseMode, true);
    } else if (question.trim().length >= QUESTION_MIN_LENGTH) {
      void executeQuery(question, userId, includeRepealed, asOfYear, responseMode, true);
    }
  };

  const handleSelectHistory = (entry: HistoryEntry) => {
    setActiveEntry(entry);
    setQuestion(entry.question);
    setUserId(entry.userId);
    setError(null);
    setSelectedChunkId(null);
    setExpandedIds(new Set());
  };

  const handleClearHistory = () => {
    setHistory([]);
    try {
      sessionStorage.removeItem(HISTORY_STORAGE_KEY);
    } catch {
      // ignore storage errors
    }
  };

  const handleSelectChunk = (chunkId: string) => {
    const normalized = chunkId.trim().toUpperCase();
    setSelectedChunkId(normalized);
    setFocusNonce((n) => n + 1);
    setExpandedIds((prev) => {
      const next = new Set(prev);
      next.add(normalized);
      return next;
    });
    void loadChunkDetail(normalized);
  };

  const handleToggleExpand = (chunkId: string) => {
    const normalized = chunkId.trim().toUpperCase();
    const willExpand = !expandedIds.has(normalized);
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(normalized)) {
        next.delete(normalized);
      } else {
        next.add(normalized);
      }
      return next;
    });
    if (willExpand) {
      void loadChunkDetail(normalized);
    }
  };

  // Sync active query (?q=) and selected citation (?chunk=) with URL params
  useEffect(() => {
    try {
      const url = new URL(window.location.href);
      const activeQ = activeEntry?.question ?? "";
      if (activeQ.length > 0) {
        url.searchParams.set("q", activeQ);
      } else {
        url.searchParams.delete("q");
      }

      if (selectedChunkId !== null && selectedChunkId.length > 0) {
        url.searchParams.set("chunk", selectedChunkId);
      } else {
        url.searchParams.delete("chunk");
      }

      const nextUrl = `${url.pathname}${url.search}${url.hash}`;
      window.history.replaceState(null, "", nextUrl);
    } catch {
      // ignore history API errors
    }
  }, [activeEntry, selectedChunkId]);

  useEffect(() => {
    if (didBootQueryRef.current) return;
    didBootQueryRef.current = true;

    if (urlInitial.chunk !== null) {
      void loadChunkDetail(urlInitial.chunk);
    }
    if (
      urlInitial.q.length >= QUESTION_MIN_LENGTH &&
      activeEntry === null
    ) {
      void executeQuery(urlInitial.q, DEFAULT_USER_ID);
    }
  }, [urlInitial, activeEntry, loadChunkDetail, executeQuery]);

  return (
    <div className="app-shell">
      <OpeningSplash backendReady={healthStatus !== "checking"} />
      <TopBar
        theme={theme}
        onToggleTheme={() => setTheme((prev) => (prev === "light" ? "dark" : "light"))}
        health={health}
        corpusStats={corpusStats}
        healthStatus={healthStatus}
        onRefreshHealth={() => void checkHealth()}
        onOpenCrosswalk={() => setCrosswalkModalOpen(true)}
        onOpenEvals={() => setEvalModalOpen(true)}
        apiBaseLabel={getApiBaseLabel()}
      />

      {(healthStatus === "offline" || (healthStatus === "checking" && healthError !== null)) &&
      !viewOfflineHistory ? (
        <ServiceDownScreen
          error={healthError}
          isChecking={healthStatus === "checking"}
          cachedHistoryCount={history.length}
          onRetry={() => void checkHealth()}
          onViewCachedHistory={() => setViewOfflineHistory(true)}
        />
      ) : (
        <main className="workspace-grid">
        <HistorySidebar
          entries={history}
          activeEntryId={activeEntry?.id ?? null}
          onSelectEntry={handleSelectHistory}
          onClearHistory={handleClearHistory}
        />

        <div className="center-column">
          <div className="editorial-intro">
            <h2 className="editorial-heading">Indian Statutory &amp; Precedent Research</h2>
            <p className="editorial-lead">
              Every legal claim is anchored to deterministic chunk identifiers across BNS, BNSS,
              BSA, and Supreme Court judgments—with strict entailment checks and abstention when
              evidence is absent.
            </p>
          </div>

          <QueryWorkbench
            question={question}
            userId={userId}
            includeRepealed={includeRepealed}
            asOfYear={asOfYear}
            responseMode={responseMode}
            isLoading={isLoading}
            hasActiveResult={activeEntry !== null || isLoading || error !== null}
            textareaRef={textareaRef}
            onQuestionChange={setQuestion}
            onUserIdChange={setUserId}
            onIncludeRepealedChange={setIncludeRepealed}
            onAsOfYearChange={setAsOfYear}
            onResponseModeChange={setResponseMode}
            onSubmit={handleSubmit}
            onSelectSample={handleSelectSample}
          />

          {isLoading && <LoadingPipeline onCancel={handleCancel} />}

          {error !== null && !isLoading && (
            <ErrorBanner
              error={error}
              onRetry={handleRetry}
              onDismiss={() => setError(null)}
            />
          )}

          {activeEntry !== null && !isLoading && (
            <AnswerPanel
              question={activeEntry.question}
              response={activeEntry.response}
              latencyMs={activeEntry.latencyMs}
              selectedChunkId={selectedChunkId}
              chunkCache={chunkCache}
              onSelectChunk={handleSelectChunk}
              onSubmitFollowUp={(followUpQuestion) => {
                setQuestion(followUpQuestion);
                void executeQuery(followUpQuestion, userId, includeRepealed);
              }}
              onNewQuery={() => {
                setQuestion("");
                textareaRef.current?.focus();
                textareaRef.current?.scrollIntoView({ behavior: "smooth", block: "center" });
              }}
              onRetryFresh={() => {
                void executeQuery(
                  activeEntry.question,
                  activeEntry.userId,
                  includeRepealed,
                  asOfYear,
                  responseMode,
                  true,
                );
              }}
            />
          )}

          {activeEntry === null && !isLoading && error === null && (
            <section className="empty-workbench" aria-label="Getting started">
              <div className="empty-icon-ring" aria-hidden="true">
                <BookText size={19} />
              </div>
              <h3 className="empty-title">Ready for citation-grounded research</h3>
              <p className="empty-copy">
                Select one of the sample evaluations above or enter a question in the workbench to
                run hybrid retrieval, statutory crosswalk lookup, and strict entailment
                verification.
              </p>
            </section>
          )}
        </div>

        <ChunkInspector
          response={activeEntry?.response ?? null}
          selectedChunkId={selectedChunkId}
          focusNonce={focusNonce}
          expandedIds={expandedIds}
          chunkCache={chunkCache}
          loadingChunkIds={loadingChunkIds}
          chunkErrors={chunkErrors}
          onToggleExpand={handleToggleExpand}
          onSelectChunk={handleSelectChunk}
        />
      </main>
      )}

      <CrosswalkModal
        isOpen={crosswalkModalOpen}
        onClose={() => setCrosswalkModalOpen(false)}
        onSelectMapping={(sampleQuestion) => {
          setQuestion(sampleQuestion);
          setIncludeRepealed(true);
          void executeQuery(sampleQuestion, userId, true, asOfYear, responseMode);
        }}
      />

      <EvalModal isOpen={evalModalOpen} onClose={() => setEvalModalOpen(false)} />

      <Footer />
    </div>
  );
}
export default App;
