import { OUTCOME_LABELS, answerOutcome } from "../lib/outcome";
import type { HistoryEntry } from "../types/api";

interface HistoryListProps {
  entries: readonly HistoryEntry[];
  activeEntryId: string | null;
  onSelectEntry: (entry: HistoryEntry) => void;
  onClearHistory: () => void;
}

function formatTime(iso: string): string {
  const date = new Date(iso);
  return Number.isNaN(date.getTime())
    ? ""
    : date.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
}

export function HistoryList({
  entries,
  activeEntryId,
  onSelectEntry,
  onClearHistory,
}: HistoryListProps) {
  if (entries.length === 0) {
    return <p className="empty-note">Questions you ask in this tab are kept here until you close it.</p>;
  }
  return (
    <div className="history">
      {entries.map((entry) => {
        const outcome = answerOutcome(entry.response);
        return (
          <button
            key={entry.id}
            type="button"
            aria-current={entry.id === activeEntryId || undefined}
            onClick={() => onSelectEntry(entry)}
          >
            <strong>{entry.question}</strong>
            <span>
              <i className={`dot dot--${outcome}`} aria-hidden="true" />
              {OUTCOME_LABELS[outcome]},{" "}
              {formatTime(entry.timestamp)}
            </span>
          </button>
        );
      })}
      <button type="button" className="btn btn--line" onClick={onClearHistory}>
        Clear history
      </button>
    </div>
  );
}
