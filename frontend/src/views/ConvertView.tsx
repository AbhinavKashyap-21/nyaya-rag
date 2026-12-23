import { MessageSquareText, Search } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";

import {
  ACT_NAMES,
  type ActPair,
  PAIR_LABELS,
  type SectionMapping,
  type SectionRef,
  SUCCESSOR,
  searchDropped,
  searchMappings,
} from "../lib/crosswalk";
import { type DiffRun, diffWords, splitChunkText } from "../lib/textDiff";
import type { ChunkDetailResponse } from "../types/api";

type LoadSection = (sectionId: string) => Promise<ChunkDetailResponse | null>;
type SectionText = { state: "loading" } | { state: "missing" } | { state: "ready"; text: string };

interface ConvertViewProps {
  mappings: readonly SectionMapping[];
  selectedKey: string;
  onSelect: (key: string) => void;
  loadSection: LoadSection;
  onResearch: (mapping: SectionMapping) => void;
}

function useSectionText(ref: SectionRef, loadSection: LoadSection): SectionText {
  const [result, setResult] = useState<SectionText>({ state: "loading" });
  useEffect(() => {
    let cancelled = false;
    setResult({ state: "loading" });
    void loadSection(ref.chunkId).then((detail) => {
      if (cancelled) return;
      setResult(
        detail !== null
          ? { state: "ready", text: splitChunkText(detail.text).body }
          : { state: "missing" },
      );
    });
    return () => {
      cancelled = true;
    };
  }, [ref, loadSection]);
  return result;
}

function Wording({ section, text, runs, old }: {
  section: SectionRef;
  text: SectionText;
  runs: DiffRun[] | null;
  old: boolean;
}) {
  return (
    <section className={`wording ${old ? "wording--old" : "wording--new"}`}>
      <header>
        <span className="stamp">{old ? "Repealed" : "In force"}</span>
        <h3>
          {section.act} {section.section}
        </h3>
        <p>{ACT_NAMES[section.act]}</p>
      </header>
      {text.state === "loading" ? (
        <div className="skeleton" role="status" aria-label="Loading section text">
          <i />
          <i />
          <i />
        </div>
      ) : text.state === "missing" ? (
        <p className="empty-note">This section’s text isn’t available from the library right now.</p>
      ) : (
        <p className="wording-text">
          {runs === null
            ? text.text
            : runs.map((run, i) =>
                run.changed ? (
                  old ? <del key={i}>{run.text} </del> : <ins key={i}>{run.text} </ins>
                ) : (
                  <span key={i}>{run.text} </span>
                ),
              )}
        </p>
      )}
    </section>
  );
}

function Comparison({ mapping, loadSection, onResearch }: {
  mapping: SectionMapping;
  loadSection: LoadSection;
  onResearch: (mapping: SectionMapping) => void;
}) {
  const before = useSectionText(mapping.legacy, loadSection);
  const after = useSectionText(mapping.current, loadSection);
  const diff = useMemo(
    () =>
      before.state === "ready" && after.state === "ready" ? diffWords(before.text, after.text) : null,
    [before, after],
  );

  return (
    <div className="comparison">
      <h2>{mapping.topic}</h2>
      {mapping.alsoIn.length > 0 && (
        <p className="comparison-sum">
          Part of the old section is now in{" "}
          {mapping.alsoIn.map((ref) => `${ref.act} ${ref.section}`).join(", ")}.
        </p>
      )}
      <p className="comparison-sum">
        {diff !== null
          ? "Words found only in the old section are struck through. Words found only in the new one are highlighted."
          : before.state === "loading" || after.state === "loading"
            ? "Fetching both versions."
            : "The library doesn’t have both texts right now, so the wording can’t be compared."}
      </p>
      <div className="wordings">
        <Wording section={mapping.legacy} text={before} runs={diff?.before ?? null} old />
        <Wording section={mapping.current} text={after} runs={diff?.after ?? null} old={false} />
      </div>
      {diff !== null && (
        <p className="comparison-note">
          A struck-out part may have moved to a neighbouring section rather than been removed.
          Check the official Act before you quote it.
        </p>
      )}
      <button type="button" className="btn btn--red" onClick={() => onResearch(mapping)}>
        <MessageSquareText size={18} aria-hidden="true" />
        Ask what changed
      </button>
    </div>
  );
}

const PAGE_SIZE = 60;

export function ConvertView({ mappings, selectedKey, onSelect, loadSection, onResearch }: ConvertViewProps) {
  const [query, setQuery] = useState("");
  const [pair, setPair] = useState<ActPair | "all">("all");
  const [limit, setLimit] = useState(PAGE_SIZE);
  const detailRef = useRef<HTMLDivElement | null>(null);

  const shown = searchMappings(mappings, query).filter((m) => pair === "all" || m.pair === pair);
  const dropped = searchDropped(query).filter((d) => pair === "all" || d.pair === pair);
  const selected = mappings.find((m) => m.key === selectedKey) ?? mappings[0];

  const handleSelect = (key: string) => {
    onSelect(key);
    if (window.matchMedia("(max-width: 899px)").matches) {
      requestAnimationFrame(() => detailRef.current?.scrollIntoView({ block: "start" }));
    }
  };

  return (
    <main className="page convert">
      <header className="page-head">
        <h1>Old section to new section</h1>
        <p>
          On 1 July 2024 three new codes replaced the IPC, the CrPC and the Evidence Act. Look up{" "}
          {mappings.length.toLocaleString("en-IN")} sections by either number, or by subject.
        </p>
      </header>

      <div className="convert-grid">
        <div className="convert-list">
          <label className="field">
            <Search size={18} aria-hidden="true" />
            <input
              id="convert-search"
              type="search"
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setLimit(PAGE_SIZE);
              }}
              placeholder="482, dowry, bail…"
              aria-label="Find a section by number or topic"
              autoComplete="off"
            />
          </label>
          <div className="chips" role="group" aria-label="Filter by code">
            {(["all", "ipc_bns", "crpc_bnss", "iea_bsa"] as const).map((id) => (
              <button key={id} type="button" className="chip" aria-pressed={pair === id} onClick={() => {
                  setPair(id);
                  setLimit(PAGE_SIZE);
                }}
              >
                {id === "all" ? "All" : PAIR_LABELS[id]}
              </button>
            ))}
          </div>
          <div className="rows">
            {dropped.map((d) => (
              <p key={d.key} className="empty-note">
                <strong>{d.key}</strong> ({d.topic}) was not carried into the {SUCCESSOR[d.pair]}.
              </p>
            ))}
            {shown.slice(0, limit).map((m) => (
              <button
                key={m.key}
                type="button"
                aria-current={m.key === selected?.key || undefined}
                onClick={() => handleSelect(m.key)}
              >
                <s>
                  {m.legacy.act} {m.legacy.section}
                </s>
                <b>
                  {m.current.act} {m.current.section}
                </b>
                <span>{m.topic}</span>
              </button>
            ))}
            {shown.length === 0 && dropped.length === 0 && (
              <p className="empty-note">No section matches. Try another number, or ask about it.</p>
            )}
          </div>
          {shown.length > limit && (
            <button type="button" className="btn" onClick={() => setLimit(limit + PAGE_SIZE)}>
              Show more ({shown.length - limit} left)
            </button>
          )}
        </div>

        <div ref={detailRef} className="convert-detail">
          {selected !== undefined && (
            <Comparison key={selected.key} mapping={selected} loadSection={loadSection} onResearch={onResearch} />
          )}
        </div>
      </div>
    </main>
  );
}
