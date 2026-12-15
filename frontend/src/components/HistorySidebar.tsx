import type React from "react";
import { Clock } from "lucide-react";

import type { HistoryEntry } from "../types/api";

interface HistorySidebarProps {
  entries: readonly HistoryEntry[];
  activeEntryId: string | null;
  onSelectEntry: (entry: HistoryEntry) => void;
  onClearHistory: () => void;
}

function formatTime(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "";
  return date.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

export function HistorySidebar({
  entries,
  activeEntryId,
  onSelectEntry,
  onClearHistory,
}: HistorySidebarProps) {
  return (
    <aside className="history-rail" aria-label="Recent Queries">
      <div className="rail-header">
        <h2 className="section-label">Recent Queries</h2>
        {entries.length > 0 && (
          <button
            type="button"
            className="text-link-btn"
            onClick={onClearHistory}
            aria-label="Clear session query history"
          >
            Clear
          </button>
        )}
      </div>

      {entries.length === 0 ? (
        <div className="history-empty">
          Session queries appear here for quick comparison and recall.
        </div>
      ) : (
        <div className="history-list" role="list">
          {entries.map((entry, idx) => {
            const isActive = entry.id === activeEntryId;
            const dotColor = entry.response.abstained
              ? "var(--abstain-dot)"
              : entry.response.verified
                ? "var(--verified-dot)"
                : "var(--ink-muted)";
            const statusText = entry.response.abstained
              ? "Abstained"
              : entry.response.verified
                ? "Verified"
                : "Unverified";

            return (
              <button
                key={entry.id}
                type="button"
                role="listitem"
                className={`history-item enter-stagger ${isActive ? "history-item--active" : ""}`}
                style={{ "--stagger-idx": Math.min(idx, 8) } as React.CSSProperties}
                onClick={() => onSelectEntry(entry)}
              >
                <div className="history-item-top">
                  <span className="history-status">
                    <span
                      className="status-dot"
                      style={{ background: dotColor }}
                      aria-hidden="true"
                    />
                    {statusText}
                  </span>
                  <span className="history-time">
                    <Clock
                      size={9}
                      style={{ display: "inline", marginRight: 3, verticalAlign: "-1px" }}
                      aria-hidden="true"
                    />
                    {formatTime(entry.timestamp)}
                  </span>
                </div>
                <p className="history-question">{entry.question}</p>
                <span className="history-meta">
                  {entry.response.cited_chunk_ids.length}{" "}
                  {entry.response.cited_chunk_ids.length === 1 ? "citation" : "citations"} ·{" "}
                  {(entry.latencyMs / 1000).toFixed(1)}s
                </span>
              </button>
            );
          })}
        </div>
      )}
    </aside>
  );
}
