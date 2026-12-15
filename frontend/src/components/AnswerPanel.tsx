import {
  ArrowLeftRight,
  ArrowUp,
  Check,
  Copy,
  Download,
  Info,
  Link2,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  ShieldQuestion,
} from "lucide-react";
import { type FormEvent, useEffect, useRef, useState } from "react";

import {
  formatCrosswalkRef,
  formatPinpointCitation,
  parseAnswerSegments,
  parseChunkId,
} from "../lib/chunkParser";
import type { ChunkDetailResponse, QueryResponse } from "../types/api";
import { formatShortCitation } from "../utils/citations";

interface AnswerPanelProps {
  question: string;
  response: QueryResponse;
  latencyMs: number;
  selectedChunkId: string | null;
  chunkCache?: Readonly<Record<string, ChunkDetailResponse>>;
  onSelectChunk: (chunkId: string) => void;
  onSubmitFollowUp: (followUpQuestion: string) => void;
  onNewQuery: () => void;
  onRetryFresh?: () => void;
}

function classifyGuardrailReason(reason: string): { tag: string; headline: string } {
  const lower = reason.toLowerCase();
  if (lower.includes("rate_limited") || lower.includes("rate limit") || lower.includes("429")) {
    return {
      tag: "RATE_LIMITED",
      headline:
        "API rate limit reached — retrieved provisions are ready on the right; wait ~15 seconds and click Retry",
    };
  }
  if (lower.includes("synthesis_timeout") || lower.includes("timed out")) {
    return {
      tag: "SYNTHESIS_TIMEOUT",
      headline:
        "Synthesis timed out before completing — inspect the retrieved provisions on the right or click Retry",
    };
  }
  if (
    lower.includes("no_corpus_match") ||
    lower.includes("no relevant authorities") ||
    lower.includes("insufficient") ||
    lower.includes("no retrieved")
  ) {
    return {
      tag: "NO_CORPUS_MATCH",
      headline: "No relevant authorities found in the indexed corpus",
    };
  }
  if (
    lower.includes("missing_citations") ||
    lower.includes("no [chunk_id]") ||
    lower.includes("omitted required")
  ) {
    return {
      tag: "MISSING_CITATIONS",
      headline: "Draft omitted required inline source citations",
    };
  }
  if (lower.includes("unretrieved") || lower.includes("fabricated")) {
    return {
      tag: "UNRETRIEVED_CITATION",
      headline: "Draft referenced a citation absent from retrieved context",
    };
  }
  if (lower.includes("entailment") || lower.includes("failed closed")) {
    return {
      tag: "ENTAILMENT_GUARD",
      headline: "Verifier could not confirm entailment from source text",
    };
  }
  return {
    tag: "ZERO_HALLUCINATION_GUARD",
    headline: "Guardrail Triggered — No Unsupported Provision Asserted",
  };
}

function formatVerificationReason(reason: string): string {
  return reason.replace(/\[CHUNK_ID\]/g, "source");
}

export function AnswerPanel({
  question,
  response,
  latencyMs,
  selectedChunkId,
  chunkCache = {},
  onSelectChunk,
  onSubmitFollowUp,
  onNewQuery,
  onRetryFresh,
}: AnswerPanelProps) {
  const [copiedAnswer, setCopiedAnswer] = useState(false);
  const [copiedLink, setCopiedLink] = useState(false);
  const [followUp, setFollowUp] = useState("");
  const articleRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    setFollowUp("");
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    articleRef.current?.scrollIntoView({
      behavior: prefersReduced ? "auto" : "smooth",
      block: "nearest",
    });
  }, [question, response]);

  const isVerifiedGrounded = response.verified && !response.abstained;
  const isAbstained = response.abstained;
  const guardrailMeta = classifyGuardrailReason(response.verification_reason);

  const statusBarClass = isVerifiedGrounded
    ? "answer-status-bar answer-status-bar--verified"
    : isAbstained
      ? "answer-status-bar answer-status-bar--abstained"
      : "answer-status-bar answer-status-bar--unverified";

  const statusBadgeClass = isVerifiedGrounded
    ? "status-badge status-badge--verified badge-pop"
    : isAbstained
      ? "status-badge status-badge--abstained badge-pop"
      : "status-badge status-badge--unverified badge-pop";

  const citedSet = new Set(response.cited_chunk_ids.map((id) => id.trim().toUpperCase()));
  const paragraphs = response.answer.split(/\n{2,}/);

  const handleCopyAnswer = async () => {
    try {
      await navigator.clipboard.writeText(response.answer);
      setCopiedAnswer(true);
      window.setTimeout(() => setCopiedAnswer(false), 1600);
    } catch {
      setCopiedAnswer(false);
    }
  };

  const handleExportBrief = () => {
    const statusLabel = isVerifiedGrounded
      ? "Verified Grounded"
      : isAbstained
        ? "Abstained (Zero-Hallucination Guard)"
        : "Unverified";
    const lines: string[] = [
      "# Nyaya-RAG Legal Research Brief",
      "",
      `- **Question:** ${question}`,
      `- **Verification Status:** ${statusLabel}`,
      `- **Verifier Note:** ${response.verification_reason}`,
      `- **Generated:** ${new Date().toISOString()}`,
      "",
      "## Grounded Analysis",
      "",
      response.answer,
      "",
      "## Cited Authorities",
      "",
    ];
    if (response.cited_chunk_ids.length === 0) {
      lines.push("_No grounded citations._");
    } else {
      for (const rawId of response.cited_chunk_ids) {
        const cid = rawId.trim().toUpperCase();
        const detail = chunkCache[cid];
        const meta = parseChunkId(cid);
        const pinpoint = formatPinpointCitation(meta, detail);
        lines.push(`### ${pinpoint} (\`${cid}\`)`);
        if (detail !== undefined) {
          lines.push(`- **Status:** ${detail.status}`);
          lines.push("");
          lines.push(`> ${detail.text}`);
        }
        lines.push("");
      }
    }
    const blob = new Blob([lines.join("\n")], { type: "text/markdown;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `nyaya-brief-${Date.now()}.md`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const handleCopyLink = async () => {
    try {
      await navigator.clipboard.writeText(window.location.href);
      setCopiedLink(true);
      window.setTimeout(() => setCopiedLink(false), 1600);
    } catch {
      setCopiedLink(false);
    }
  };

  const handleFollowUpSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    const trimmed = followUp.trim();
    if (trimmed.length < 3) return;
    onSubmitFollowUp(trimmed);
  };

  return (
    <article
      ref={articleRef}
      key={`${question}-${response.answer.slice(0, 24)}`}
      className="card answer-card enter-glide"
      aria-label="Grounded legal research response"
    >
      <div className={statusBarClass}>
        <div className={statusBadgeClass}>
          {isVerifiedGrounded ? (
            <>
              <ShieldCheck size={14} aria-hidden="true" />
              <span>Verified Grounded</span>
            </>
          ) : isAbstained ? (
            <>
              <ShieldAlert size={14} aria-hidden="true" />
              <span>Abstained · Zero-Hallucination Guard</span>
            </>
          ) : (
            <>
              <ShieldQuestion size={14} aria-hidden="true" />
              <span>Unverified Response</span>
            </>
          )}
        </div>

        <div className="status-bar-right">
          {isAbstained && onRetryFresh !== undefined && (
            <button
              type="button"
              className="copy-btn"
              onClick={onRetryFresh}
              title="Re-run this query bypassing the cache"
              aria-label="Retry fresh without cache"
            >
              <RotateCcw size={11} aria-hidden="true" />
              <span>Retry (Fresh)</span>
            </button>
          )}
          <span className="latency-badge">
            {response.cited_chunk_ids.length}{" "}
            {response.cited_chunk_ids.length === 1 ? "authority" : "authorities"} ·{" "}
            {(latencyMs / 1000).toFixed(2)}s
          </span>
          <button
            type="button"
            className={`copy-btn ${copiedLink ? "copy-btn--copied" : ""}`}
            onClick={() => void handleCopyLink()}
            aria-label="Copy shareable query link"
          >
            {copiedLink ? (
              <>
                <Check size={11} aria-hidden="true" />
                <span>Link Copied</span>
              </>
            ) : (
              <>
                <Link2 size={11} aria-hidden="true" />
                <span>Share</span>
              </>
            )}
          </button>
          <button
            type="button"
            className="copy-btn"
            onClick={handleExportBrief}
            title="Download Markdown research brief with cited authorities"
            aria-label="Export research brief as Markdown"
          >
            <Download size={11} aria-hidden="true" />
            <span>Export Brief</span>
          </button>
          <button
            type="button"
            className={`copy-btn ${copiedAnswer ? "copy-btn--copied" : ""}`}
            onClick={() => void handleCopyAnswer()}
            aria-label="Copy answer text"
          >
            {copiedAnswer ? (
              <>
                <Check size={11} aria-hidden="true" />
                <span>Copied</span>
              </>
            ) : (
              <>
                <Copy size={11} aria-hidden="true" />
                <span>Copy</span>
              </>
            )}
          </button>
        </div>
      </div>

      <div className="answer-question-banner">
        <p className="answer-question-label">Research Query</p>
        <h3 className="answer-question-text">{question}</h3>

        {response.crosswalks !== undefined && response.crosswalks.length > 0 && (
          <div className="crosswalk-strip" aria-label="Statutory transitions">
            {response.crosswalks.map((cw) => {
              const isRepealed = cw.status.toLowerCase() === "repealed";
              const targetRefs = isRepealed
                ? cw.superseded_by.map(formatCrosswalkRef).join(", ")
                : cw.supersedes.map(formatCrosswalkRef).join(", ");
              const label = isRepealed
                ? `Repealed · Replaced by ${targetRefs}`
                : `Replaces ${targetRefs}`;
              return (
                <button
                  key={`cw-${cw.chunk_id}`}
                  type="button"
                  className={`crosswalk-badge ${isRepealed ? "crosswalk-badge--repealed" : ""}`}
                  onClick={() => onSelectChunk(cw.chunk_id)}
                  title={`Inspect ${cw.chunk_id}`}
                >
                  <ArrowLeftRight size={11} aria-hidden="true" />
                  <span>{label}</span>
                </button>
              );
            })}
          </div>
        )}
      </div>

      <div className="answer-body">
        {paragraphs.map((paragraph, pIdx) => {
          const segments = parseAnswerSegments(paragraph);
          return (
            <p key={pIdx} className="answer-paragraph">
              {segments.map((seg, sIdx) => {
                if (seg.type === "text") {
                  return <span key={sIdx}>{seg.content}</span>;
                }

                const isSelected = selectedChunkId === seg.chunkId;
                const isVerifiedCitation = citedSet.has(seg.chunkId);
                const pillClass = [
                  "cite-pill",
                  isSelected ? "cite-pill--active" : "",
                  !isVerifiedCitation && !isSelected ? "cite-pill--unverified" : "",
                ]
                  .filter(Boolean)
                  .join(" ");

                return (
                  <button
                    key={`${seg.chunkId}-${sIdx}`}
                    type="button"
                    className={pillClass}
                    onClick={() => onSelectChunk(seg.chunkId)}
                    title={
                      isVerifiedCitation
                        ? `Inspect cited authority ${seg.chunkId}`
                        : `Marker ${seg.chunkId} (not in cited_chunk_ids)`
                    }
                    aria-pressed={isSelected}
                  >
                    {formatShortCitation(seg.chunkId)}
                  </button>
                );
              })}
            </p>
          );
        })}

        {isAbstained && (
          <div className="abstention-callout" role="note">
            <div className="abstention-callout-head">
              <span className="meta-pill meta-pill--repealed">{guardrailMeta.tag}</span>
              <p className="abstention-callout-title">{guardrailMeta.headline}</p>
            </div>
            <p className="abstention-callout-text">
              {formatVerificationReason(response.verification_reason) ||
                "The verifier could not confirm authoritative, active corpus support for this query and intentionally refused to fabricate a citation."}
            </p>
          </div>
        )}
      </div>

      <footer className="verification-footer">
        <div className="verification-reason-wrap">
          <Info
            size={14}
            style={{ color: "var(--ink-muted)", marginTop: 2, flexShrink: 0 }}
            aria-hidden="true"
          />
          <div>
            <span className="verification-reason-label">Verification Note</span>
            <p className="verification-reason-text">
              {formatVerificationReason(response.verification_reason) ||
                "No verification note returned."}
            </p>
          </div>
        </div>
      </footer>

      <form className="quick-followup-bar" onSubmit={handleFollowUpSubmit}>
        <input
          type="text"
          className="quick-followup-input"
          value={followUp}
          onChange={(e) => setFollowUp(e.target.value)}
          placeholder="Ask a follow-up question or refine this provision…"
          aria-label="Ask a follow-up question"
        />
        <div className="quick-followup-actions">
          <button
            type="button"
            className="text-link-btn"
            onClick={onNewQuery}
            title="Focus top query workbench"
          >
            New Query ↑
          </button>
          <button
            type="submit"
            className="btn-primary"
            style={{ height: 30, padding: "0 11px", fontSize: 12 }}
            disabled={followUp.trim().length < 3}
          >
            <span>Ask</span>
            <ArrowUp size={12} aria-hidden="true" />
          </button>
        </div>
      </form>
    </article>
  );
}
