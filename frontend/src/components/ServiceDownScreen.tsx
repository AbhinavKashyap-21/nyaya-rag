import {
  Check,
  Copy,
  History,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  ServerOff,
  Terminal,
} from "lucide-react";
import { useEffect, useState } from "react";

import { resolveApiUrl } from "../lib/api";
import type { ApiErrorInfo } from "../types/api";

interface ServiceDownScreenProps {
  error: ApiErrorInfo | null;
  isChecking: boolean;
  cachedHistoryCount: number;
  onRetry: () => void;
  onViewCachedHistory: () => void;
}

const AUTO_RETRY_SECONDS = 10;
const STARTUP_CMD = "uvicorn backend.app.main:app --reload --port 8000";

export function ServiceDownScreen({
  error,
  isChecking,
  cachedHistoryCount,
  onRetry,
  onViewCachedHistory,
}: ServiceDownScreenProps) {
  const [countdown, setCountdown] = useState(AUTO_RETRY_SECONDS);
  const [autoRetryPaused, setAutoRetryPaused] = useState(false);
  const [copiedCmd, setCopiedCmd] = useState(false);

  useEffect(() => {
    if (autoRetryPaused || isChecking) return;

    const timer = window.setInterval(() => {
      setCountdown((prev) => {
        if (prev <= 1) {
          onRetry();
          return AUTO_RETRY_SECONDS;
        }
        return prev - 1;
      });
    }, 1000);

    return () => window.clearInterval(timer);
  }, [autoRetryPaused, isChecking, onRetry]);

  useEffect(() => {
    if (isChecking) {
      setCountdown(AUTO_RETRY_SECONDS);
    }
  }, [isChecking]);

  const handleCopyCommand = async () => {
    try {
      await navigator.clipboard.writeText(STARTUP_CMD);
      setCopiedCmd(true);
      window.setTimeout(() => setCopiedCmd(false), 1600);
    } catch {
      setCopiedCmd(false);
    }
  };

  const healthUrl = resolveApiUrl("/health");
  const badgeCode =
    error?.statusCode !== null && error?.statusCode !== undefined
      ? `HTTP ${error.statusCode}`
      : "HTTP 503 / CONNECTION REFUSED";

  return (
    <main className="service-down-wrap" aria-label="Backend service unavailable">
      <section className="card service-down-card">
        <div className="service-down-badge-row">
          <span className="status-badge status-badge--abstained">
            <ServerOff size={13} aria-hidden="true" />
            <span>
              {import.meta.env.DEV
                ? `BACKEND UNREACHABLE · ${badgeCode}`
                : "SERVICE TEMPORARILY UNAVAILABLE"}
            </span>
          </span>
        </div>

        <h2 className="service-down-title">
          {import.meta.env.DEV
            ? "Nyaya-RAG Research Engine is Offline"
            : "Nyaya-RAG Research Engine is Waking Up"}
        </h2>
        <p className="service-down-lead">
          {import.meta.env.DEV
            ? "The frontend cannot reach the FastAPI retrieval and verification server. Live legal queries and evaluations are paused until the backend responds."
            : "The legal research server is starting up or temporarily unreachable. Please wait a few seconds and retry—cold starts can take up to 45 seconds."}
        </p>

        {import.meta.env.DEV && (
          <div className="diagnostic-box">
          <div className="diagnostic-row">
            <span className="diagnostic-key">endpoint</span>
            <code className="diagnostic-val">GET {healthUrl}</code>
          </div>
          <div className="diagnostic-row">
            <span className="diagnostic-key">diagnostic</span>
            <span className="diagnostic-val">
              {error?.message ?? "Connection refused or upstream proxy timeout."}
            </span>
          </div>
          <div className="startup-hint-block">
            <div className="startup-hint-head">
              <span className="diagnostic-key" style={{ display: "inline-flex", alignItems: "center", gap: 5 }}>
                <Terminal size={11} aria-hidden="true" />
                <span>local startup</span>
              </span>
              <button
                type="button"
                className={`copy-btn ${copiedCmd ? "copy-btn--copied" : ""}`}
                onClick={() => void handleCopyCommand()}
              >
                {copiedCmd ? (
                  <>
                    <Check size={10} aria-hidden="true" />
                    <span>Copied</span>
                  </>
                ) : (
                  <>
                    <Copy size={10} aria-hidden="true" />
                    <span>Copy</span>
                  </>
                )}
              </button>
            </div>
            <pre className="startup-cmd">
              <code>{STARTUP_CMD}</code>
            </pre>
          </div>
          </div>
        )}

        <div className="service-down-actions">
          <button
            type="button"
            className="btn-primary"
            disabled={isChecking}
            onClick={onRetry}
          >
            {isChecking ? (
              <>
                <Loader2 size={14} className="spin" aria-hidden="true" />
                <span>Checking Health…</span>
              </>
            ) : (
              <>
                <RefreshCw size={14} aria-hidden="true" />
                <span>Retry Connection</span>
              </>
            )}
          </button>

          <button
            type="button"
            className="btn-secondary"
            onClick={() => setAutoRetryPaused((prev) => !prev)}
          >
            {autoRetryPaused ? (
              <>
                <Play size={12} aria-hidden="true" />
                <span>Resume Auto-Retry</span>
              </>
            ) : (
              <>
                <Pause size={12} aria-hidden="true" />
                <span>Auto-retry in {countdown}s</span>
              </>
            )}
          </button>

          {cachedHistoryCount > 0 && (
            <button
              type="button"
              className="btn-secondary"
              onClick={onViewCachedHistory}
            >
              <History size={13} aria-hidden="true" />
              <span>View Cached Session History ({cachedHistoryCount})</span>
            </button>
          )}
        </div>
      </section>
    </main>
  );
}
