import {
  AlertTriangle,
  CheckCircle2,
  Clock,
  FlaskConical,
  History,
  Loader2,
  Play,
  RefreshCw,
  ShieldAlert,
  X,
  XCircle,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { NyayaApiError, fetchEvalHistory, runEvaluations } from "../lib/api";
import type {
  CaseEvalResult,
  CategoryMetric,
  EvalRunHistoryItem,
  EvalRunResponse,
  EvalSummary,
} from "../types/api";

interface EvalModalProps {
  isOpen: boolean;
  onClose: () => void;
}

type ModalTab = "current" | "history";
type CaseFilter = "all" | "passed" | "failed" | "abstained";

function isCasePassing(item: CaseEvalResult): boolean {
  if (item.temporal_violation) return false;
  if (item.must_abstain) return item.actual_abstained;
  if (item.actual_abstained) return false;
  if (item.recall_at_k !== null && item.recall_at_k < 1.0) return false;
  return true;
}

function safeCount(val: number | null | undefined): number {
  if (val === null || val === undefined || !Number.isFinite(val)) return 0;
  return Math.max(0, Math.trunc(val));
}

function formatPct(val: number | null | undefined): string {
  if (val === null || val === undefined || !Number.isFinite(val)) return "—";
  return `${(val * 100).toFixed(1)}%`;
}

function formatLatencyMs(ms: number | null | undefined): string {
  if (ms === null || ms === undefined || !Number.isFinite(ms)) return "—";
  return `${Math.round(ms).toLocaleString()} ms`;
}

const CATEGORY_ORDER: ReadonlyArray<string> = [
  "single_statute",
  "temporal_transition",
  "multi_hop",
  "historical",
  "abstention",
];

const CATEGORY_LABELS: Record<string, string> = {
  single_statute: "Single Provision",
  temporal_transition: "Old-to-New Law Crosswalk",
  multi_hop: "Statute + Precedent",
  historical: "Repealed Law (Pre-2024)",
  abstention: "Out-of-Scope Guardrail",
};

function formatDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

interface EvalMetricsOverviewProps {
  summary: EvalSummary;
  topK: number;
}

function EvalMetricsOverview({ summary, topK }: EvalMetricsOverviewProps) {
  const tp = safeCount(summary.tp);
  const fp = safeCount(summary.fp);
  const fn = safeCount(summary.fn);
  const tn = safeCount(summary.tn);
  const matrixTotal = tp + fp + fn + tn;
  const passRate = matrixTotal > 0 ? (tp + tn) / matrixTotal : summary.abstention_accuracy;

  const categoryMap: Record<string, CategoryMetric> =
    summary.category_metrics ?? summary.category_breakdown ?? {};
  const categoryEntries = Object.entries(categoryMap).sort(([a], [b]) => {
    const ia = CATEGORY_ORDER.indexOf(a);
    const ib = CATEGORY_ORDER.indexOf(b);
    return (ia === -1 ? 99 : ia) - (ib === -1 ? 99 : ib);
  });

  return (
    <div className="enter-glide" style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {/* Headline KPIs */}
      <div className="eval-kpi-grid">
        <div className="eval-kpi-card" title={`Recall@${topK}`}>
          <span className="eval-kpi-label">AUTHORITY RETRIEVAL</span>
          <strong className="eval-kpi-value">{formatPct(summary.recall_at_k)}</strong>
          <span className="eval-kpi-sub">
            Benchmarks passed: {formatPct(passRate)} ({summary.total_cases} cases)
          </span>
        </div>

        <div className="eval-kpi-card">
          <span className="eval-kpi-label">REPEALED LAW LEAKS</span>
          <strong
            className="eval-kpi-value"
            style={{
              color:
                summary.temporal_violation_rate > 0 ? "var(--repealed-fg)" : "var(--verified-fg)",
            }}
          >
            {formatPct(summary.temporal_violation_rate)}
          </strong>
          <span className="eval-kpi-sub">Outdated IPC/CrPC/IEA citations</span>
        </div>

        <div className="eval-kpi-card">
          <span className="eval-kpi-label">GUARDRAIL DISCIPLINE</span>
          <strong className="eval-kpi-value">{formatPct(summary.abstention_accuracy)}</strong>
          <span className="eval-kpi-sub">
            Precision: {formatPct(summary.abstention_precision)} · Catch Rate:{" "}
            {formatPct(summary.abstention_recall)}
          </span>
        </div>
      </div>

      {/* Latency Percentiles Strip */}
      <div className="eval-latency-strip" aria-label="Latency percentiles">
        <span className="diagnostic-key" style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
          <Clock size={11} aria-hidden="true" />
          <span>Latency (ms)</span>
        </span>
        <div className="eval-latency-chips">
          <span className="meta-pill mono">
            p50: <strong>{formatLatencyMs(summary.p50_latency_ms)}</strong>
          </span>
          <span className="meta-pill mono">
            p95: <strong>{formatLatencyMs(summary.p95_latency_ms)}</strong>
          </span>
          <span className="meta-pill mono">
            mean: <strong>{formatLatencyMs(summary.mean_latency_ms)}</strong>
          </span>
        </div>
      </div>

      {/* 4-Cell Abstention Confusion Matrix */}
      <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
        <span className="section-label">CITATION &amp; ABSTENTION AUDIT</span>
        <div className="eval-confusion-grid">
          <div className="confusion-cell confusion-cell--ok">
            <span className="confusion-label">PROPERLY DECLINED</span>
            <strong className="confusion-val">{tp}</strong>
            <span className="confusion-sub">Refused unsupported query</span>
          </div>

          <div className={`confusion-cell ${fp > 0 ? "confusion-cell--warn" : ""}`}>
            <span className="confusion-label">OVER-CAUTIOUS REFUSAL</span>
            <strong className="confusion-val">{fp}</strong>
            <span className="confusion-sub">Valid question declined</span>
          </div>

          <div className={`confusion-cell ${fn > 0 ? "confusion-cell--danger" : "confusion-cell--ok"}`}>
            <span className="confusion-label">UNVERIFIED ANSWER</span>
            <strong className="confusion-val">{fn}</strong>
            <span className="confusion-sub">Answered without full proof</span>
          </div>

          <div className="confusion-cell confusion-cell--ok">
            <span className="confusion-label">VERIFIED BRIEF</span>
            <strong className="confusion-val">{tn}</strong>
            <span className="confusion-sub">Grounded in binding text</span>
          </div>
        </div>
      </div>

      {/* Per-Category Breakdown Table */}
      {categoryEntries.length > 0 && (
        <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
          <span className="section-label">Per-Category Accuracy &amp; Abstention Breakdown</span>
          <div className="eval-category-table-wrap">
            <table className="eval-category-table">
              <thead>
                <tr>
                  <th>Category</th>
                  <th>Cases</th>
                  <th>AUTHORITY HIT RATE</th>
                  <th>CITATION ACCURACY</th>
                  <th>GUARDRAIL SCORE</th>
                  <th>REPEALED LEAKS</th>
                  <th>REFUSED / UNVERIFIED</th>
                  <th>p50</th>
                </tr>
              </thead>
              <tbody>
                {categoryEntries.map(([category, metric]) => {
                  const catFp = safeCount(metric.false_abstentions);
                  const catFn = safeCount(metric.missed_abstentions);
                  return (
                    <tr key={category}>
                      <td style={{ fontWeight: 600 }}>
                        {CATEGORY_LABELS[category] ?? category}
                      </td>
                      <td className="mono">{metric.total_cases}</td>
                      <td className="mono">{formatPct(metric.recall_at_k)}</td>
                      <td className="mono">{formatPct(metric.citation_precision)}</td>
                      <td className="mono">{formatPct(metric.abstention_accuracy)}</td>
                      <td
                        className="mono"
                        style={{
                          color:
                            metric.temporal_violation_rate > 0 ? "var(--repealed-fg)" : undefined,
                        }}
                      >
                        {formatPct(metric.temporal_violation_rate)}
                      </td>
                      <td className="mono">
                        <span style={{ color: catFp > 0 ? "var(--abstain-fg)" : undefined }}>
                          {catFp}
                        </span>
                        {" / "}
                        <span style={{ color: catFn > 0 ? "var(--repealed-fg)" : undefined }}>
                          {catFn}
                        </span>
                      </td>
                      <td className="mono">{formatLatencyMs(metric.p50_latency_ms)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

export function EvalModal({ isOpen, onClose }: EvalModalProps) {
  const [activeTab, setActiveTab] = useState<ModalTab>("current");
  const [topK, setTopK] = useState(5);
  const [maxCases, setMaxCases] = useState<number | null>(4);
  const [isRunning, setIsRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<EvalRunResponse | null>(null);
  const [filter, setFilter] = useState<CaseFilter>("all");

  const [historyRuns, setHistoryRuns] = useState<EvalRunHistoryItem[]>([]);
  const [selectedHistoryId, setSelectedHistoryId] = useState<number | null>(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState<string | null>(null);

  const loadHistory = useCallback(async () => {
    setHistoryLoading(true);
    setHistoryError(null);
    try {
      const data = await fetchEvalHistory(20);
      setHistoryRuns(data.runs);
      setSelectedHistoryId((prev) => prev ?? data.runs[0]?.id ?? null);
    } catch (err) {
      if (err instanceof NyayaApiError) {
        setHistoryError(err.info.detail ?? err.info.message);
      } else {
        setHistoryError(err instanceof Error ? err.message : "Failed to load eval history.");
      }
    } finally {
      setHistoryLoading(false);
    }
  }, []);

  useEffect(() => {
    if (!isOpen) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        onClose();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [isOpen, onClose]);

  useEffect(() => {
    if (isOpen && activeTab === "history" && historyRuns.length === 0 && !historyLoading) {
      void loadHistory();
    }
  }, [isOpen, activeTab, historyRuns.length, historyLoading, loadHistory]);

  if (!isOpen) return null;

  const handleRun = async () => {
    setIsRunning(true);
    setError(null);
    setActiveTab("current");
    try {
      const payload = maxCases !== null ? { top_k: topK, max_cases: maxCases } : { top_k: topK };
      const data = await runEvaluations(payload);
      setResult(data);
      void loadHistory();
    } catch (err) {
      if (err instanceof NyayaApiError) {
        setError(err.info.detail ?? err.info.message);
      } else {
        setError(err instanceof Error ? err.message : "Failed to run evaluations.");
      }
    } finally {
      setIsRunning(false);
    }
  };

  const filteredCases =
    result === null
      ? []
      : result.cases.filter((item) => {
          if (filter === "passed") return isCasePassing(item);
          if (filter === "failed") return !isCasePassing(item);
          if (filter === "abstained") return item.must_abstain || item.actual_abstained;
          return true;
        });

  const selectedHistoryRun =
    historyRuns.find((run) => run.id === selectedHistoryId) ?? historyRuns[0] ?? null;

  return (
    <div
      className="eval-modal-backdrop"
      role="presentation"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div
        className="eval-modal enter-glide"
        role="dialog"
        aria-modal="true"
        aria-labelledby="eval-modal-title"
      >
        <div className="eval-modal-header">
          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
            <div className="empty-icon-ring" style={{ width: 34, height: 34, borderRadius: 9 }}>
              <FlaskConical size={16} aria-hidden="true" />
            </div>
            <div>
              <h2 id="eval-modal-title" className="eval-modal-title">
                Golden-Set Benchmark
              </h2>
              <p className="eval-modal-subtitle">
                Audits citation accuracy, temporal compliance, and abstention discipline across 24 curated Indian law benchmarks.
              </p>
            </div>
          </div>

          <button
            type="button"
            className="icon-btn"
            onClick={onClose}
            aria-label="Close benchmark modal"
          >
            <X size={15} />
          </button>
        </div>

        <div className="eval-controls-bar">
          <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap" }}>
            <div className="filter-pills" role="tablist" aria-label="Benchmark modal view">
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "current"}
                className={`filter-pill ${activeTab === "current" ? "filter-pill--active" : ""}`}
                onClick={() => setActiveTab("current")}
              >
                Live Benchmark
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={activeTab === "history"}
                className={`filter-pill ${activeTab === "history" ? "filter-pill--active" : ""}`}
                onClick={() => setActiveTab("history")}
              >
                <History size={11} style={{ display: "inline", marginRight: 4 }} aria-hidden="true" />
                Run History ({historyRuns.length})
              </button>
            </div>

            {activeTab === "current" && (
              <>
                <label className="user-field" htmlFor="eval-top-k">
                  <span>top_k</span>
                  <input
                    id="eval-top-k"
                    type="number"
                    min={1}
                    max={20}
                    value={topK}
                    onChange={(e) => {
                      const parsed = Number.parseInt(e.target.value, 10);
                      if (!Number.isNaN(parsed)) {
                        setTopK(Math.max(1, Math.min(20, parsed)));
                      }
                    }}
                    style={{ width: 48 }}
                  />
                </label>

                <div className="filter-pills" role="group" aria-label="Evaluation suite size">
                  <button
                    type="button"
                    className={`filter-pill ${maxCases === 4 ? "filter-pill--active" : ""}`}
                    onClick={() => setMaxCases(4)}
                    title="Run 4 cases (fits Gemini Free Tier 15 RPM limit)"
                  >
                    Quick (4)
                  </button>
                  <button
                    type="button"
                    className={`filter-pill ${maxCases === null ? "filter-pill--active" : ""}`}
                    onClick={() => setMaxCases(null)}
                    title="Run all cases in golden_set.json"
                  >
                    Full Suite
                  </button>
                </div>
              </>
            )}
          </div>

          {activeTab === "current" ? (
            <button
              type="button"
              className="btn-primary"
              disabled={isRunning}
              onClick={() => void handleRun()}
            >
              {isRunning ? (
                <>
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                  <span>Running Benchmark…</span>
                </>
              ) : (
                <>
                  <Play size={13} aria-hidden="true" />
                  <span>{result === null ? "Run Benchmark" : "Re-run Benchmark"}</span>
                </>
              )}
            </button>
          ) : (
            <button
              type="button"
              className="btn-secondary"
              disabled={historyLoading}
              onClick={() => void loadHistory()}
            >
              <RefreshCw
                size={13}
                className={historyLoading ? "spin" : undefined}
                aria-hidden="true"
              />
              <span>Refresh History</span>
            </button>
          )}
        </div>

        <div className="eval-modal-body">
          {activeTab === "current" ? (
            <>
              {error !== null && (
                <div className="error-card" role="alert">
                  <div className="error-body">
                    <AlertTriangle size={17} className="error-icon" aria-hidden="true" />
                    <div>
                      <h3 className="error-title">Evaluation run failed</h3>
                      <p className="error-message">{error}</p>
                    </div>
                  </div>
                </div>
              )}

              {isRunning && result === null && (
                <div className="eval-loading-box">
                  <Loader2 size={20} className="spin" aria-hidden="true" />
                  <div>
                    <p style={{ margin: 0, fontWeight: 600 }}>Executing golden-set queries…</p>
                    <p style={{ margin: "3px 0 0", fontSize: 12, color: "var(--ink-muted)" }}>
                      Running hybrid retrieval, ADK synthesis, and citation verification per case.
                    </p>
                  </div>
                </div>
              )}

              {result !== null && (
                <>
                  <EvalMetricsOverview summary={result.summary} topK={topK} />

                  <div className="eval-filter-bar">
                    <span className="section-label">
                      Per-Case Outcomes ({filteredCases.length})
                    </span>
                    <div className="filter-pills" role="tablist" aria-label="Filter evaluation cases">
                      {(
                        [
                          ["all", "All"],
                          ["passed", "Passed"],
                          ["failed", "Failed"],
                          ["abstained", "Abstained"],
                        ] as const
                      ).map(([key, label]) => (
                        <button
                          key={key}
                          type="button"
                          role="tab"
                          aria-selected={filter === key}
                          className={`filter-pill ${filter === key ? "filter-pill--active" : ""}`}
                          onClick={() => setFilter(key)}
                        >
                          {label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="eval-cases-list">
                    {filteredCases.length === 0 ? (
                      <div className="inspector-empty">No cases match this filter.</div>
                    ) : (
                      filteredCases.map((c) => {
                        const passed = isCasePassing(c);
                        return (
                          <div key={c.case_id} className="eval-case-row">
                            <div className="eval-case-top">
                              <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                                <span
                                  className={`meta-pill ${passed ? "meta-pill--active" : "meta-pill--repealed"}`}
                                >
                                  {passed ? (
                                    <>
                                      <CheckCircle2 size={10} aria-hidden="true" />
                                      <span>Pass</span>
                                    </>
                                  ) : (
                                    <>
                                      <XCircle size={10} aria-hidden="true" />
                                      <span>Fail</span>
                                    </>
                                  )}
                                </span>
                                <span className="mono" style={{ fontSize: 12, fontWeight: 600 }}>
                                  {c.case_id}
                                </span>
                                {c.category !== undefined && (
                                  <span className="sample-pill-tag">{c.category}</span>
                                )}
                              </div>

                              <div style={{ display: "flex", flexWrap: "wrap", gap: 6 }}>
                                {c.latency_ms !== undefined && (
                                  <span className="meta-pill">{formatLatencyMs(c.latency_ms)}</span>
                                )}
                                <span className="meta-pill">
                                  must_abstain: {c.must_abstain ? "true" : "false"}
                                </span>
                                <span className="meta-pill">
                                  actual: {c.actual_abstained ? "abstained" : "answered"}
                                </span>
                                {c.recall_at_k !== null && (
                                  <span className="meta-pill">
                                    recall: {formatPct(c.recall_at_k)}
                                  </span>
                                )}
                                {c.temporal_violation && (
                                  <span className="meta-pill meta-pill--repealed">
                                    <ShieldAlert size={10} aria-hidden="true" />
                                    <span>Temporal Violation</span>
                                  </span>
                                )}
                              </div>
                            </div>

                            <p className="eval-case-question">{c.question}</p>

                            <div className="eval-case-meta">
                              <span>
                                <strong>Expected hits:</strong>{" "}
                                {c.hit_expected_ids.length > 0
                                  ? c.hit_expected_ids.join(", ")
                                  : "none"}
                              </span>
                              {c.hit_forbidden_ids.length > 0 && (
                                <span style={{ color: "var(--repealed-fg)" }}>
                                  <strong>Forbidden hits:</strong> {c.hit_forbidden_ids.join(", ")}
                                </span>
                              )}
                              <span>
                                <strong>Reason:</strong> {c.reason}
                              </span>
                            </div>
                          </div>
                        );
                      })
                    )}
                  </div>
                </>
              )}

              {!isRunning && result === null && error === null && (
                <div className="inspector-empty">
                  Click <strong>Run Benchmark</strong> to evaluate retrieval recall, confusion
                  matrix, latency percentiles, and per-category accuracy across the golden dataset.
                </div>
              )}
            </>
          ) : (
            <>
              {historyError !== null && (
                <div className="error-card" role="alert">
                  <div className="error-body">
                    <AlertTriangle size={17} className="error-icon" aria-hidden="true" />
                    <div>
                      <h3 className="error-title">Could not load evaluation history</h3>
                      <p className="error-message">{historyError}</p>
                    </div>
                  </div>
                </div>
              )}

              {historyLoading && historyRuns.length === 0 ? (
                <div className="eval-loading-box">
                  <Loader2 size={18} className="spin" aria-hidden="true" />
                  <span>Loading persisted evaluation runs…</span>
                </div>
              ) : historyRuns.length === 0 ? (
                <div className="inspector-empty">
                  No evaluation runs recorded yet. Switch to <strong>Live Benchmark</strong> and
                  run the suite.
                </div>
              ) : (
                <>
                  <div className="eval-history-list" role="list" aria-label="Past evaluation runs">
                    {historyRuns.map((run) => {
                      const isSelected = selectedHistoryRun?.id === run.id;
                      return (
                        <button
                          key={run.id}
                          type="button"
                          role="listitem"
                          className={`eval-history-row ${isSelected ? "eval-history-row--active" : ""}`}
                          onClick={() => setSelectedHistoryId(run.id)}
                        >
                          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                            <span className="mono" style={{ fontWeight: 600, fontSize: 12 }}>
                              Run #{run.id}
                            </span>
                            <span className="meta-pill">top_k={run.top_k}</span>
                            <span className="meta-pill">{run.total_cases} cases</span>
                          </div>
                          <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                            <span className="mono" style={{ fontSize: 11.5 }}>
                              Recall {formatPct(run.recall_at_k)} · Abst{" "}
                              {formatPct(run.abstention_accuracy)} · p50{" "}
                              {formatLatencyMs(run.p50_latency_ms)}
                            </span>
                            <span className="history-time">{formatDate(run.created_at)}</span>
                          </div>
                        </button>
                      );
                    })}
                  </div>

                  {selectedHistoryRun !== null && (
                    <EvalMetricsOverview
                      key={selectedHistoryRun.id}
                      summary={selectedHistoryRun}
                      topK={selectedHistoryRun.top_k}
                    />
                  )}
                </>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
