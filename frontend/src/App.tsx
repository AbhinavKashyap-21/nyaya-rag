import {
  ArrowLeftRight,
  BookMarked,
  FlaskConical,
  GraduationCap,
  History,
  MessageSquarePlus,
  Moon,
  Sun,
  Swords,
} from "lucide-react";
import { Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";

import { AnswerPanel } from "./components/AnswerPanel";
import { CommandPalette, type PaletteAction } from "./components/CommandPalette";
import { Composer, RESPONSE_MODES } from "./components/Composer";
import { ErrorBanner } from "./components/ErrorBanner";
import { EvalModal } from "./components/EvalModal";
import { Footer } from "./components/Footer";
import { Guilloche } from "./components/Guilloche";
import { Header } from "./components/Header";
import { HistoryList } from "./components/HistoryList";
import { CURRENT_YEAR, FIRST_YEAR, SWITCH_YEAR } from "./components/LawTimeline";
import { LoadingPipeline } from "./components/LoadingPipeline";
import { ServiceDownScreen } from "./components/ServiceDownScreen";
import { Sheet } from "./components/Sheet";
import { SourceCard } from "./components/SourceCard";
import { SourceList } from "./components/SourceList";
import { Ticket } from "./components/Ticket";
import { type View, ViewNav, viewFromHash } from "./components/ViewNav";
import { useMediaQuery } from "./hooks/useMediaQuery";
import { useStoredState } from "./hooks/useStoredState";
import {
  NyayaApiError,
  fetchChunkDetail,
  fetchCorpusStats,
  fetchHealth,
  submitQuery,
} from "./lib/api";
import { type CasebookItem, isCasebook, toCasebookItem } from "./lib/casebook";
import { DEFAULT_USER_ID, QUESTION_MIN_LENGTH, SAMPLE_PROMPTS } from "./lib/constants";
import {
  MAPPINGS,
  type SectionMapping,
  transitionQuestion,
} from "./lib/crosswalk";
import type {
  ApiErrorInfo,
  ChunkDetailResponse,
  CorpusStatsResponse,
  HealthResponse,
  HistoryEntry,
  ResponseMode,
  ThemeMode,
} from "./types/api";
import { CasebookView } from "./views/CasebookView";
import { ConvertView } from "./views/ConvertView";
import { DrillView } from "./views/DrillView";

const StudyView = lazy(() => import("./views/study/StudyView").then((m) => ({ default: m.StudyView })));

const HISTORY_STORAGE_KEY = "nyaya-session-history-v1";
const THEME_STORAGE_KEY = "nyaya-theme";
const CASEBOOK_STORAGE_KEY = "nyaya-casebook-v1";
const MAX_HISTORY_ITEMS = 18;
const MAX_PREFETCHED_SOURCES = 8;

interface QuerySettings {
  mode: ResponseMode;
  year: number;
  includeRepealed: boolean;
  bypassCache?: boolean;
}

function loadInitialTheme(): ThemeMode {
  try {
    const saved = localStorage.getItem(THEME_STORAGE_KEY);
    if (saved === "dark" || saved === "light") return saved;
  } catch {
    // ignore storage errors
  }
  return window.matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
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

function loadUrlParams() {
  const params = new URLSearchParams(window.location.search);
  const q = (params.get("q") ?? "").trim().replace(/^["']+|["']+$/g, "").trim();
  const chunk = params.get("chunk")?.trim().toUpperCase() || null;
  const mode = RESPONSE_MODES.find((m) => m.id === params.get("mode"))?.id ?? "law";
  const rawYear = Number(params.get("year"));
  const year =
    Number.isInteger(rawYear) && rawYear >= FIRST_YEAR && rawYear <= CURRENT_YEAR
      ? rawYear
      : CURRENT_YEAR;
  const repealed = params.has("repealed") ? params.get("repealed") === "1" : year < SWITCH_YEAR;
  return { q, chunk, mode, year, repealed };
}

export function App() {
  const [urlInitial] = useState(loadUrlParams);
  const [theme, setTheme] = useState<ThemeMode>(loadInitialTheme);
  const [view, setView] = useState<View>(() => viewFromHash(window.location.hash));
  const [studyTab, setStudyTab] = useState(() => window.location.hash.split("/")[1] ?? "");
  const [question, setQuestion] = useState(urlInitial.q);
  const [userId, setUserId] = useState(DEFAULT_USER_ID);
  const [includeRepealed, setIncludeRepealed] = useState(urlInitial.repealed);
  const [asOfYear, setAsOfYear] = useState(urlInitial.year);
  const [responseMode, setResponseMode] = useState<ResponseMode>(urlInitial.mode);

  const [pendingQuestion, setPendingQuestion] = useState<string | null>(null);
  const [error, setError] = useState<ApiErrorInfo | null>(null);
  const [history, setHistory] = useState<HistoryEntry[]>(loadSessionHistory);
  const [activeEntry, setActiveEntry] = useState<HistoryEntry | null>(() =>
    urlInitial.q.length > 0
      ? (history.find(
          (item) =>
            item.question === urlInitial.q &&
            (item.mode ?? "research") === urlInitial.mode &&
            (item.asOfYear ?? CURRENT_YEAR) === urlInitial.year &&
            (item.includeRepealed ?? false) === urlInitial.repealed,
        ) ?? null)
      : null,
  );

  const [selectedChunkId, setSelectedChunkId] = useState<string | null>(urlInitial.chunk);
  const [focusNonce, setFocusNonce] = useState(urlInitial.chunk !== null ? 1 : 0);
  const [expandedIds, setExpandedIds] = useState<ReadonlySet<string>>(
    () => new Set(urlInitial.chunk !== null ? [urlInitial.chunk] : []),
  );
  const [chunkCache, setChunkCache] = useState<Record<string, ChunkDetailResponse>>({});
  const [chunkErrors, setChunkErrors] = useState<Record<string, string>>({});
  const chunkRequests = useRef(new Map<string, Promise<ChunkDetailResponse | null>>());
  const sectionRequests = useRef(new Map<string, Promise<ChunkDetailResponse | null>>());

  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [corpusStats, setCorpusStats] = useState<CorpusStatsResponse | null>(null);
  const [healthStatus, setHealthStatus] = useState<"checking" | "online" | "offline">("checking");
  const [healthError, setHealthError] = useState<ApiErrorInfo | null>(null);
  const [viewOfflineHistory, setViewOfflineHistory] = useState(false);

  const [mappingKey, setMappingKey] = useState("IPC 420");
  const [casebook, setCasebook] = useStoredState<CasebookItem[]>(CASEBOOK_STORAGE_KEY, [], isCasebook);

  const [evalModalOpen, setEvalModalOpen] = useState(false);
  const [paletteOpen, setPaletteOpen] = useState(false);
  const [historyOpen, setHistoryOpen] = useState(false);
  const isNarrow = useMediaQuery("(max-width: 899px)");

  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const activeAbortRef = useRef<AbortController | null>(null);
  const lastSubmittedRef = useRef<{ question: string; settings: QuerySettings } | null>(null);
  const didBootQueryRef = useRef(false);

  const isLoading = pendingQuestion !== null;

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

  useEffect(() => {
    const onHashChange = () => {
      setView(viewFromHash(window.location.hash));
      setStudyTab(window.location.hash.split("/")[1] ?? "");
      window.scrollTo({ top: 0, behavior: "instant" });
    };
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  const goTo = useCallback((next: View) => {
    window.location.hash = next;
  }, []);

  const checkHealth = useCallback(async () => {
    setHealthStatus("checking");
    try {
      const data = await fetchHealth();
      setHealth(data);
      if (data.corpus_stats !== undefined && data.corpus_stats !== null) {
        setCorpusStats(data.corpus_stats);
      } else {
        void fetchCorpusStats()
          .then(setCorpusStats)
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

  const loadChunk = useCallback((rawId: string): Promise<ChunkDetailResponse | null> => {
    const id = rawId.trim().toUpperCase();
    const existing = chunkRequests.current.get(id);
    if (existing !== undefined) return existing;

    setChunkErrors((prev) => {
      if (prev[id] === undefined) return prev;
      const next = { ...prev };
      delete next[id];
      return next;
    });
    const request = fetchChunkDetail(id)
      .then((detail) => {
        setChunkCache((prev) => ({ ...prev, [id]: detail }));
        return detail;
      })
      .catch((err: unknown) => {
        chunkRequests.current.delete(id);
        const notFound = err instanceof NyayaApiError && err.info.statusCode === 404;
        setChunkErrors((prev) => ({
          ...prev,
          [id]: notFound
            ? "This section’s text isn’t in the library."
            : "The text couldn’t be loaded. Close and open this source to try again.",
        }));
        return null;
      });
    chunkRequests.current.set(id, request);
    return request;
  }, []);

  const loadSection = useCallback((id: string): Promise<ChunkDetailResponse | null> => {
    const existing = sectionRequests.current.get(id);
    if (existing !== undefined) return existing;
    const request = fetchChunkDetail(id, { wholeSection: true }).catch(() => {
      sectionRequests.current.delete(id);
      return null;
    });
    sectionRequests.current.set(id, request);
    return request;
  }, []);

  useEffect(() => {
    for (const id of activeEntry?.response.cited_chunk_ids.slice(0, MAX_PREFETCHED_SOURCES) ?? []) {
      void loadChunk(id);
    }
  }, [activeEntry, loadChunk]);

  const focusComposer = useCallback(() => {
    goTo("ask");
    window.setTimeout(() => {
      window.scrollTo({ top: 0 });
      textareaRef.current?.focus();
    }, 60);
  }, [goTo]);

  // `/` focuses the question box, Ctrl/Cmd+K opens search, Escape clears the selected source
  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key.toLowerCase() === "k" && (e.metaKey || e.ctrlKey)) {
        e.preventDefault();
        if (!evalModalOpen) setPaletteOpen((prev) => !prev);
        return;
      }
      if (evalModalOpen || document.querySelector("dialog[open]") !== null) return;
      if (e.key === "Escape") {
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
        focusComposer();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [evalModalOpen, focusComposer]);

  // Keep the address bar shareable: question, format, year and open source
  useEffect(() => {
    if (activeEntry === null && pendingQuestion !== null) return;
    const url = new URL(window.location.href);
    const setOrDelete = (key: string, value: string | null) => {
      if (value !== null) url.searchParams.set(key, value);
      else url.searchParams.delete(key);
    };
    const mode = activeEntry?.mode ?? "law";
    const year = activeEntry?.asOfYear ?? CURRENT_YEAR;
    const repealed = activeEntry?.includeRepealed ?? false;
    setOrDelete("q", activeEntry?.question ?? null);
    setOrDelete("mode", mode !== "law" ? mode : null);
    setOrDelete("year", year !== CURRENT_YEAR ? String(year) : null);
    setOrDelete("repealed", repealed !== year < SWITCH_YEAR ? (repealed ? "1" : "0") : null);
    setOrDelete("chunk", selectedChunkId);
    window.history.replaceState(null, "", `${url.pathname}${url.search}${url.hash}`);
  }, [activeEntry, pendingQuestion, selectedChunkId]);

  const executeQuery = useCallback(
    async (rawQuestion: string, settings: QuerySettings) => {
      const trimmed = rawQuestion.trim();
      if (trimmed.length < QUESTION_MIN_LENGTH) return;

      activeAbortRef.current?.abort();
      const controller = new AbortController();
      activeAbortRef.current = controller;
      lastSubmittedRef.current = { question: trimmed, settings };

      goTo("ask");
      setQuestion(trimmed);
      setPendingQuestion(trimmed);
      setError(null);
      setSelectedChunkId(null);
      window.scrollTo({ top: 0 });

      const normalizedUserId = userId.trim() || DEFAULT_USER_ID;
      const startedAt = performance.now();

      try {
        const response = await submitQuery(
          {
            question: trimmed,
            user_id: normalizedUserId,
            bypass_cache: settings.bypassCache ?? false,
            include_repealed: settings.includeRepealed,
            response_mode: settings.mode,
            as_of_year: settings.year,
          },
          controller.signal,
        );
        const entry: HistoryEntry = {
          id: `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
          question: trimmed,
          userId: normalizedUserId,
          timestamp: new Date().toISOString(),
          response,
          latencyMs: Math.max(0, performance.now() - startedAt),
          mode: settings.mode,
          asOfYear: settings.year,
          includeRepealed: settings.includeRepealed,
        };
        const firstSource = response.cited_chunk_ids[0]?.trim().toUpperCase();
        // The law is already on the page in full, so its source cards start folded.
        setExpandedIds(new Set(firstSource !== undefined && !response.law?.length ? [firstSource] : []));
        setActiveEntry(entry);
        setHistory((prev) => [entry, ...prev].slice(0, MAX_HISTORY_ITEMS));
        void checkHealth();
      } catch (err) {
        if (controller.signal.aborted) return;
        setError(
          err instanceof NyayaApiError
            ? err.info
            : {
                category: "network",
                title: "Query failed",
                message: err instanceof Error ? err.message : "An unexpected error occurred.",
                statusCode: null,
                detail: null,
              },
        );
      } finally {
        if (activeAbortRef.current === controller) {
          activeAbortRef.current = null;
          setPendingQuestion(null);
        }
      }
    },
    [checkHealth, goTo, userId],
  );

  const currentSettings: QuerySettings = {
    mode: responseMode,
    year: asOfYear,
    includeRepealed,
  };
  const ask = (text: string) => void executeQuery(text, currentSettings);

  useEffect(() => {
    if (didBootQueryRef.current) return;
    didBootQueryRef.current = true;
    if (urlInitial.chunk !== null) void loadChunk(urlInitial.chunk);
    if (urlInitial.q.length >= QUESTION_MIN_LENGTH && activeEntry === null) {
      const chunk = urlInitial.chunk;
      void executeQuery(urlInitial.q, {
        mode: urlInitial.mode,
        year: urlInitial.year,
        includeRepealed: urlInitial.repealed,
      }).then(() => {
        if (chunk !== null) {
          setSelectedChunkId(chunk);
          setExpandedIds((prev) => new Set([...prev, chunk]));
          setFocusNonce((n) => n + 1);
        }
      });
    }
  }, [urlInitial, activeEntry, loadChunk, executeQuery]);

  const handleYearChange = (year: number) => {
    // Crossing July 2024 flips which codes governed, so the repealed filter follows.
    if (year < SWITCH_YEAR !== asOfYear < SWITCH_YEAR) setIncludeRepealed(year < SWITCH_YEAR);
    setAsOfYear(year);
  };

  const handleSubmit = () => {
    const isRepeat =
      activeEntry !== null &&
      activeEntry.question === question.trim() &&
      activeEntry.mode === responseMode &&
      activeEntry.asOfYear === asOfYear &&
      activeEntry.includeRepealed === includeRepealed;
    void executeQuery(question, { ...currentSettings, bypassCache: isRepeat });
  };

  const settingsOf = (entry: HistoryEntry): QuerySettings => ({
    mode: entry.mode ?? "research",
    year: entry.asOfYear ?? CURRENT_YEAR,
    includeRepealed: entry.includeRepealed ?? false,
  });

  const applySettings = (settings: QuerySettings) => {
    setResponseMode(settings.mode);
    setAsOfYear(settings.year);
    setIncludeRepealed(settings.includeRepealed);
  };

  const openEntry = (entry: HistoryEntry) => {
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    setPendingQuestion(null);
    setActiveEntry(entry);
    setQuestion(entry.question);
    setUserId(entry.userId);
    applySettings(settingsOf(entry));
    setError(null);
    setSelectedChunkId(null);
    const first = entry.response.cited_chunk_ids[0]?.trim().toUpperCase();
    setExpandedIds(new Set(first !== undefined && !entry.response.law?.length ? [first] : []));
    setHistoryOpen(false);
    goTo("ask");
  };

  const startOver = () => {
    activeAbortRef.current?.abort();
    activeAbortRef.current = null;
    setPendingQuestion(null);
    setActiveEntry(null);
    setSelectedChunkId(null);
    setError(null);
    setQuestion("");
    focusComposer();
  };

  const selectChunk = (rawId: string) => {
    const id = rawId.trim().toUpperCase();
    setSelectedChunkId(id);
    setFocusNonce((n) => n + 1);
    setExpandedIds((prev) => new Set([...prev, id]));
    void loadChunk(id);
  };

  const toggleExpand = (id: string) => {
    if (!expandedIds.has(id)) void loadChunk(id);
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  };

  const toggleSave = async (id: string) => {
    if (casebook.some((item) => item.chunkId === id)) {
      setCasebook((prev) => prev.filter((item) => item.chunkId !== id));
      return;
    }
    const detail = await loadChunk(id);
    setCasebook((prev) =>
      prev.some((item) => item.chunkId === id)
        ? prev
        : [...prev, toCasebookItem(id, detail ?? undefined)],
    );
  };

  const openMapping = (mapping: SectionMapping) => {
    setMappingKey(mapping.key);
    goTo("convert");
  };

  const renderSource = (id: string, unverified: boolean, inSheet = false) => (
    <SourceCard
      key={id}
      chunkId={id}
      detail={chunkCache[id]}
      loading={chunkCache[id] === undefined && chunkErrors[id] === undefined}
      error={chunkErrors[id]}
      expanded={inSheet || expandedIds.has(id)}
      selected={!isNarrow && selectedChunkId === id}
      focusNonce={focusNonce}
      unverified={unverified}
      saved={casebook.some((item) => item.chunkId === id)}
      onToggleExpand={inSheet ? () => undefined : () => toggleExpand(id)}
      onToggleSave={() => void toggleSave(id)}
      onSelectChunk={selectChunk}
    />
  );

  const openStudy = (tab: string) => {
    window.location.hash = `study/${tab}`;
  };

  const paletteActions: PaletteAction[] = [
    { id: "new", label: "New question", icon: MessageSquarePlus, run: startOver },
    { id: "convert", label: "Convert a section", icon: ArrowLeftRight, run: () => goTo("convert") },
    { id: "ingredients", label: "Ingredients of an offence", icon: GraduationCap, run: () => goTo("study") },
    { id: "problems", label: "Practise a problem question", icon: GraduationCap, run: () => openStudy("problems") },
    { id: "briefs", label: "Case briefs", icon: GraduationCap, run: () => openStudy("briefs") },
    { id: "moot", label: "Argue against the moot opponent", icon: GraduationCap, run: () => openStudy("moot") },
    { id: "drill", label: "Practise the new numbers", icon: Swords, run: () => goTo("drill") },
    { id: "casebook", label: "Open casebook", icon: BookMarked, run: () => goTo("casebook") },
    { id: "history", label: "Show history", icon: History, run: () => setHistoryOpen(true) },
    { id: "evals", label: "Accuracy benchmark", icon: FlaskConical, run: () => setEvalModalOpen(true) },
    {
      id: "theme",
      label: theme === "light" ? "Use dark theme" : "Use light theme",
      icon: theme === "light" ? Moon : Sun,
      run: () => setTheme(theme === "light" ? "dark" : "light"),
    },
  ];

  const isIdle = activeEntry === null && !isLoading && error === null;
  const isDown =
    (healthStatus === "offline" || (healthStatus === "checking" && healthError !== null)) &&
    !viewOfflineHistory;
  const nav = { view, savedCount: casebook.length };

  return (
    <div className="app">
      <Header
        nav={nav}
        corpus={{ health, corpusStats, healthStatus, onRefresh: () => void checkHealth() }}
        theme={theme}
        onToggleTheme={() => setTheme(theme === "light" ? "dark" : "light")}
        onOpenPalette={() => setPaletteOpen(true)}
        onOpenHistory={() => setHistoryOpen(true)}
      />

      {view === "ask" && isDown && (
        <ServiceDownScreen
          error={healthError}
          isChecking={healthStatus === "checking"}
          cachedHistoryCount={history.length}
          onRetry={() => void checkHealth()}
          onViewCachedHistory={() => {
            setViewOfflineHistory(true);
            setHistoryOpen(true);
          }}
        />
      )}

      {view === "ask" && !isDown && (
        <main>
          <section className={`hero ${isIdle ? "" : "hero--compact"}`}>
            {isIdle && <Guilloche className="hero-rosette" />}
            <div className="hero-inner">
              <div className="hero-ask">
                {isIdle && (
                  <>
                    <h1>
                      <span>Ask Indian criminal law.</span> <span>Read the actual section.</span>
                    </h1>
                    <p>
                      You get the law itself, word for word. Ask for an explanation and it is checked
                      against the sections it cites, and held back if they don’t support it. You can ask in Hindi or
                      Hinglish too.
                    </p>
                  </>
                )}
                <Composer
                  question={question}
                  userId={userId}
                  includeRepealed={includeRepealed}
                  asOfYear={asOfYear}
                  responseMode={responseMode}
                  isLoading={isLoading}
                  textareaRef={textareaRef}
                  onQuestionChange={setQuestion}
                  onUserIdChange={setUserId}
                  onIncludeRepealedChange={setIncludeRepealed}
                  onAsOfYearChange={handleYearChange}
                  onResponseModeChange={setResponseMode}
                  onSubmit={handleSubmit}
                />
                {isIdle && (
                  <div className="samples">
                    {SAMPLE_PROMPTS.map((sample) => (
                      <button key={sample.id} type="button" onClick={() => ask(sample.question)}>
                        <b>{sample.label}</b>
                        <span>{sample.question}</span>
                      </button>
                    ))}
                  </div>
                )}
              </div>
              {isIdle && <Ticket mappings={MAPPINGS} onCompare={openMapping} />}
            </div>
          </section>

          {!isIdle && (
            <div className={`results ${activeEntry !== null && !isLoading ? "results--split" : ""}`}>
              <div className="results-main">
                {pendingQuestion !== null && (
                  <LoadingPipeline
                    question={pendingQuestion}
                    searchOnly={responseMode === "law"}
                    onCancel={() => {
                      activeAbortRef.current?.abort();
                      activeAbortRef.current = null;
                      setPendingQuestion(null);
                    }}
                  />
                )}
                {error !== null && !isLoading && (
                  <ErrorBanner
                    error={error}
                    onRetry={() => {
                      const last = lastSubmittedRef.current;
                      if (last !== null) {
                        void executeQuery(last.question, { ...last.settings, bypassCache: true });
                      }
                    }}
                    onDismiss={() => setError(null)}
                  />
                )}
                {activeEntry !== null && !isLoading && (
                  <AnswerPanel
                    entry={activeEntry}
                    selectedChunkId={selectedChunkId}
                    chunkCache={chunkCache}
                    onSelectChunk={selectChunk}
                    onRetryFresh={() =>
                      void executeQuery(activeEntry.question, {
                        ...settingsOf(activeEntry),
                        bypassCache: true,
                      })
                    }
                    onRerunAs={(mode) => {
                      const settings = { ...settingsOf(activeEntry), mode };
                      applySettings(settings);
                      void executeQuery(activeEntry.question, settings);
                    }}
                    onNewQuestion={startOver}
                    onEditEnglish={(english) => {
                      setQuestion(english);
                      focusComposer();
                    }}
                  />
                )}
              </div>
              {activeEntry !== null && !isLoading && (
                <SourceList
                  response={activeEntry.response}
                  selectedChunkId={isNarrow ? null : selectedChunkId}
                  chunkCache={chunkCache}
                  renderSource={renderSource}
                />
              )}
            </div>
          )}
        </main>
      )}

      {view === "convert" && (
        <ConvertView
          mappings={MAPPINGS}
          selectedKey={mappingKey}
          onSelect={setMappingKey}
          loadSection={loadSection}
          onResearch={(mapping) => {
            const settings: QuerySettings = {
              mode: "law",
              year: CURRENT_YEAR,
              includeRepealed: true,
            };
            applySettings(settings);
            void executeQuery(transitionQuestion(mapping), settings);
          }}
        />
      )}

      {view === "study" && (
        <Suspense fallback={<main className="page" aria-busy="true" />}>
          <StudyView tab={studyTab} loadChunk={loadChunk} loadSection={loadSection} />
        </Suspense>
      )}

      {view === "drill" && <DrillView mappings={MAPPINGS} onCompare={openMapping} />}

      {view === "casebook" && (
        <CasebookView
          items={casebook}
          onNoteChange={(chunkId, note) =>
            setCasebook((prev) =>
              prev.map((item) => (item.chunkId === chunkId ? { ...item, note } : item)),
            )
          }
          onRemove={(chunkId) =>
            setCasebook((prev) => prev.filter((item) => item.chunkId !== chunkId))
          }
          onAskAbout={(item) => {
            setQuestion(`Explain ${item.citation}`);
            focusComposer();
          }}
        />
      )}

      <Footer onOpenEvals={() => setEvalModalOpen(true)} />
      <ViewNav {...nav} className="tab-bar" />

      <Sheet
        open={isNarrow && view === "ask" && selectedChunkId !== null}
        title="Source"
        variant="drawer"
        onClose={() => setSelectedChunkId(null)}
      >
        {selectedChunkId !== null && renderSource(selectedChunkId, false, true)}
      </Sheet>

      <Sheet open={historyOpen} title="History" variant="drawer" onClose={() => setHistoryOpen(false)}>
        <HistoryList
          entries={history}
          activeEntryId={activeEntry?.id ?? null}
          onSelectEntry={openEntry}
          onClearHistory={() => setHistory([])}
        />
      </Sheet>

      <Sheet open={paletteOpen} title="Search" variant="palette" onClose={() => setPaletteOpen(false)}>
        <CommandPalette
          actions={paletteActions}
          mappings={MAPPINGS}
          history={history}
          casebook={casebook}
          onAsk={ask}
          onOpenMapping={openMapping}
          onOpenEntry={openEntry}
          onOpenCasebook={() => goTo("casebook")}
          onClose={() => setPaletteOpen(false)}
        />
      </Sheet>

      <EvalModal isOpen={evalModalOpen} onClose={() => setEvalModalOpen(false)} />
    </div>
  );
}

export default App;
