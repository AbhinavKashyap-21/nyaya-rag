import { ArrowDown } from "lucide-react";
import { useId, useState } from "react";

import { type SectionMapping, type SectionRef, SUCCESSOR, searchDropped, searchMappings } from "../lib/crosswalk";

interface TicketProps {
  mappings: readonly SectionMapping[];
  onCompare: (mapping: SectionMapping) => void;
}

function Side({ refTo, old }: { refTo: SectionRef; old: boolean }) {
  return (
    <div className={`ticket-side ${old ? "ticket-side--old" : "ticket-side--new"}`}>
      <span className="ticket-act">{refTo.act}</span>
      <span className="ticket-num" data-long={refTo.section.length > 4 || undefined}>
        {refTo.section}
      </span>
      <span className="stamp">{old ? "Repealed" : "In force"}</span>
    </div>
  );
}

/** The converter as a stamped slip: type a section number and read off its counterpart. */
export function Ticket({ mappings, onCompare }: TicketProps) {
  const inputId = useId();
  const [query, setQuery] = useState("420");
  const [pick, setPick] = useState(0);

  const matches = query.trim().length > 0 ? searchMappings(mappings, query).slice(0, 4) : [];
  const dropped = searchDropped(query)[0];
  const mapping = matches[Math.min(pick, matches.length - 1)];

  return (
    <section className="ticket" aria-label="Section converter">
      <div className="ticket-form">
        <label htmlFor={inputId}>Type a section you know</label>
        <input
          id={inputId}
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setPick(0);
          }}
          onFocus={(e) => e.target.select()}
          placeholder="420, 498A, bail…"
          autoComplete="off"
          spellCheck={false}
        />
      </div>

      {matches.length > 1 && (
        <div className="ticket-picks" role="group" aria-label="Matching sections">
          {matches.map((m, i) => (
            <button
              key={m.key}
              type="button"
              aria-pressed={m === mapping}
              onClick={() => setPick(i)}
            >
              {m.legacy.act} {m.legacy.section}
            </button>
          ))}
        </div>
      )}

      <div className="ticket-result" aria-live="polite">
        {mapping !== undefined ? (
          <div key={mapping.key} className="ticket-flip">
            <Side refTo={mapping.legacy} old />
            <div className="ticket-tear" aria-hidden="true">
              <ArrowDown size={18} strokeWidth={2.5} />
            </div>
            <Side refTo={mapping.current} old={false} />
            <p className="ticket-topic">
              {mapping.topic}
              {mapping.alsoIn.length > 0 &&
                ` (also ${mapping.alsoIn.map((ref) => `${ref.act} ${ref.section}`).join(", ")})`}
            </p>
            <button type="button" className="btn btn--ink" onClick={() => onCompare(mapping)}>
              Compare the wording
            </button>
          </div>
        ) : (
          <p className="ticket-none">
            {query.trim().length === 0
              ? "Try 302, 65B or anticipatory bail."
              : dropped !== undefined
                ? `${dropped.key} (${dropped.topic}) was not carried into the ${SUCCESSOR[dropped.pair]}.`
                : `No section matches “${query.trim()}”. You can still ask about it.`}
          </p>
        )}
        {mapping !== undefined && dropped !== undefined && (
          <p className="ticket-none">
            {dropped.key} ({dropped.topic}) was not carried into the {SUCCESSOR[dropped.pair]}.
          </p>
        )}
      </div>
    </section>
  );
}
