import { ArrowRight, Bookmark, BookmarkCheck, Check, Copy, Quote } from "lucide-react";
import { useEffect, useRef } from "react";

import { useCopy } from "../hooks/useCopy";
import { formatPinpointCitation, parseChunkId } from "../lib/chunkParser";
import { splitChunkText } from "../lib/textDiff";
import type { ChunkDetailResponse } from "../types/api";
import { formatShortCitation } from "../utils/citations";
import { InLanguage } from "./InLanguage";

interface SourceCardProps {
  chunkId: string;
  detail: ChunkDetailResponse | undefined;
  loading: boolean;
  error: string | undefined;
  expanded: boolean;
  selected: boolean;
  /** Changes on every selection so re-selecting scrolls the card back into view. */
  focusNonce: number;
  unverified: boolean;
  saved: boolean;
  onToggleExpand: () => void;
  onToggleSave: () => void;
  onSelectChunk: (chunkId: string) => void;
}

export function SourceCard({
  chunkId,
  detail,
  loading,
  error,
  expanded,
  selected,
  focusNonce,
  unverified,
  saved,
  onToggleExpand,
  onToggleSave,
  onSelectChunk,
}: SourceCardProps) {
  const ref = useRef<HTMLElement | null>(null);
  const [copied, copy] = useCopy();
  const meta = parseChunkId(chunkId);
  const citation = formatPinpointCitation(meta, detail);
  const status = detail?.status.toLowerCase() ?? meta.statusHint;
  const repealed = status === "repealed";
  const label = repealed ? "Repealed" : meta.kind === "judgment" ? "Judgment" : "In force";
  const links = repealed ? detail?.superseded_by : detail?.supersedes;

  useEffect(() => {
    if (selected && focusNonce > 0) ref.current?.scrollIntoView({ block: "nearest" });
  }, [selected, focusNonce]);

  return (
    <section
      ref={ref}
      className={`source ${selected ? "source--selected" : ""} ${repealed ? "source--repealed" : ""}`}
    >
      <button type="button" className="source-head" aria-expanded={expanded} onClick={onToggleExpand}>
        <strong>{formatShortCitation(chunkId).replace(/ \(Repealed\)$/, "")}</strong>
        <span className={`tag tag--${repealed ? "repealed" : meta.kind === "judgment" ? "judgment" : "active"}`}>
          {label}
        </span>
        <span className="source-title">{detail?.parent_heading ?? meta.displayTitle}</span>
      </button>

      {unverified && <p className="source-warn">Mentioned in the answer but not confirmed by the checker.</p>}

      {expanded && (
        <div className="source-body">
          {loading ? (
            <div className="skeleton" role="status" aria-label="Loading source text">
              <i />
              <i />
              <i />
            </div>
          ) : error !== undefined ? (
            <p className="source-warn">{error}</p>
          ) : detail !== undefined ? (
            <>
              <blockquote>{splitChunkText(detail.text).body}</blockquote>
              <InLanguage text={splitChunkText(detail.text).body} />
            </>
          ) : null}

          {links !== undefined && links.length > 0 && (
            <div className="source-links">
              {links.map((id) => (
                <button key={id} type="button" className="chip" onClick={() => onSelectChunk(id)}>
                  {repealed ? "Now" : "Was"} {formatShortCitation(id).replace(/ \(Repealed\)$/, "")}
                  <ArrowRight size={14} aria-hidden="true" />
                </button>
              ))}
            </div>
          )}
        </div>
      )}

      <div className="source-tools">
        <button type="button" className="tool" aria-pressed={saved} onClick={onToggleSave}>
          {saved ? <BookmarkCheck size={16} aria-hidden="true" /> : <Bookmark size={16} aria-hidden="true" />}
          {saved ? "Saved" : "Save"}
        </button>
        <button type="button" className="tool" title={citation} onClick={() => copy("cite", citation)}>
          {copied === "cite" ? <Check size={16} aria-hidden="true" /> : <Quote size={16} aria-hidden="true" />}
          {copied === "cite" ? "Copied" : "Cite"}
        </button>
        {expanded && detail !== undefined && (
          <button type="button" className="tool" onClick={() => copy("text", detail.text)}>
            {copied === "text" ? <Check size={16} aria-hidden="true" /> : <Copy size={16} aria-hidden="true" />}
            {copied === "text" ? "Copied" : "Copy text"}
          </button>
        )}
      </div>
    </section>
  );
}
