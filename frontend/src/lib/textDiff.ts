export interface DiffRun {
  text: string;
  changed: boolean;
}

export interface TextDiff {
  before: DiffRun[];
  after: DiffRun[];
}

/** Splits the ingestion context header `[Act: … | Status: …]` from the statute's own words. */
export function splitChunkText(raw: string): { header: string | null; body: string } {
  const m = /^\[(Act:[^\]]*|Case:[^\]]*|Citation:[^\]]*)\]\s*/.exec(raw);
  if (m === null) return { header: null, body: raw.trim() };
  return { header: m[1] ?? null, body: raw.slice(m[0].length).trim() };
}

/** Ignores case, punctuation and amendment footnote markers such as `1[`. */
const wordKey = (word: string): string =>
  word
    .toLowerCase()
    .replace(/^\d+\[/, "")
    .replace(/[^a-z0-9]/g, "");

function toRuns(words: readonly string[], kept: readonly boolean[]): DiffRun[] {
  const runs: DiffRun[] = [];
  words.forEach((word, i) => {
    const changed = kept[i] !== true;
    const last = runs.at(-1);
    if (last !== undefined && last.changed === changed) last.text += ` ${word}`;
    else runs.push({ text: word, changed });
  });
  return runs;
}

/** Word-level longest-common-subsequence diff. */
export function diffWords(before: string, after: string): TextDiff {
  const a = before.split(/\s+/).filter(Boolean);
  const b = after.split(/\s+/).filter(Boolean);
  const ka = a.map(wordKey);
  const kb = b.map(wordKey);
  const width = b.length + 1;
  const table = new Uint16Array((a.length + 1) * width);
  const at = (i: number, j: number): number => table[i * width + j] ?? 0;

  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      table[i * width + j] =
        ka[i] === kb[j] ? at(i + 1, j + 1) + 1 : Math.max(at(i + 1, j), at(i, j + 1));
    }
  }

  const keptA = new Array<boolean>(a.length).fill(false);
  const keptB = new Array<boolean>(b.length).fill(false);
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (ka[i] === kb[j]) {
      keptA[i++] = true;
      keptB[j++] = true;
    } else if (at(i + 1, j) >= at(i, j + 1)) i++;
    else j++;
  }

  return { before: toRuns(a, keptA), after: toRuns(b, keptB) };
}
