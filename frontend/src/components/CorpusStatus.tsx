import { RefreshCw } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import type { CorpusStatsResponse, HealthResponse } from "../types/api";

interface CorpusStatusProps {
  health: HealthResponse | null;
  corpusStats: CorpusStatsResponse | null;
  healthStatus: "checking" | "online" | "offline";
  onRefresh: () => void;
}

function Bar({ label, count, total, tone }: { label: string; count: number; total: number; tone: string }) {
  return (
    <div className="corpus-bar">
      <span>{label}</span>
      <strong>{count.toLocaleString("en-IN")}</strong>
      <i className={`corpus-fill corpus-fill--${tone}`}>
        <b style={{ width: `${total > 0 ? (count / total) * 100 : 0}%` }} />
      </i>
    </div>
  );
}

export function CorpusStatus({ health, corpusStats, healthStatus, onRefresh }: CorpusStatusProps) {
  const ref = useRef<HTMLDetailsElement | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const close = (e: Event) => {
      const outside = e.target instanceof Node && ref.current?.contains(e.target) !== true;
      if (e instanceof KeyboardEvent ? e.key === "Escape" : outside) setOpen(false);
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  const stats = corpusStats ?? health?.corpus_stats ?? null;
  const total = stats?.total_chunks ?? health?.corpus_indexed_preview ?? 0;
  // Keep showing the last known count while a routine re-check runs.
  const waking = healthStatus === "checking" && health === null;
  const tone = healthStatus === "offline" ? "off" : waking ? "wait" : total === 0 ? "wait" : "ok";
  const label =
    healthStatus === "offline"
      ? "Offline"
      : waking
        ? "Waking up"
        : total === 0
          ? "Library is empty"
          : `${total.toLocaleString("en-IN")} passages`;

  return (
    <details
      ref={ref}
      className="corpus"
      open={open}
      onToggle={(e) => setOpen(e.currentTarget.open)}
    >
      <summary aria-label={`Library status: ${label}`}>
        <i className={`live live--${tone}`} aria-hidden="true" />
        <span>{label}</span>
      </summary>
      <div className="corpus-panel">
        <h2>What’s in the library</h2>
        <Bar label="Statute passages" count={stats?.by_doc_type["statute"] ?? 0} total={total} tone="ink" />
        <Bar label="Judgment passages" count={stats?.by_doc_type["judgment"] ?? 0} total={total} tone="ink" />
        <Bar label="In force" count={stats?.by_status["ACTIVE"] ?? 0} total={total} tone="green" />
        <Bar label="Repealed" count={stats?.by_status["REPEALED"] ?? 0} total={total} tone="violet" />
        <div className="corpus-foot">
          <span>Version {stats?.active_corpus_version ?? health?.active_corpus_version ?? "unknown"}</span>
          <button type="button" className="tool" onClick={onRefresh}>
            <RefreshCw size={15} className={healthStatus === "checking" ? "spin" : ""} aria-hidden="true" />
            Refresh
          </button>
        </div>
      </div>
    </details>
  );
}
