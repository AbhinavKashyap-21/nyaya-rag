import {
  ArrowLeftRight,
  ChevronDown,
  FlaskConical,
  Moon,
  RefreshCw,
  Scale,
  Sun,
} from "lucide-react";
import { useEffect, useRef, useState } from "react";

import type { CorpusStatsResponse, HealthResponse, ThemeMode } from "../types/api";

interface TopBarProps {
  theme: ThemeMode;
  onToggleTheme: () => void;
  health: HealthResponse | null;
  corpusStats: CorpusStatsResponse | null;
  healthStatus: "checking" | "online" | "offline";
  onRefreshHealth: () => void;
  onOpenCrosswalk: () => void;
  onOpenEvals: () => void;
  apiBaseLabel: string;
}

export function TopBar({
  theme,
  onToggleTheme,
  health,
  corpusStats,
  healthStatus,
  onRefreshHealth,
  onOpenCrosswalk,
  onOpenEvals,
  apiBaseLabel,
}: TopBarProps) {
  const [popoverOpen, setPopoverOpen] = useState(false);
  const popoverWrapRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!popoverOpen) return;
    const handleOutside = (e: MouseEvent) => {
      if (
        popoverWrapRef.current !== null &&
        e.target instanceof Node &&
        !popoverWrapRef.current.contains(e.target)
      ) {
        setPopoverOpen(false);
      }
    };
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === "Escape") setPopoverOpen(false);
    };
    document.addEventListener("mousedown", handleOutside);
    window.addEventListener("keydown", handleEsc);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
      window.removeEventListener("keydown", handleEsc);
    };
  }, [popoverOpen]);

  const isEmptyCorpus =
    healthStatus === "online" && health !== null && health.corpus_indexed_preview === 0;

  const statusDotClass =
    healthStatus === "online"
      ? isEmptyCorpus
        ? "status-dot status-dot--warn"
        : "status-dot status-dot--ok"
      : healthStatus === "checking"
        ? "status-dot status-dot--checking"
        : "status-dot status-dot--offline";

  const healthLabel =
    healthStatus === "online" && health !== null
      ? `${health.corpus_indexed_preview} chunks indexed`
      : healthStatus === "checking"
        ? "Checking API"
        : "API offline";

  const healthTooltip =
    healthStatus === "online" && health !== null
      ? `Dense: ${health.dense_count} | Sparse: ${health.sparse_count} (${apiBaseLabel}). Click to inspect corpus.`
      : `Backend health (${apiBaseLabel}). Click to re-check.`;

  const stats = corpusStats ?? health?.corpus_stats ?? null;
  const totalChunks = stats?.total_chunks ?? health?.corpus_indexed_preview ?? 0;
  const statuteCount = stats?.by_doc_type["statute"] ?? 0;
  const judgmentCount = stats?.by_doc_type["judgment"] ?? 0;
  const activeCount = stats?.by_status["ACTIVE"] ?? 0;
  const repealedCount = stats?.by_status["REPEALED"] ?? 0;
  const corpusVersion =
    stats?.active_corpus_version ?? health?.active_corpus_version ?? "unversioned";

  const pct = (count: number): number =>
    totalChunks > 0 ? Math.min(100, Math.round((count / totalChunks) * 100)) : 0;

  return (
    <header className="topbar">
      <div className="brand-group">
        <div className="brand-mark" aria-hidden="true">
          <Scale size={16} strokeWidth={2} />
        </div>
        <div className="brand-title-wrap">
          <h1 className="brand-name">Nyaya-RAG</h1>
          <span className="brand-subtitle">
            Citation-Grounded Indian Case Law &amp; Statute Research
          </span>
        </div>
      </div>

      <div className="topbar-controls">
        <div ref={popoverWrapRef} className="corpus-popover-wrap">
          <button
            type="button"
            className={`health-pill ${isEmptyCorpus ? "health-pill--warn" : ""}`}
            onClick={() => {
              if (healthStatus === "offline") {
                onRefreshHealth();
              } else {
                setPopoverOpen((prev) => !prev);
              }
            }}
            title={healthTooltip}
            aria-expanded={popoverOpen}
            aria-label={`Backend status: ${healthLabel}. Click to inspect corpus composition.`}
          >
            <span className={statusDotClass} aria-hidden="true" />
            <span>{healthLabel}</span>
            <ChevronDown size={11} aria-hidden="true" />
          </button>

          {popoverOpen && (
            <div
              className="card corpus-popover enter-glide"
              role="dialog"
              aria-label="Corpus composition"
            >
              <div className="corpus-popover-head">
                <div>
                  <span className="section-label">Corpus Composition</span>
                  <div className="mono" style={{ fontSize: 11, color: "var(--ink-muted)" }}>
                    version: <strong>{corpusVersion}</strong> · {totalChunks} total
                  </div>
                </div>
                <button
                  type="button"
                  className="copy-btn"
                  onClick={onRefreshHealth}
                  title="Refresh /health and /corpus/stats"
                >
                  <RefreshCw
                    size={10}
                    className={healthStatus === "checking" ? "spin" : undefined}
                    aria-hidden="true"
                  />
                  <span>Refresh</span>
                </button>
              </div>

              <div className="corpus-section">
                <span className="diagnostic-key">By Document Type</span>
                <div className="corpus-bar-row">
                  <div className="corpus-bar-labels">
                    <span>Statutes (BNS / BNSS / BSA / Legacy)</span>
                    <strong className="mono">{statuteCount}</strong>
                  </div>
                  <div className="corpus-bar-track">
                    <div
                      className="corpus-bar-fill corpus-bar-fill--statute"
                      style={{ width: `${pct(statuteCount)}%` }}
                    />
                  </div>
                </div>

                <div className="corpus-bar-row">
                  <div className="corpus-bar-labels">
                    <span>Judgments (Supreme Court INSC)</span>
                    <strong className="mono">{judgmentCount}</strong>
                  </div>
                  <div className="corpus-bar-track">
                    <div
                      className="corpus-bar-fill corpus-bar-fill--judgment"
                      style={{ width: `${pct(judgmentCount)}%` }}
                    />
                  </div>
                </div>
              </div>

              <div className="corpus-section">
                <span className="diagnostic-key">By Legal Status</span>
                <div className="corpus-bar-row">
                  <div className="corpus-bar-labels">
                    <span>ACTIVE Provisions &amp; Precedent</span>
                    <strong className="mono" style={{ color: "var(--verified-fg)" }}>
                      {activeCount}
                    </strong>
                  </div>
                  <div className="corpus-bar-track">
                    <div
                      className="corpus-bar-fill corpus-bar-fill--active"
                      style={{ width: `${pct(activeCount)}%` }}
                    />
                  </div>
                </div>

                <div className="corpus-bar-row">
                  <div className="corpus-bar-labels">
                    <span>REPEALED Legacy Provisions</span>
                    <strong className="mono" style={{ color: "var(--repealed-fg)" }}>
                      {repealedCount}
                    </strong>
                  </div>
                  <div className="corpus-bar-track">
                    <div
                      className="corpus-bar-fill corpus-bar-fill--repealed"
                      style={{ width: `${pct(repealedCount)}%` }}
                    />
                  </div>
                </div>

                <p className="corpus-popover-note">
                  Repealed provisions are filtered out of active-law answers unless explicitly
                  queried or mapped via crosswalk.
                </p>
              </div>
            </div>
          )}
        </div>

        <button
          type="button"
          className="btn-secondary eval-trigger-btn"
          onClick={onOpenCrosswalk}
          title="Browse IPC / CrPC / IEA to BNS / BNSS / BSA statutory crosswalks"
        >
          <ArrowLeftRight size={13} aria-hidden="true" />
          <span>Crosswalk</span>
        </button>

        <button
          type="button"
          className="btn-secondary eval-trigger-btn"
          onClick={onOpenEvals}
          title="Run golden-set benchmark evaluations (POST /evals)"
        >
          <FlaskConical size={13} aria-hidden="true" />
          <span>Run Evals</span>
        </button>

        <button
          type="button"
          className="icon-btn"
          onClick={onToggleTheme}
          title={theme === "light" ? "Switch to dark mode" : "Switch to light mode"}
          aria-label={theme === "light" ? "Switch to dark mode" : "Switch to light mode"}
        >
          {theme === "light" ? <Moon size={14} /> : <Sun size={14} />}
        </button>
      </div>
    </header>
  );
}
