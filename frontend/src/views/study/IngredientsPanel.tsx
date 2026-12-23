import { BookOpenText, Search } from "lucide-react";
import { useRef, useState } from "react";

import { useMediaQuery } from "../../hooks/useMediaQuery";
import { useStoredState } from "../../hooks/useStoredState";
import { LOOKALIKES, OFFENCES, OFFENCE_GROUPS, type Offence, offenceById } from "../../study/offences";
import type { OpenSource } from "./StudyView";

const isString = (value: unknown): value is string => typeof value === "string";

export function IngredientsPanel({ onOpenSource }: { onOpenSource: OpenSource }) {
  const [selected, setSelected] = useStoredState("nyaya-offence", "theft", isString);
  const [search, setSearch] = useState("");
  const detailRef = useRef<HTMLDivElement | null>(null);
  const isNarrow = useMediaQuery("(max-width: 899px)");
  const offence = offenceById(selected) ?? (OFFENCES[0] as Offence);

  const words = search.toLowerCase().split(/\s+/).filter(Boolean);
  const matches = (o: Offence) =>
    words.every((w) => `${o.name} ${o.section} ${o.was}`.toLowerCase().includes(w));
  const groups = OFFENCE_GROUPS.map((g) => ({ ...g, offences: g.offences.filter(matches) })).filter(
    (g) => g.offences.length > 0,
  );

  const open = (id: string) => {
    setSelected(id);
    if (isNarrow) window.setTimeout(() => detailRef.current?.scrollIntoView({ block: "start" }), 0);
  };

  return (
    <>
      <header className="page-head">
        <h1>What must be proved</h1>
        <p>Tick the ingredients your facts support, then see how close the offence is to its lookalike.</p>
      </header>
      <div className="convert-grid">
        <section className="offence-list" aria-label="Offences">
          <label className="field">
            <Search size={20} aria-hidden="true" />
            <input
              type="search"
              value={search}
              placeholder="Theft, 303 or IPC 378"
              aria-label="Find an offence"
              onChange={(e) => setSearch(e.target.value)}
            />
          </label>
          {groups.length === 0 && <p className="study-note">No checklist for that yet. Try Ask instead.</p>}
          {groups.map((group) => (
            <div key={group.title}>
              <h2>{group.title}</h2>
              {group.offences.map((o) => (
                <button
                  key={o.id}
                  type="button"
                  aria-current={o.id === offence.id ? "true" : undefined}
                  onClick={() => open(o.id)}
                >
                  <span>{o.name}</span>
                  <b>{o.section.replace("BNS ", "")}</b>
                </button>
              ))}
            </div>
          ))}
        </section>
        <div ref={detailRef} className="offence-detail">
          <OffenceDetail key={offence.id} offence={offence} onOpen={open} onOpenSource={onOpenSource} />
        </div>
      </div>
    </>
  );
}

interface DetailProps {
  offence: Offence;
  onOpen: (id: string) => void;
  onOpenSource: OpenSource;
}

function OffenceDetail({ offence, onOpen, onOpenSource }: DetailProps) {
  const [ticked, setTicked] = useState<ReadonlySet<number>>(new Set());
  const pairs = LOOKALIKES.filter((l) => l.pair.includes(offence.id));
  const [pairIndex, setPairIndex] = useState(0);
  const pair = pairs[pairIndex];
  const total = offence.ingredients.length;
  const alternatives = offence.ingredients.some((text) => /^(If|Either|Or|On)\b/.test(text));

  const toggle = (i: number) =>
    setTicked((prev) => {
      const next = new Set(prev);
      if (!next.delete(i)) next.add(i);
      return next;
    });

  return (
    <article>
      <header className="offence-head">
        <h2>{offence.name}</h2>
        <p>
          <b>{offence.section}</b>
          <span>{offence.was}</span>
        </p>
      </header>
      <ul className="checklist">
        {offence.ingredients.map((text, i) => (
          <li key={text}>
            <label>
              <input type="checkbox" checked={ticked.has(i)} onChange={() => toggle(i)} />
              <span>{text}</span>
            </label>
          </li>
        ))}
      </ul>
      <p className="checklist-sum" aria-live="polite">
        {ticked.size === total
          ? "Every ingredient is covered."
          : `${ticked.size} of ${total} covered.${ticked.size > 0 && !alternatives ? " One missing ingredient defeats the charge." : ""}`}
        {alternatives && ticked.size < total && " Some lines are alternatives, so you need only the route that fits."}
      </p>
      {offence.watch !== undefined && <p className="watch">{offence.watch}</p>}
      <p className="offence-punish">
        <b>Punishment</b> {offence.punishment}
      </p>
      <button type="button" className="btn btn--line" onClick={() => onOpenSource(offence.source)}>
        <BookOpenText size={18} aria-hidden="true" />
        Read the section
      </button>

      {pair !== undefined && (
        <section className="lookalike">
          <h3>Easily confused with</h3>
          <div className="chips">
            {pairs.map((l, i) => (
              <button
                key={l.pair.join("-")}
                type="button"
                className="chip"
                aria-pressed={i === pairIndex}
                onClick={() => setPairIndex(i)}
              >
                {offenceById(l.pair[0] === offence.id ? l.pair[1] : l.pair[0])?.name}
              </button>
            ))}
          </div>
          <table>
            <thead>
              <tr>
                <td />
                {pair.pair.map((id) => (
                  <th key={id} scope="col">
                    {id === offence.id ? (
                      offence.name
                    ) : (
                      <button type="button" onClick={() => onOpen(id)}>
                        {offenceById(id)?.name}
                      </button>
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {pair.rows.map(([label, first, second]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td>{first}</td>
                  <td>{second}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="lookalike-test">{pair.test}</p>
        </section>
      )}
    </article>
  );
}
