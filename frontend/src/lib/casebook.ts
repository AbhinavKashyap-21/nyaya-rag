import type { ChunkDetailResponse } from "../types/api";
import { formatPinpointCitation, parseChunkId } from "./chunkParser";
import { splitChunkText } from "./textDiff";

export interface CasebookItem {
  chunkId: string;
  citation: string;
  heading: string;
  kind: "statute" | "judgment" | "unknown";
  repealed: boolean;
  excerpt: string;
  note: string;
  savedAt: string;
}

export function isCasebook(value: unknown): value is CasebookItem[] {
  return (
    Array.isArray(value) &&
    value.every(
      (item: unknown) =>
        typeof item === "object" &&
        item !== null &&
        typeof (item as CasebookItem).chunkId === "string" &&
        typeof (item as CasebookItem).citation === "string" &&
        typeof (item as CasebookItem).note === "string" &&
        typeof (item as CasebookItem).excerpt === "string",
    )
  );
}

export function toCasebookItem(chunkId: string, detail?: ChunkDetailResponse): CasebookItem {
  const meta = parseChunkId(chunkId);
  return {
    chunkId,
    citation: formatPinpointCitation(meta, detail),
    heading: detail?.parent_heading ?? "",
    kind: meta.kind,
    repealed: (detail?.status.toLowerCase() ?? meta.statusHint) === "repealed",
    excerpt: detail !== undefined ? splitChunkText(detail.text).body : "",
    note: "",
    savedAt: new Date().toISOString(),
  };
}

export const CASEBOOK_GROUPS = [
  { id: "active", title: "Statutes in force" },
  { id: "judgment", title: "Judgments" },
  { id: "repealed", title: "Repealed law" },
] as const;

export function groupOf(item: CasebookItem): (typeof CASEBOOK_GROUPS)[number]["id"] {
  if (item.kind === "judgment") return "judgment";
  return item.repealed ? "repealed" : "active";
}

/** A numbered table of authorities, ready to paste into a memorial or brief. */
export function casebookToMarkdown(items: readonly CasebookItem[]): string {
  const lines = ["# Table of authorities", ""];
  for (const group of CASEBOOK_GROUPS) {
    const rows = items.filter((item) => groupOf(item) === group.id);
    if (rows.length === 0) continue;
    lines.push(`## ${group.title}`, "");
    rows.forEach((item, i) => {
      lines.push(`${i + 1}. **${item.citation}**${item.heading ? ` (${item.heading})` : ""}`);
      if (item.note.trim()) lines.push(`   - Note: ${item.note.trim()}`);
    });
    lines.push("");
  }
  return lines.join("\n");
}

export function downloadText(filename: string, text: string): void {
  const url = URL.createObjectURL(new Blob([text], { type: "text/markdown;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
