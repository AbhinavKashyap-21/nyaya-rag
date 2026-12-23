import { ArrowRight, BookMarked, History, type LucideIcon, MessageSquareText, Search } from "lucide-react";
import { type KeyboardEvent, useEffect, useRef, useState } from "react";

import type { CasebookItem } from "../lib/casebook";
import { type SectionMapping, searchMappings } from "../lib/crosswalk";
import type { HistoryEntry } from "../types/api";

export interface PaletteAction {
  id: string;
  label: string;
  icon: LucideIcon;
  run: () => void;
}

interface CommandPaletteProps {
  actions: readonly PaletteAction[];
  mappings: readonly SectionMapping[];
  history: readonly HistoryEntry[];
  casebook: readonly CasebookItem[];
  onAsk: (question: string) => void;
  onOpenMapping: (mapping: SectionMapping) => void;
  onOpenEntry: (entry: HistoryEntry) => void;
  onOpenCasebook: () => void;
  onClose: () => void;
}

export function CommandPalette({
  actions,
  mappings,
  history,
  casebook,
  onAsk,
  onOpenMapping,
  onOpenEntry,
  onOpenCasebook,
  onClose,
}: CommandPaletteProps) {
  const [query, setQuery] = useState("");
  const [cursor, setCursor] = useState(0);
  const listRef = useRef<HTMLDivElement | null>(null);
  const q = query.trim().toLowerCase();
  const has = (text: string) => text.toLowerCase().includes(q);

  const items: PaletteAction[] = [
    ...(q.length > 0 ? searchMappings(mappings, q).slice(0, 5) : []).map((m) => ({
      id: `map-${m.key}`,
      label: `${m.legacy.act} ${m.legacy.section} is now ${m.current.act} ${m.current.section}: ${m.topic}`,
      icon: ArrowRight,
      run: () => onOpenMapping(m),
    })),
    ...(q.length >= 3
      ? [{ id: "ask", label: `Ask “${query.trim()}”`, icon: MessageSquareText, run: () => onAsk(query.trim()) }]
      : []),
    ...actions.filter((a) => has(a.label)),
    ...casebook
      .filter((c) => q.length > 0 && has(`${c.citation} ${c.heading} ${c.note}`))
      .slice(0, 4)
      .map((c) => ({ id: `case-${c.chunkId}`, label: c.citation, icon: BookMarked, run: onOpenCasebook })),
    ...history
      .filter((h) => has(h.question))
      .slice(0, 5)
      .map((h) => ({ id: h.id, label: h.question, icon: History, run: () => onOpenEntry(h) })),
  ];
  const active = Math.min(cursor, Math.max(0, items.length - 1));

  useEffect(() => {
    listRef.current?.children[active]?.scrollIntoView({ block: "nearest" });
  }, [active]);

  const choose = (item: PaletteAction | undefined) => {
    if (item === undefined) return;
    onClose();
    item.run();
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      const delta = e.key === "ArrowDown" ? 1 : -1;
      setCursor((active + delta + items.length) % Math.max(1, items.length));
    } else if (e.key === "Enter" && !e.nativeEvent.isComposing) {
      e.preventDefault();
      choose(items[active]);
    }
  };

  return (
    <>
      <div className="palette-input">
        <Search size={20} aria-hidden="true" />
        <input
          id="palette-search"
          autoFocus
          value={query}
          onChange={(e) => {
            setQuery(e.target.value);
            setCursor(0);
          }}
          onKeyDown={handleKeyDown}
          placeholder="Section number, question or page"
          autoComplete="off"
          role="combobox"
          aria-expanded="true"
          aria-controls="palette-list"
          aria-activedescendant={items.length > 0 ? `palette-${active}` : undefined}
          aria-label="Search"
        />
      </div>
      <div ref={listRef} id="palette-list" className="palette-list" role="listbox" aria-label="Results">
        {items.map((item, i) => (
          <button
            key={item.id}
            id={`palette-${i}`}
            type="button"
            role="option"
            tabIndex={-1}
            aria-selected={i === active}
            onPointerMove={() => setCursor(i)}
            onClick={() => choose(item)}
          >
            <item.icon size={18} aria-hidden="true" />
            <span>{item.label}</span>
          </button>
        ))}
        {items.length === 0 && <p className="empty-note">Keep typing to ask this as a question.</p>}
      </div>
    </>
  );
}
