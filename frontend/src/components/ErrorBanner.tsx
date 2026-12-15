import { AlertTriangle, RotateCcw, X } from "lucide-react";

import type { ApiErrorInfo } from "../types/api";

interface ErrorBannerProps {
  error: ApiErrorInfo;
  onRetry: () => void;
  onDismiss: () => void;
}

export function ErrorBanner({ error, onRetry, onDismiss }: ErrorBannerProps) {
  return (
    <section className="error-card" role="alert" aria-live="assertive">
      <div className="error-body">
        <AlertTriangle size={18} className="error-icon" aria-hidden="true" />
        <div style={{ minWidth: 0 }}>
          <h3 className="error-title">{error.title}</h3>
          <p className="error-message">{error.message}</p>
          {error.detail !== null && error.detail.trim().length > 0 && (
            <p className="error-detail">{error.detail}</p>
          )}
        </div>
      </div>

      <div style={{ display: "flex", alignItems: "center", gap: 6, flexShrink: 0 }}>
        <button type="button" className="btn-secondary" onClick={onRetry}>
          <RotateCcw size={13} aria-hidden="true" />
          <span>Retry</span>
        </button>
        <button
          type="button"
          className="icon-btn"
          onClick={onDismiss}
          aria-label="Dismiss error"
        >
          <X size={14} aria-hidden="true" />
        </button>
      </div>
    </section>
  );
}
