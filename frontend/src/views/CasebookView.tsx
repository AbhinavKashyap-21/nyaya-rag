import { Check, Copy, Download, Trash2 } from "lucide-react";

import { useCopy } from "../hooks/useCopy";
import {
  CASEBOOK_GROUPS,
  type CasebookItem,
  casebookToMarkdown,
  downloadText,
  groupOf,
} from "../lib/casebook";

interface CasebookViewProps {
  items: readonly CasebookItem[];
  onNoteChange: (chunkId: string, note: string) => void;
  onRemove: (chunkId: string) => void;
  onAskAbout: (item: CasebookItem) => void;
}

export function CasebookView({ items, onNoteChange, onRemove, onAskAbout }: CasebookViewProps) {
  const [copied, copy] = useCopy();

  return (
    <main className="page casebook">
      <header className="page-head">
        <h1>Casebook</h1>
        <p>
          {items.length > 0
            ? "Your saved authorities and notes, kept in this browser. Export them as a table of authorities."
            : "Save a source from any answer and it lands here, with room for your notes."}
        </p>
        {items.length > 0 && (
          <div className="btn-row">
            <button type="button" className="btn btn--red" onClick={() => copy("all", casebookToMarkdown(items))}>
              {copied === "all" ? <Check size={18} aria-hidden="true" /> : <Copy size={18} aria-hidden="true" />}
              {copied === "all" ? "Copied" : "Copy table"}
            </button>
            <button
              type="button"
              className="btn btn--line"
              onClick={() => downloadText("table-of-authorities.md", casebookToMarkdown(items))}
            >
              <Download size={18} aria-hidden="true" />
              Download
            </button>
          </div>
        )}
      </header>

      {items.length === 0 && (
        <div className="casebook-empty">
          <div className="file" aria-hidden="true">
            <i />
          </div>
          <a className="btn btn--red" href="#ask">
            Ask a question
          </a>
        </div>
      )}

      {CASEBOOK_GROUPS.map((group) => {
        const rows = items.filter((item) => groupOf(item) === group.id);
        if (rows.length === 0) return null;
        return (
          <section key={group.id} className="casebook-group">
            <h2>{group.title}</h2>
            {rows.map((item) => (
              <article key={item.chunkId} className="case">
                <div>
                  <h3>{item.citation}</h3>
                  {item.heading.length > 0 && !item.citation.includes(item.heading) && <p>{item.heading}</p>}
                  {item.excerpt.length > 0 && (
                    <details>
                      <summary>Read the text</summary>
                      <blockquote>{item.excerpt}</blockquote>
                    </details>
                  )}
                </div>
                <textarea
                  id={`note-${item.chunkId}`}
                  value={item.note}
                  onChange={(e) => onNoteChange(item.chunkId, e.target.value)}
                  placeholder="Why does this matter to your argument?"
                  aria-label={`Note on ${item.citation}`}
                  rows={3}
                />
                <div className="case-tools">
                  <button type="button" className="tool" onClick={() => copy(item.chunkId, item.citation)}>
                    {copied === item.chunkId ? <Check size={16} aria-hidden="true" /> : <Copy size={16} aria-hidden="true" />}
                    {copied === item.chunkId ? "Copied" : "Cite"}
                  </button>
                  <button type="button" className="tool" onClick={() => onAskAbout(item)}>
                    Ask about this
                  </button>
                  <button type="button" className="tool" onClick={() => onRemove(item.chunkId)}>
                    <Trash2 size={16} aria-hidden="true" />
                    Remove
                  </button>
                </div>
              </article>
            ))}
          </section>
        );
      })}
    </main>
  );
}
