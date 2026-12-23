import { useState } from "react";

import type { LawSection } from "../types/api";
import { formatShortCitation } from "../utils/citations";
import { LawFeedback } from "./LawFeedback";

interface LawTextProps {
  question: string;
  sections: readonly LawSection[];
  selectedChunkId: string | null;
  onSelectChunk: (chunkId: string) => void;
}

const LONG_PASSAGE = 700;

function Passage({ text }: { text: string }) {
  const [open, setOpen] = useState(text.length <= LONG_PASSAGE * 1.2);
  if (open) return <p>{text}</p>;
  return (
    <p>
      {text.slice(0, text.lastIndexOf(" ", LONG_PASSAGE)).replace(/[\s.,;:—]+$/, "")}…{" "}
      <button type="button" className="more" onClick={() => setOpen(true)}>
        Show the rest
      </button>
    </p>
  );
}

const firstId = (section: LawSection) => section.passages[0]?.chunk_id ?? "";
/** "BNS s. 303", without the subsection the first passage happens to be. */
const numberOf = (section: LawSection) => formatShortCitation(firstId(section)).replace(/ ?\((?!\d{4}\)).*$/, "");
const nameOf = (section: LawSection) =>
  `${section.title || formatShortCitation(firstId(section))}${section.repealed ? " (repealed)" : ""}`;

/**
 * The sections search found, word for word. The closest is open, but it is often not the right one
 * for a question in everyday words, so the others are listed first rather than below its text.
 */
export function LawText({ question, sections, selectedChunkId, onSelectChunk }: LawTextProps) {
  const [picked, setPicked] = useState(0);
  const section = sections[picked];
  if (section === undefined) return null;
  return (
    <div className="law">
      {sections.length > 1 && (
        <>
          <p className="study-note">Closest match first. Pick the section that fits your question.</p>
          <div className="law-list" role="group" aria-label="Sections found">
            {sections.map((s, i) => (
              <button key={firstId(s)} type="button" aria-pressed={i === picked} onClick={() => setPicked(i)}>
                {nameOf(s)}
                {s.title && <span>{numberOf(s)}</span>}
              </button>
            ))}
          </div>
        </>
      )}
      <h3>{nameOf(section)}</h3>
      {section.passages.map(({ chunk_id, text }) => (
        <blockquote key={chunk_id}>
          <button
            type="button"
            className="cite"
            aria-pressed={selectedChunkId === chunk_id}
            title="Read this source"
            onClick={() => onSelectChunk(chunk_id)}
          >
            {formatShortCitation(chunk_id)}
          </button>
          <Passage text={text} />
        </blockquote>
      ))}
      <LawFeedback
        question={question}
        sections={sections}
        current={{ id: section.section_id, name: numberOf(section) }}
      />
    </div>
  );
}
