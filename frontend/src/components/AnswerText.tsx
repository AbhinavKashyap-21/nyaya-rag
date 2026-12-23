import { Fragment, type ReactNode } from "react";

import { parseAnswerSegments } from "../lib/chunkParser";
import { formatShortCitation } from "../utils/citations";

interface AnswerTextProps {
  text: string;
  citedIds: ReadonlySet<string>;
  selectedChunkId: string | null;
  onSelectChunk: (chunkId: string) => void;
}

type Block =
  | { type: "heading"; text: string }
  | { type: "list"; ordered: boolean; items: string[] }
  | { type: "paragraph"; text: string };

/** Parses the small Markdown subset the model is prompted to write. */
export function parseBlocks(text: string): Block[] {
  const blocks: Block[] = [];
  let joinable = false;
  for (const rawLine of text.split("\n")) {
    const line = rawLine.trim();
    if (line.length === 0) {
      joinable = false;
      continue;
    }
    const heading = /^#{1,6}\s+(.*)$/.exec(line);
    const item = /^(?:([-*•])|\d+[.)])\s+(.*)$/.exec(line);
    const last = blocks.at(-1);

    if (heading !== null) {
      blocks.push({ type: "heading", text: (heading[1] ?? "").replace(/\*\*/g, "") });
      joinable = false;
    } else if (item !== null) {
      const ordered = item[1] === undefined;
      const content = item[2] ?? "";
      if (last?.type === "list" && last.ordered === ordered) last.items.push(content);
      else blocks.push({ type: "list", ordered, items: [content] });
      joinable = false;
    } else if (joinable && last?.type === "paragraph") {
      last.text += `\n${line}`;
    } else {
      blocks.push({ type: "paragraph", text: line });
      joinable = true;
    }
  }
  return blocks;
}

function renderEmphasis(text: string): ReactNode[] {
  return text.split(/(\*\*[^*]+\*\*|\*[^*\s][^*]*\*)/g).map((part, i) => {
    if (/^\*\*[^*]+\*\*$/.test(part)) return <strong key={i}>{part.slice(2, -2)}</strong>;
    if (/^\*[^*]+\*$/.test(part)) return <em key={i}>{part.slice(1, -1)}</em>;
    return <Fragment key={i}>{part}</Fragment>;
  });
}

export function AnswerText({ text, citedIds, selectedChunkId, onSelectChunk }: AnswerTextProps) {
  const inline = (content: string): ReactNode[] =>
    parseAnswerSegments(content).map((segment, i) => {
      if (segment.type === "text") {
        return <Fragment key={i}>{renderEmphasis(segment.content)}</Fragment>;
      }
      const verified = citedIds.has(segment.chunkId);
      return (
        <button
          key={i}
          type="button"
          className={`cite ${verified ? "" : "cite--unverified"}`}
          aria-pressed={selectedChunkId === segment.chunkId}
          title={verified ? "Read this source" : "The checker did not confirm this source"}
          onClick={() => onSelectChunk(segment.chunkId)}
        >
          {formatShortCitation(segment.chunkId)}
        </button>
      );
    });

  return (
    <div className="prose">
      {parseBlocks(text).map((block, i) => {
        if (block.type === "heading") return <h3 key={i}>{inline(block.text)}</h3>;
        if (block.type === "paragraph") return <p key={i}>{inline(block.text)}</p>;
        const items = block.items.map((item, j) => <li key={j}>{inline(item)}</li>);
        return block.ordered ? <ol key={i}>{items}</ol> : <ul key={i}>{items}</ul>;
      })}
    </div>
  );
}
