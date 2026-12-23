import { Check, Quote } from "lucide-react";
import type { ReactNode } from "react";

import { useCopy } from "../hooks/useCopy";
import { extractInlineChunkIds, formatPinpointCitation, parseChunkId } from "../lib/chunkParser";
import type { ChunkDetailResponse, QueryResponse } from "../types/api";

interface SourceListProps {
  response: QueryResponse;
  selectedChunkId: string | null;
  chunkCache: Readonly<Record<string, ChunkDetailResponse>>;
  renderSource: (chunkId: string, unverified: boolean) => ReactNode;
}

export function SourceList({ response, selectedChunkId, chunkCache, renderSource }: SourceListProps) {
  const [copied, copy] = useCopy();
  const cited = [...new Set(response.cited_chunk_ids.map((id) => id.trim().toUpperCase()))];
  const inlineOnly = extractInlineChunkIds(response.answer).filter((id) => !cited.includes(id));
  const listed = [...cited, ...inlineOnly];
  // Following a "Was" or "Now" link can open a section the answer never cited.
  const linked = selectedChunkId !== null && !listed.includes(selectedChunkId) ? selectedChunkId : null;

  return (
    <aside className="sources" aria-label="Sources">
      <div className="sources-head">
        <h2>Sources</h2>
        {listed.length > 0 && (
          <button
            type="button"
            className="tool"
            onClick={() =>
              copy(
                "all",
                listed
                  .map((id, i) => `${i + 1}. ${formatPinpointCitation(parseChunkId(id), chunkCache[id])}`)
                  .join("\n"),
              )
            }
          >
            {copied === "all" ? <Check size={16} aria-hidden="true" /> : <Quote size={16} aria-hidden="true" />}
            {copied === "all" ? "Copied" : "Cite all"}
          </button>
        )}
      </div>
      {listed.length === 0 && linked === null && (
        <p className="empty-note">
          {response.abstained
            ? "No source was confirmed for this question."
            : "This answer came back without sources."}
        </p>
      )}
      {linked !== null && renderSource(linked, false)}
      {listed.map((id) => renderSource(id, inlineOnly.includes(id)))}
    </aside>
  );
}
