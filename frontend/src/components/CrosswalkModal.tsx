import { ArrowLeftRight, ArrowRight, Search, X } from "lucide-react";
import { useEffect, useMemo, useState } from "react";

import { fetchCrosswalkMappings } from "../lib/api";
import type { CrosswalkEntry } from "../types/api";

interface CrosswalkModalProps {
  isOpen: boolean;
  onClose: () => void;
  onSelectMapping: (question: string) => void;
}

type StatuteGroupFilter = "all" | "ipc_bns" | "crpc_bnss" | "iea_bsa";

function detectStatuteGroup(entry: CrosswalkEntry): Exclude<StatuteGroupFilter, "all"> | null {
  const combined = `${entry.legacy_chunk_id} ${entry.active_chunk_id}`.toUpperCase();
  if (combined.includes("IPC_") || combined.includes("BNS_")) return "ipc_bns";
  if (combined.includes("CRPC_") || combined.includes("BNSS_")) return "crpc_bnss";
  if (combined.includes("IEA_") || combined.includes("BSA_")) return "iea_bsa";
  return null;
}

function formatCrosswalkPill(ref: string): string {
  // Turn "IPC 1860 s. 302" into "IPC 1860 · s. 302"
  return ref.replace(/\s+s\.\s+/i, " · s. ");
}

function deriveTopicHint(entry: CrosswalkEntry): string {
  const q = entry.sample_question.trim();
  if (!q) return "";
  // Extract concise topic clause if present after "for " or "regarding "
  const match = /\b(?:for|regarding|on)\s+([^?]+)\??$/i.exec(q);
  if (match?.[1]) {
    const raw = match[1].replace(/\s+under\s+(?:BNS|BNSS|BSA|current\s+law).*$/i, "").trim();
    if (raw.length >= 4 && raw.length <= 72) {
      return raw.charAt(0).toUpperCase() + raw.slice(1);
    }
  }
  return q.length > 76 ? `${q.slice(0, 73)}…` : q;
}

export function CrosswalkModal({
  isOpen,
  onClose,
  onSelectMapping,
}: CrosswalkModalProps) {
  const [entries, setEntries] = useState<CrosswalkEntry[]>([]);
  const [search, setSearch] = useState("");
  const [groupFilter, setGroupFilter] = useState<StatuteGroupFilter>("all");
  const [reverseDirection, setReverseDirection] = useState(false);
  const [isLoading, setIsLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    if (!isOpen) return;
    const handleEsc = (e: KeyboardEvent) => {
      if (e.key === "Escape") onClose();
    };
    window.addEventListener("keydown", handleEsc);

    let cancelled = false;
    setIsLoading(true);
    setErrorMsg(null);
    void fetchCrosswalkMappings()
      .then((res) => {
        if (!cancelled) setEntries(res.entries);
      })
      .catch((err: unknown) => {
        if (!cancelled) {
          setErrorMsg(err instanceof Error ? err.message : "Failed to load crosswalk table.");
        }
      })
      .finally(() => {
        if (!cancelled) setIsLoading(false);
      });

    return () => {
      cancelled = true;
      window.removeEventListener("keydown", handleEsc);
    };
  }, [isOpen, onClose]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return entries.filter((item) => {
      if (groupFilter !== "all" && detectStatuteGroup(item) !== groupFilter) {
        return false;
      }
      if (!q) return true;
      return (
        item.legacy_ref.toLowerCase().includes(q) ||
        item.active_ref.toLowerCase().includes(q) ||
        item.legacy_chunk_id.toLowerCase().includes(q) ||
        item.active_chunk_id.toLowerCase().includes(q) ||
        item.sample_question.toLowerCase().includes(q)
      );
    });
  }, [entries, groupFilter, search]);

  if (!isOpen) return null;

  const filterChips: ReadonlyArray<{ id: StatuteGroupFilter; label: string }> = [
    { id: "all", label: "All" },
    { id: "ipc_bns", label: reverseDirection ? "BNS → IPC" : "IPC → BNS" },
    { id: "crpc_bnss", label: reverseDirection ? "BNSS → CrPC" : "CrPC → BNSS" },
    { id: "iea_bsa", label: reverseDirection ? "BSA → IEA" : "IEA → BSA" },
  ];

  return (
    <div
      className="crosswalk-modal-backdrop"
      role="dialog"
      aria-modal="true"
      aria-labelledby="crosswalk-modal-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) onClose();
      }}
    >
      <div className="crosswalk-modal-dialog enter-glide">
        <div className="crosswalk-modal-header">
          <div style={{ display: "flex", alignItems: "center", gap: 11, minWidth: 0 }}>
            <div className="empty-icon-ring" style={{ width: 34, height: 34, borderRadius: 9, flexShrink: 0 }}>
              <ArrowLeftRight size={15} aria-hidden="true" />
            </div>
            <div style={{ minWidth: 0 }}>
              <h2 id="crosswalk-modal-title" className="eval-modal-title">
                Criminal Law Crosswalk Explorer
              </h2>
              <p className="eval-modal-subtitle">
                Legacy IPC 1860 · CrPC 1973 · IEA 1872 ↔ Current BNS · BNSS · BSA 2023
              </p>
            </div>
          </div>

          <div style={{ display: "flex", alignItems: "center", gap: 8, flexShrink: 0 }}>
            <button
              type="button"
              className={`copy-btn ${reverseDirection ? "filter-pill--active" : ""}`}
              onClick={() => setReverseDirection((prev) => !prev)}
              title="Swap display direction between Old → New and New → Old"
            >
              <ArrowLeftRight size={12} aria-hidden="true" />
              <span>{reverseDirection ? "New → Old" : "Old → New"}</span>
            </button>
            <button
              type="button"
              className="icon-btn"
              onClick={onClose}
              aria-label="Close crosswalk explorer"
            >
              <X size={15} />
            </button>
          </div>
        </div>

        <div className="crosswalk-controls-bar">
          <label className="crosswalk-search-box" style={{ marginBottom: 0, flex: "1 1 260px" }}>
            <Search size={14} aria-hidden="true" />
            <input
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search section or keyword (e.g., 420, 302, 35, 63, 65B)…"
              aria-label="Search statutory crosswalk"
              autoFocus
            />
            {search.length > 0 && (
              <button
                type="button"
                className="icon-btn"
                style={{ width: 22, height: 22 }}
                onClick={() => setSearch("")}
                aria-label="Clear search"
              >
                <X size={12} />
              </button>
            )}
          </label>

          <div style={{ display: "flex", alignItems: "center", gap: 8, flexWrap: "wrap" }}>
            <div className="filter-pills" role="group" aria-label="Filter by statute pair">
              {filterChips.map((chip) => (
                <button
                  key={chip.id}
                  type="button"
                  className={`filter-pill ${groupFilter === chip.id ? "filter-pill--active" : ""}`}
                  onClick={() => setGroupFilter(chip.id)}
                >
                  {chip.label}
                </button>
              ))}
            </div>
            <span className="meta-pill mono" aria-live="polite">
              {filtered.length} {filtered.length === 1 ? "mapping" : "mappings"}
            </span>
          </div>
        </div>

        <div className="crosswalk-modal-body">
          {isLoading ? (
            <div className="inspector-empty">Loading statutory crosswalk mappings…</div>
          ) : errorMsg !== null ? (
            <div className="error-detail-box">{errorMsg}</div>
          ) : filtered.length === 0 ? (
            <div className="inspector-empty">
              No crosswalk mappings match {search ? `"${search}"` : "this filter"}.
            </div>
          ) : (
            <div className="crosswalk-modal-list">
              {filtered.map((item) => {
                const leftPill = reverseDirection
                  ? formatCrosswalkPill(item.active_ref)
                  : formatCrosswalkPill(item.legacy_ref);
                const rightPill = reverseDirection
                  ? formatCrosswalkPill(item.legacy_ref)
                  : formatCrosswalkPill(item.active_ref);
                const topic = deriveTopicHint(item);

                return (
                  <div
                    key={`${item.legacy_chunk_id}-${item.active_chunk_id}`}
                    className="crosswalk-card"
                  >
                    <div className="crosswalk-card-main">
                      <div className="crosswalk-card-left">
                        <span
                          className={`meta-pill ${
                            reverseDirection ? "meta-pill--active" : "meta-pill--repealed"
                          }`}
                        >
                          {leftPill}
                        </span>
                        <span className="crosswalk-tag">
                          {reverseDirection ? "Active" : "Repealed"}
                        </span>
                      </div>

                      <div className="crosswalk-card-center">
                        <div className="crosswalk-card-target">
                          <ArrowRight size={13} className="crosswalk-arrow" aria-hidden="true" />
                          <span
                            className={`meta-pill ${
                              reverseDirection ? "meta-pill--repealed" : "meta-pill--active"
                            }`}
                          >
                            {rightPill}
                          </span>
                        </div>
                        {topic && <p className="crosswalk-card-topic">{topic}</p>}
                      </div>
                    </div>

                    <button
                      type="button"
                      className="copy-btn crosswalk-action-btn"
                      onClick={() => {
                        onSelectMapping(item.sample_question);
                        onClose();
                      }}
                    >
                      <span>Research Transition</span>
                      <ArrowRight size={12} aria-hidden="true" />
                    </button>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
