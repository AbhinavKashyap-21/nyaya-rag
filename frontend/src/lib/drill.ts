import type { SectionMapping, SectionRef } from "./crosswalk";

export interface DrillQuestion {
  mapping: SectionMapping;
  /** `forward` asks old to new; `reverse` asks new to old. */
  direction: "forward" | "reverse";
  prompt: SectionRef;
  answer: string;
  options: string[];
}

export const refLabel = (ref: SectionRef): string => `${ref.act} ${ref.section}`;

function shuffle<T>(items: readonly T[]): T[] {
  const out = [...items];
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    const a = out[i] as T;
    out[i] = out[j] as T;
    out[j] = a;
  }
  return out;
}

export function buildRound(
  mappings: readonly SectionMapping[],
  length: number,
  only?: readonly string[],
): DrillQuestion[] {
  const known = mappings.filter((m) => m.common);
  const pool = only !== undefined ? known.filter((m) => only.includes(m.key)) : known;
  return shuffle(pool)
    .slice(0, length)
    .map((mapping) => {
      const direction = Math.random() < 0.7 ? "forward" : "reverse";
      const side = direction === "forward" ? "current" : "legacy";
      const answer = refLabel(mapping[side]);
      const act = mapping[side].act;
      const siblings = known
        .filter((m) => m[side].act === act)
        .map((m) => refLabel(m[side]))
        .filter((label) => label !== answer);
      const wrong = shuffle([...new Set(siblings)]).slice(0, 3);
      return {
        mapping,
        direction,
        prompt: direction === "forward" ? mapping.legacy : mapping.current,
        answer,
        options: shuffle([answer, ...wrong]),
      };
    });
}
