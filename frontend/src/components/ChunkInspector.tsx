import {
  ArrowLeftRight,
  BookOpen,
  Check,
  ChevronDown,
  ChevronUp,
  Copy,
  Gavel,
  Hash,
  Quote,
  ShieldAlert,
  ShieldCheck,
} from "lucide-react";
import type React from "react";
import { useEffect, useRef, useState } from "react";

import {
  extractInlineChunkIds,
  formatCrosswalkRef,
  formatPinpointCitation,
  parseChunkId,
} from "../lib/chunkParser";
import type {
  ChunkDetailResponse,
  CrosswalkBadge,
  ParsedChunkMeta,
  QueryResponse,
} from "../types/api";
import { formatShortCitation } from "../utils/citations";

interface ChunkInspectorProps {
  response: QueryResponse | null;
  selectedChunkId: string | null;
  focusNonce: number;
  expandedIds: ReadonlySet<string>;
  chunkCache: Readonly<Record<string, ChunkDetailResponse>>;
  loadingChunkIds: ReadonlySet<string>;
  chunkErrors: Readonly<Record<string, string>>;
  onToggleExpand: (chunkId: string) => void;
  onSelectChunk: (chunkId: string) => void;
}

type InspectorTab = "authorities" | "trace";

interface ChunkCardProps {
  index: number;
  meta: ParsedChunkMeta;
  detail: ChunkDetailResponse | undefined;
  crosswalk: CrosswalkBadge | undefined;
  isLoadingDetail: boolean;
  detailError: string | undefined;
  isSelected: boolean;
  isPulsing: boolean;
  isExpanded: boolean;
  isUnverifiedInline: boolean;
  onToggleExpand: () => void;
  onSelect: () => void;
  onSelectCrosswalk: (chunkId: string) => void;
  registerRef: (node: HTMLDivElement | null) => void;
}

function ChunkCard({
  index,
  meta,
  detail,
  crosswalk,
  isLoadingDetail,
  detailError,
  isSelected,
  isPulsing,
  isExpanded,
  isUnverifiedInline,
  onToggleExpand,
  onSelect,
  onSelectCrosswalk,
  registerRef,
}: ChunkCardProps) {
  const [copiedId, setCopiedId] = useState(false);
  const [copiedPinpoint, setCopiedPinpoint] = useState(false);
  const [copiedText, setCopiedText] = useState(false);

  const pinpointCitation = formatPinpointCitation(meta, detail);

  const handleCopyId = async () => {
    try {
      await navigator.clipboard.writeText(meta.chunkId);
      setCopiedId(true);
      window.setTimeout(() => setCopiedId(false), 1500);
    } catch {
      setCopiedId(false);
    }
  };

  const handleCopyPinpoint = async () => {
    try {
      await navigator.clipboard.writeText(pinpointCitation);
      setCopiedPinpoint(true);
      window.setTimeout(() => setCopiedPinpoint(false), 1600);
    } catch {
      setCopiedPinpoint(false);
    }
  };

  const handleCopyText = async () => {
    if (detail === undefined) return;
    try {
      await navigator.clipboard.writeText(detail.text);
      setCopiedText(true);
      window.setTimeout(() => setCopiedText(false), 1500);
    } catch {
      setCopiedText(false);
    }
  };

  const effectiveStatus = detail?.status.toLowerCase() ?? meta.statusHint;
  const statusPillClass =
    effectiveStatus === "active"
      ? "meta-pill meta-pill--active"
      : effectiveStatus === "repealed"
        ? "meta-pill meta-pill--repealed"
        : meta.statusHint === "precedent"
          ? "meta-pill meta-pill--precedent"
          : "meta-pill";

  const statusBadgeText =
    detail !== undefined ? detail.status.toUpperCase() : meta.statusLabel;

  const KindIcon = meta.kind === "judgment" ? Gavel : meta.kind === "statute" ? BookOpen : Hash;
  const displayHeading =
    detail?.parent_heading !== null && detail?.parent_heading !== undefined
      ? `${detail.parent_heading} (${detail.section_or_para})`
      : meta.displayTitle;

  return (
    <div
      ref={registerRef}
      className={[
        "chunk-card",
        "enter-stagger",
        isSelected ? "chunk-card--active" : "",
        isPulsing ? "chunk-card-pulse" : "",
      ]
        .filter(Boolean)
        .join(" ")}
      style={{ "--stagger-idx": Math.min(index, 8) } as React.CSSProperties}
      data-chunk-id={meta.chunkId}
    >
      <div className="chunk-card-top">
        <button
          type="button"
          className="chunk-id-btn"
          onClick={onSelect}
          title={`Inspect verbatim authority text (${meta.chunkId})`}
        >
          {formatShortCitation(meta.chunkId)}
        </button>

        <div style={{ display: "flex", alignItems: "center", gap: 4, flexShrink: 0 }}>
          <button
            type="button"
            className={`copy-btn ${copiedPinpoint ? "copy-btn--copied" : ""}`}
            onClick={() => void handleCopyPinpoint()}
            title={`Copy pinpoint citation: ${pinpointCitation}`}
            aria-label={`Copy pinpoint citation ${pinpointCitation}`}
          >
            {copiedPinpoint ? (
              <>
                <Check size={11} aria-hidden="true" />
                <span>Copied pinpoint</span>
              </>
            ) : (
              <>
                <Quote size={10} aria-hidden="true" />
                <span>Copy Pinpoint</span>
              </>
            )}
          </button>

          <button
            type="button"
            className={`copy-btn ${copiedId ? "copy-btn--copied" : ""}`}
            onClick={() => void handleCopyId()}
            aria-label={`Copy chunk ID ${meta.chunkId}`}
          >
            {copiedId ? (
              <>
                <Check size={11} aria-hidden="true" />
                <span>Copied</span>
              </>
            ) : (
              <>
                <Copy size={11} aria-hidden="true" />
                <span>Copy ID</span>
              </>
            )}
          </button>
        </div>
      </div>

      <h4 className="chunk-heading">{displayHeading}</h4>

      <div className="chunk-badges">
        <span className="meta-pill">
          <KindIcon size={10} aria-hidden="true" />
          <span>
            {detail !== undefined
              ? detail.doc_type
              : meta.kind === "judgment"
                ? "Judgment"
                : meta.kind === "statute"
                  ? "Statute"
                  : "Chunk"}
          </span>
        </span>
        <span className={statusPillClass}>{statusBadgeText}</span>
        {(() => {
          const supList = detail?.supersedes ?? crosswalk?.supersedes ?? [];
          const byList = detail?.superseded_by ?? crosswalk?.superseded_by ?? [];
          if (effectiveStatus === "repealed" && byList.length > 0) {
            return (
              <span className="crosswalk-badge crosswalk-badge--repealed">
                <ArrowLeftRight size={10} aria-hidden="true" />
                <span>Repealed · Replaced by {byList.map(formatCrosswalkRef).join(", ")}</span>
              </span>
            );
          }
          if (supList.length > 0) {
            return (
              <span className="crosswalk-badge">
                <ArrowLeftRight size={10} aria-hidden="true" />
                <span>Replaces {supList.map(formatCrosswalkRef).join(" / ")}</span>
              </span>
            );
          }
          return null;
        })()}
        {isUnverifiedInline && (
          <span className="meta-pill meta-pill--repealed">Not in verified list</span>
        )}
      </div>

      <button
        type="button"
        className="chunk-expand-btn"
        onClick={onToggleExpand}
        aria-expanded={isExpanded}
      >
        <span>{isExpanded ? "Hide verbatim source & metadata" : "Inspect verbatim source"}</span>
        {isExpanded ? (
          <ChevronUp size={13} aria-hidden="true" />
        ) : (
          <ChevronDown size={13} aria-hidden="true" />
        )}
      </button>

      <div
        className={`chunk-accordion ${isExpanded ? "chunk-accordion--open" : ""}`}
        aria-hidden={!isExpanded}
      >
        <div className="chunk-accordion-inner">
          <div style={{ display: "flex", flexDirection: "column", gap: 8, paddingTop: 4 }}>
            {isLoadingDetail ? (
              <div className="verbatim-box" aria-label="Loading verbatim text">
                <div className="skeleton-line" style={{ width: "92%" }} />
                <div className="skeleton-line" style={{ width: "100%" }} />
                <div className="skeleton-line" style={{ width: "74%" }} />
              </div>
            ) : detailError !== undefined ? (
              <div className="verbatim-error">{detailError}</div>
            ) : detail !== undefined ? (
              <div className="verbatim-box">
                <div className="verbatim-box-head">
                  <span className="mono" style={{ fontSize: 10, color: "var(--ink-muted)" }}>
                    VERBATIM EXCERPT
                  </span>
                  <button
                    type="button"
                    className={`copy-btn ${copiedText ? "copy-btn--copied" : ""}`}
                    onClick={() => void handleCopyText()}
                    aria-label="Copy verbatim excerpt"
                  >
                    {copiedText ? (
                      <>
                        <Check size={10} aria-hidden="true" />
                        <span>Copied</span>
                      </>
                    ) : (
                      <>
                        <Copy size={10} aria-hidden="true" />
                        <span>Copy Excerpt</span>
                      </>
                    )}
                  </button>
                </div>
                <p className="verbatim-text">{detail.text}</p>

                {(detail.supersedes.length > 0 || detail.superseded_by.length > 0) && (
                  <div className="crosswalk-row">
                    {detail.supersedes.map((targetId) => (
                      <button
                        key={`sup-${targetId}`}
                        type="button"
                        className="cite-pill"
                        onClick={() => onSelectCrosswalk(targetId)}
                        title={`Inspect superseded provision ${targetId}`}
                      >
                        supersedes: {targetId}
                      </button>
                    ))}
                    {detail.superseded_by.map((targetId) => (
                      <button
                        key={`by-${targetId}`}
                        type="button"
                        className="cite-pill"
                        onClick={() => onSelectCrosswalk(targetId)}
                        title={`Inspect replacing provision ${targetId}`}
                      >
                        replaced by: {targetId}
                      </button>
                    ))}
                  </div>
                )}
              </div>
            ) : null}

            <div className="chunk-details-grid">
              <span className="chunk-detail-key">code</span>
              <span className="chunk-detail-val">
                {detail?.act_or_citation ?? meta.actOrCitationCode}
              </span>

              {(detail?.year ?? meta.year) !== null && (
                <>
                  <span className="chunk-detail-key">year</span>
                  <span className="chunk-detail-val">{detail?.year ?? meta.year}</span>
                </>
              )}

              {(detail?.section_or_para ?? meta.sectionOrPara) !== null && (
                <>
                  <span className="chunk-detail-key">locator</span>
                  <span className="chunk-detail-val">
                    {detail?.section_or_para ?? meta.sectionOrPara}
                  </span>
                </>
              )}

              {(detail?.court ?? meta.court) !== null && (
                <>
                  <span className="chunk-detail-key">court</span>
                  <span className="chunk-detail-val">{detail?.court ?? meta.court}</span>
                </>
              )}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

export function ChunkInspector({
  response,
  selectedChunkId,
  focusNonce,
  expandedIds,
  chunkCache,
  loadingChunkIds,
  chunkErrors,
  onToggleExpand,
  onSelectChunk,
}: ChunkInspectorProps) {
  const [activeTab, setActiveTab] = useState<InspectorTab>("authorities");
  const [copiedAllPinpoints, setCopiedAllPinpoints] = useState(false);
  const [pulsingId, setPulsingId] = useState<string | null>(null);
  const scrollContainerRef = useRef<HTMLDivElement | null>(null);
  const cardRefs = useRef<Record<string, HTMLDivElement | null>>({});

  useEffect(() => {
    if (selectedChunkId === null || focusNonce === 0) return;
    setActiveTab("authorities");

    const frame = window.requestAnimationFrame(() => {
      const container = scrollContainerRef.current;
      const node = cardRefs.current[selectedChunkId];
      if (container !== null && node !== null && node !== undefined) {
        const containerRect = container.getBoundingClientRect();
        const nodeRect = node.getBoundingClientRect();
        const targetTop =
          container.scrollTop + (nodeRect.top - containerRect.top) - 8;
        container.scrollTo({ top: Math.max(0, targetTop), behavior: "smooth" });
      } else if (node !== null && node !== undefined) {
        node.scrollIntoView({ behavior: "smooth", block: "nearest" });
      }
      setPulsingId(selectedChunkId);
    });

    const timer = window.setTimeout(() => setPulsingId(null), 920);
    return () => {
      window.cancelAnimationFrame(frame);
      window.clearTimeout(timer);
    };
  }, [selectedChunkId, focusNonce]);

  const citedIds =
    response !== null
      ? Array.from(new Set(response.cited_chunk_ids.map((id) => id.trim().toUpperCase())))
      : [];
  const citedSet = new Set(citedIds);

  const inlineExtraIds =
    response !== null
      ? extractInlineChunkIds(response.answer).filter((id) => !citedSet.has(id))
      : [];

  const allDisplayIds = [...citedIds, ...inlineExtraIds];

  const handleCopyAllPinpoints = async () => {
    if (allDisplayIds.length === 0) return;
    const formatted = allDisplayIds
      .map((cid, i) => {
        const pinpoint = formatPinpointCitation(parseChunkId(cid), chunkCache[cid]);
        return `${i + 1}. ${pinpoint} [${cid}]`;
      })
      .join("\n");
    try {
      await navigator.clipboard.writeText(formatted);
      setCopiedAllPinpoints(true);
      window.setTimeout(() => setCopiedAllPinpoints(false), 1600);
    } catch {
      setCopiedAllPinpoints(false);
    }
  };

  return (
    <aside className="inspector-column" aria-label="Cited Authorities Inspector">
      <div className="inspector-header">
        <div className="inspector-title-group">
          <h2 className="section-label">Inspector</h2>
          <span className="count-chip">{citedIds.length}</span>
          {response !== null &&
            ((response.crosswalks?.length ?? 0) > 0 || response.repealed_excluded === false) && (
              <span
                className={`crosswalk-status-pill ${
                  response.repealed_excluded === false ? "crosswalk-status-pill--repealed" : ""
                }`}
              >
                <ArrowLeftRight size={10} aria-hidden="true" />
                <span>
                  {response.repealed_excluded === false
                    ? "Repealed included"
                    : `${response.crosswalks?.length ?? 0} crosswalk`}
                </span>
              </span>
            )}
        </div>

        {response !== null && (
          <div className="filter-pills" role="tablist" aria-label="Inspector view">
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "authorities"}
              className={`filter-pill ${activeTab === "authorities" ? "filter-pill--active" : ""}`}
              onClick={() => setActiveTab("authorities")}
            >
              Authorities
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={activeTab === "trace"}
              className={`filter-pill ${activeTab === "trace" ? "filter-pill--active" : ""}`}
              onClick={() => setActiveTab("trace")}
            >
              Trace
            </button>
          </div>
        )}
      </div>

      {response === null ? (
        <div className="inspector-empty">
          Submit a query to inspect deterministic statutory and judgment citations, verifier
          traces, and verbatim corpus excerpts.
        </div>
      ) : activeTab === "trace" ? (
        <div className="card trace-panel" aria-label="Verifier and Citation Trace">
          <div className="trace-row">
            <span className="diagnostic-key">Verification Status</span>
            <span
              className={`meta-pill ${
                response.verified && !response.abstained
                  ? "meta-pill--active"
                  : "meta-pill--repealed"
              }`}
            >
              {response.verified && !response.abstained ? (
                <>
                  <ShieldCheck size={10} aria-hidden="true" />
                  <span>Passed Entailment</span>
                </>
              ) : (
                <>
                  <ShieldAlert size={10} aria-hidden="true" />
                  <span>{response.abstained ? "Abstained (Fail-Closed)" : "Unverified"}</span>
                </>
              )}
            </span>
          </div>

          <div className="trace-row">
            <span className="diagnostic-key">Repealed Law Filter</span>
            <span className="meta-pill">
              {response.repealed_excluded !== false
                ? "Repealed Provisions Excluded"
                : "Repealed Provisions Included"}
            </span>
          </div>

          <div className="trace-block">
            <span className="diagnostic-key">Verifier Note</span>
            <p className="trace-reason">{response.verification_reason}</p>
          </div>

          <div className="trace-block">
            <span className="diagnostic-key">Cited Authorities ({citedIds.length})</span>
            {citedIds.length === 0 ? (
              <p className="trace-reason" style={{ color: "var(--ink-muted)" }}>
                None cited.
              </p>
            ) : (
              <div className="crosswalk-row" style={{ borderTop: "none", paddingTop: 4 }}>
                {citedIds.map((cid) => (
                  <button
                    key={`trace-${cid}`}
                    type="button"
                    className="cite-pill"
                    onClick={() => onSelectChunk(cid)}
                    title={cid}
                  >
                    {formatShortCitation(cid)}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      ) : allDisplayIds.length === 0 ? (
        <div className="card guardrail-empty-card enter-glide">
          {response.abstained ? (
            <>
              <span className="meta-pill meta-pill--repealed" style={{ alignSelf: "flex-start" }}>
                <ShieldAlert size={11} aria-hidden="true" />
                <span>0 grounded citations · Hallucination prevented</span>
              </span>
              <p className="guardrail-empty-copy">
                The verification guardrail abstained because no active statutory section or
                binding precedent in the corpus supported this query.
              </p>
            </>
          ) : (
            <p className="guardrail-empty-copy">
              No cited_chunk_ids were returned for this response.
            </p>
          )}
        </div>
      ) : (
        <div ref={scrollContainerRef} className="inspector-scroll">
          {allDisplayIds.length > 0 && (
            <div className="inspector-authorities-bar">
              <span className="diagnostic-key">
                {allDisplayIds.length} {allDisplayIds.length === 1 ? "Authority" : "Authorities"}
              </span>
              <button
                type="button"
                className={`copy-btn ${copiedAllPinpoints ? "copy-btn--copied" : ""}`}
                onClick={() => void handleCopyAllPinpoints()}
                title="Copy numbered pinpoint citations for all authorities"
              >
                {copiedAllPinpoints ? (
                  <>
                    <Check size={11} aria-hidden="true" />
                    <span>Copied all</span>
                  </>
                ) : (
                  <>
                    <Quote size={10} aria-hidden="true" />
                    <span>Copy All Pinpoints</span>
                  </>
                )}
              </button>
            </div>
          )}
          {allDisplayIds.map((chunkId, idx) => {
            const meta = parseChunkId(chunkId);
            const cw = response.crosswalks?.find(
              (item) => item.chunk_id.trim().toUpperCase() === chunkId,
            );
            return (
              <ChunkCard
                key={chunkId}
                index={idx}
                meta={meta}
                detail={chunkCache[chunkId]}
                crosswalk={cw}
                isLoadingDetail={loadingChunkIds.has(chunkId)}
                detailError={chunkErrors[chunkId]}
                isSelected={selectedChunkId === chunkId}
                isPulsing={pulsingId === chunkId}
                isExpanded={expandedIds.has(chunkId)}
                isUnverifiedInline={!citedSet.has(chunkId)}
                onToggleExpand={() => onToggleExpand(chunkId)}
                onSelect={() => onSelectChunk(chunkId)}
                onSelectCrosswalk={(targetId) => onSelectChunk(targetId)}
                registerRef={(node) => {
                  cardRefs.current[chunkId] = node;
                }}
              />
            );
          })}
        </div>
      )}
    </aside>
  );
}
