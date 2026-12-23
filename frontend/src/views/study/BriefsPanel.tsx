import { Check, Copy, Download, Plus, Trash2 } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { useCopy } from "../../hooks/useCopy";
import { useStoredState } from "../../hooks/useStoredState";
import { downloadText } from "../../lib/casebook";
import { type JudgmentDetail, type JudgmentSummary, fetchJudgment, fetchJudgments } from "../../lib/studyApi";
import {
  BRIEF_PARTS,
  type BriefNote,
  type BriefNotes,
  type BriefPart,
  PREPARED_BRIEFS,
  briefToMarkdown,
  isBriefNotes,
} from "../../study/briefs";
import type { OpenSource } from "./StudyView";

const isString = (value: unknown): value is string => typeof value === "string";
const EXCERPT_CHARS = 240;
const paraLabel = (label: string) =>
  /^\d/.test(label) ? `Para ${label}` : label.startsWith("page ") ? `PDF ${label}` : "Front page";
const newId = () => `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;

export function BriefsPanel({ onOpenSource }: { onOpenSource: OpenSource }) {
  const [cases, setCases] = useState<JudgmentSummary[]>(() =>
    PREPARED_BRIEFS.map((b) => ({ citation: b.citation, title: b.title, year: Number(b.key.slice(0, 4)), paragraphs: 0 })),
  );
  const [citation, setCitation] = useStoredState("nyaya-brief-case", "2020 INSC 453", isString);
  const [mode, setMode] = useState<"read" | "write">("read");
  const [notes, setNotes] = useStoredState<BriefNotes>("nyaya-briefs-v1", {}, isBriefNotes);

  useEffect(() => {
    let current = true;
    fetchJudgments()
      .then((list) => {
        if (current && list.length > 0) setCases(list);
      })
      .catch(() => undefined); // the prepared briefs still work offline
    return () => {
      current = false;
    };
  }, []);

  const prepared = PREPARED_BRIEFS.find((b) => b.citation === citation);
  const summary = cases.find((c) => c.citation === citation);
  const title = prepared?.title ?? summary?.title ?? citation;
  const writing = mode === "write" || prepared === undefined;

  return (
    <>
      <header className="page-head">
        <h1>Case briefs</h1>
        <p>Every line links to its paragraph. Read a prepared brief, or write your own from the judgment.</p>
      </header>
      <label className="study-pick">
        <span>Judgment</span>
        <select value={citation} onChange={(e) => setCitation(e.target.value)}>
          {cases.map((c) => (
            <option key={c.citation} value={c.citation}>
              {PREPARED_BRIEFS.find((b) => b.citation === c.citation)?.title ?? c.title}, {c.citation}
            </option>
          ))}
        </select>
      </label>
      {prepared !== undefined && (
        <div className="segmented" role="group" aria-label="Brief">
          <button type="button" aria-pressed={!writing} onClick={() => setMode("read")}>
            Prepared brief
          </button>
          <button type="button" aria-pressed={writing} onClick={() => setMode("write")}>
            Write my own
          </button>
        </div>
      )}

      {prepared !== undefined && !writing && (
        <article className="brief">
          <h2>{prepared.title}</h2>
          <p className="brief-line">{prepared.oneLine}</p>
          {BRIEF_PARTS.map(({ id, title: heading }) => (
            <section key={id}>
              <h3>{heading}</h3>
              <ul>
                {prepared.parts[id].map((point) => (
                  <li key={point.text}>
                    {point.text}{" "}
                    {point.paras.map((n) => (
                      <button
                        key={n}
                        type="button"
                        className="cite"
                        onClick={() => onOpenSource(prepared.ids?.[n] ?? `${prepared.key}_PARA_${n}`)}
                      >
                        Para {n}
                      </button>
                    ))}
                  </li>
                ))}
              </ul>
            </section>
          ))}
          <p className="watch">{prepared.today}</p>
        </article>
      )}

      {writing && (
        <BriefBuilder
          key={citation}
          citation={citation}
          title={title}
          notes={notes[citation] ?? []}
          onNotes={(update) => setNotes((prev) => ({ ...prev, [citation]: update(prev[citation] ?? []) }))}
          onOpenSource={onOpenSource}
        />
      )}
    </>
  );
}

interface BuilderProps {
  citation: string;
  title: string;
  notes: readonly BriefNote[];
  onNotes: (update: (prev: BriefNote[]) => BriefNote[]) => void;
  onOpenSource: OpenSource;
}

function BriefBuilder({ citation, title, notes, onNotes, onOpenSource }: BuilderProps) {
  const [part, setPart] = useState<BriefPart>("facts");
  const [judgment, setJudgment] = useState<JudgmentDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [copied, copy] = useCopy();

  const load = useCallback(() => {
    setError(null);
    fetchJudgment(citation)
      .then(setJudgment)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "That didn’t work."));
  }, [citation]);
  useEffect(load, [load]);

  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  const [ownOnly, setOwnOnly] = useState(true);
  const paragraphs = (judgment?.paragraphs ?? []).filter((p) => {
    const text = `${p.label} ${p.text}`.toLowerCase();
    return (!ownOnly || !p.quoted) && words.every((w) => text.includes(w));
  });
  const heading = BRIEF_PARTS.find((b) => b.id === part)?.title ?? "";
  const markdown = () => briefToMarkdown(title, citation, notes);

  return (
    <div className="builder">
      <section className="builder-brief" aria-label="Your brief">
        <h2>{title}</h2>
        {BRIEF_PARTS.map(({ id, title: name, hint }) => (
          <div key={id} className="builder-part" data-active={part === id}>
            <button type="button" aria-pressed={part === id} onClick={() => setPart(id)}>
              <h3>{name}</h3>
              <span>{hint}</span>
            </button>
            {notes
              .filter((n) => n.part === id)
              .map((n) => (
                <div key={n.id} className="builder-note">
                  <button type="button" className="cite" onClick={() => n.chunkId !== null && onOpenSource(n.chunkId)}>
                    {n.label}
                  </button>
                  <textarea
                    rows={2}
                    value={n.note}
                    placeholder={n.excerpt}
                    aria-label={`${name}, ${n.label}, in your words`}
                    onChange={(e) =>
                      onNotes((prev) => prev.map((x) => (x.id === n.id ? { ...x, note: e.target.value } : x)))
                    }
                  />
                  <button
                    type="button"
                    className="icon-btn"
                    aria-label={`Remove ${n.label} from ${name}`}
                    onClick={() => onNotes((prev) => prev.filter((x) => x.id !== n.id))}
                  >
                    <Trash2 size={18} aria-hidden="true" />
                  </button>
                </div>
              ))}
          </div>
        ))}
        {notes.length > 0 && (
          <div className="btn-row">
            <button type="button" className="btn btn--red" onClick={() => copy("brief", markdown())}>
              {copied === "brief" ? <Check size={18} aria-hidden="true" /> : <Copy size={18} aria-hidden="true" />}
              {copied === "brief" ? "Copied" : "Copy brief"}
            </button>
            <button
              type="button"
              className="btn btn--line"
              onClick={() => downloadText(`brief-${citation.replace(/\s+/g, "-").toLowerCase()}.md`, markdown())}
            >
              <Download size={18} aria-hidden="true" />
              Download
            </button>
          </div>
        )}
      </section>

      <section className="builder-paras" aria-label="Paragraphs of the judgment">
        <label className="field">
          <input
            type="search"
            value={search}
            placeholder="Find a paragraph"
            aria-label="Find a paragraph"
            onChange={(e) => setSearch(e.target.value)}
          />
        </label>
        <label className="check-line">
          <input type="checkbox" checked={!ownOnly} onChange={(e) => setOwnOnly(!e.target.checked)} />
          Include headnotes, quotations and separate opinions
        </label>
        {error !== null && (
          <div className="study-note" role="alert">
            <p>{error}</p>
            <button type="button" className="btn btn--line" onClick={load}>
              Try again
            </button>
          </div>
        )}
        {judgment === null && error === null && <p className="study-note">Loading the judgment</p>}
        {judgment !== null && paragraphs.length === 0 && <p className="study-note">No paragraph has those words.</p>}
        <ol>
          {paragraphs.map((p) => (
            <li key={p.chunk_id}>
              <button type="button" className="para-text" onClick={() => onOpenSource(p.chunk_id)}>
                <b>{paraLabel(p.label)}</b>
                {p.quoted && <span className="tag tag--repealed">Outside the main judgment</span>}
                <span>{p.text.slice(0, EXCERPT_CHARS)}</span>
              </button>
              <button
                type="button"
                className="tool"
                onClick={() =>
                  onNotes((prev) => [
                    ...prev,
                    {
                      id: newId(),
                      part,
                      chunkId: p.chunk_id,
                      label: paraLabel(p.label),
                      excerpt: p.text.slice(0, EXCERPT_CHARS),
                      note: "",
                    },
                  ])
                }
              >
                <Plus size={16} aria-hidden="true" />
                Add to {heading.toLowerCase()}
              </button>
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}
