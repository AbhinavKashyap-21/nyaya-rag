import { useEffect, useState } from "react";

import { InLanguage } from "../../components/InLanguage";
import { Sheet } from "../../components/Sheet";
import { splitChunkText } from "../../lib/textDiff";
import type { ChunkDetailResponse } from "../../types/api";
import { formatShortCitation } from "../../utils/citations";
import { BriefsPanel } from "./BriefsPanel";
import { IngredientsPanel } from "./IngredientsPanel";
import { MootPanel } from "./MootPanel";
import { ProblemsPanel } from "./ProblemsPanel";

export const STUDY_TABS = [
  { id: "ingredients", label: "Ingredients" },
  { id: "problems", label: "Problems" },
  { id: "briefs", label: "Briefs" },
  { id: "moot", label: "Moot" },
] as const;

export type OpenSource = (id: string) => void;

interface StudyViewProps {
  /** The part of the hash after `#study/`. */
  tab: string;
  loadChunk: (id: string) => Promise<ChunkDetailResponse | null>;
  loadSection: (id: string) => Promise<ChunkDetailResponse | null>;
}

export function StudyView({ tab, loadChunk, loadSection }: StudyViewProps) {
  const active = STUDY_TABS.find((t) => t.id === tab)?.id ?? "ingredients";
  const [sourceId, setSourceId] = useState<string | null>(null);

  useEffect(() => setSourceId(null), [active]);

  return (
    <main className="page study">
      <nav className="study-tabs" aria-label="Study tools">
        {STUDY_TABS.map(({ id, label }) => (
          <a key={id} href={`#study/${id}`} aria-current={active === id ? "page" : undefined}>
            {label}
          </a>
        ))}
      </nav>

      {active === "ingredients" && <IngredientsPanel onOpenSource={setSourceId} />}
      {active === "problems" && <ProblemsPanel onOpenSource={setSourceId} />}
      {active === "briefs" && <BriefsPanel onOpenSource={setSourceId} />}
      {active === "moot" && <MootPanel onOpenSource={setSourceId} />}

      <Sheet
        open={sourceId !== null}
        title={sourceId !== null ? formatShortCitation(sourceId) : "Source"}
        variant="drawer"
        onClose={() => setSourceId(null)}
      >
        {sourceId !== null && (
          <SourceText
            key={sourceId}
            // A bare section ID opens the whole section; anything narrower opens that passage.
            load={/_SEC_\d+[A-Z]*$/.test(sourceId) ? loadSection : loadChunk}
            id={sourceId}
          />
        )}
      </Sheet>
    </main>
  );
}

function SourceText({ id, load }: { id: string; load: (id: string) => Promise<ChunkDetailResponse | null> }) {
  const [detail, setDetail] = useState<ChunkDetailResponse | null | undefined>(undefined);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let current = true;
    setDetail(undefined);
    void load(id).then((result) => {
      if (current) setDetail(result);
    });
    return () => {
      current = false;
    };
  }, [id, load, attempt]);

  if (detail === undefined) {
    return (
      <div className="skeleton" role="status" aria-label="Loading source text">
        <i />
        <i />
        <i />
      </div>
    );
  }
  if (detail === null) {
    return (
      <div className="study-note">
        <p>The text couldn’t be loaded.</p>
        <button type="button" className="btn btn--line" onClick={() => setAttempt((n) => n + 1)}>
          Try again
        </button>
      </div>
    );
  }
  const { body } = splitChunkText(detail.text);
  return (
    <div className="source-text">
      {detail.parent_heading !== null && <h3>{detail.parent_heading}</h3>}
      <blockquote>{body}</blockquote>
      <InLanguage text={body} />
    </div>
  );
}
