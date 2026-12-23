import crosswalkData from "./crosswalkData.json";

export type ActPair = "ipc_bns" | "crpc_bnss" | "iea_bsa";

export interface SectionRef {
  /** Short act label, e.g. `IPC` or `BNSS`. */
  act: string;
  /** Section number with subsection, e.g. `318(4)`. */
  section: string;
  /** ID of the section or subsection whose text to show. */
  chunkId: string;
}

export interface SectionMapping {
  key: string;
  pair: ActPair;
  topic: string;
  /** Everyday words people search for, matched but not displayed. */
  keywords: string;
  /** Widely cited: listed first, and the pool the drill draws from. */
  common: boolean;
  legacy: SectionRef;
  current: SectionRef;
  /** Further sections the old one was split into. */
  alsoIn: SectionRef[];
}

/** A repealed section the 2023 codes did not carry forward. */
export interface DroppedSection {
  key: string;
  pair: ActPair;
  topic: string;
  act: string;
  section: string;
}

export const ACT_NAMES: Readonly<Record<string, string>> = {
  IPC: "Indian Penal Code, 1860",
  CrPC: "Code of Criminal Procedure, 1973",
  IEA: "Indian Evidence Act, 1872",
  BNS: "Bharatiya Nyaya Sanhita, 2023",
  BNSS: "Bharatiya Nagarik Suraksha Sanhita, 2023",
  BSA: "Bharatiya Sakshya Adhiniyam, 2023",
};

export const PAIR_LABELS: Readonly<Record<ActPair, string>> = {
  ipc_bns: "IPC to BNS",
  crpc_bnss: "CrPC to BNSS",
  iea_bsa: "Evidence Act to BSA",
};

const PAIR_BY_ACT: Readonly<Record<string, ActPair>> = {
  IPC_1860: "ipc_bns",
  CRPC_1973: "crpc_bnss",
  IEA_1872: "iea_bsa",
};

/** The code that replaced each repealed act. */
export const SUCCESSOR: Readonly<Record<ActPair, string>> = {
  ipc_bns: "BNS",
  crpc_bnss: "BNSS",
  iea_bsa: "BSA",
};

/** Widely cited sections: everyday search words, and a clearer title where the Act's own is terse. */
const COMMON: Readonly<Record<string, readonly [keywords: string, topic?: string]>> = {
  "IPC 34": ["common intention together jointly"],
  "IPC 120B": ["plot agreement", "Punishment for criminal conspiracy"],
  "IPC 149": ["riot mob common object"],
  "IPC 299": ["death killing", "Culpable homicide (definition)"],
  "IPC 300": ["kill killing death", "Murder (definition)"],
  "IPC 302": ["kill killing homicide death"],
  "IPC 304": ["killing death"],
  "IPC 304A": ["accident rash driving medical"],
  "IPC 304B": ["marriage husband"],
  "IPC 306": ["instigate"],
  "IPC 307": ["try kill hurt"],
  "IPC 323": ["injury beating assault"],
  "IPC 324": ["injury knife assault"],
  "IPC 354": ["molestation sexual harassment"],
  "IPC 363": ["abduction child"],
  "IPC 375": ["sexual assault consent", "Definition of rape"],
  "IPC 376": ["sexual assault"],
  "IPC 378": ["steal stealing", "Theft (definition)"],
  "IPC 379": ["steal stealing"],
  "IPC 392": ["steal force"],
  "IPC 406": ["misappropriation entrusted"],
  "IPC 415": ["fraud deceive", "Cheating (definition)"],
  "IPC 420": ["fraud scam deceive"],
  "IPC 498A": [
    "dowry domestic violence harassment wife",
    "Cruelty by husband or his relatives",
  ],
  "IPC 499": ["libel slander reputation", "Defamation (definition)"],
  "IPC 500": ["libel slander reputation"],
  "IPC 506": ["threat threaten"],
  "IPC 509": ["harassment"],
  "CrPC 41": ["police custody", "Arrest without a warrant"],
  "CrPC 41A": ["summons arnesh kumar arrest", "Notice to appear before the police"],
  "CrPC 125": ["divorce alimony wife", "Maintenance of wives, children and parents"],
  "CrPC 144": ["curfew assembly prohibitory", "Urgent orders against nuisance or danger"],
  "CrPC 154": ["complaint police station cognizable zero", "First information report (FIR)"],
  "CrPC 156": ["156(3) magistrate order", "Police power to investigate a cognizable case"],
  "CrPC 161": ["statement questioning"],
  "CrPC 164": ["magistrate recording", "Confessions and statements to a magistrate"],
  "CrPC 167": ["default bail remand custody", "Remand when investigation passes 24 hours"],
  "CrPC 173": ["chargesheet charge sheet final report", "Police report after investigation"],
  "CrPC 197": ["sanction government"],
  "CrPC 200": ["private complaint magistrate"],
  "CrPC 313": ["statement"],
  "CrPC 320": ["settle settlement compromise"],
  "CrPC 437": ["magistrate", "Bail in non-bailable offences"],
  "CrPC 438": ["pre-arrest", "Anticipatory bail"],
  "CrPC 439": ["regular", "Bail powers of the High Court and Sessions Court"],
  "CrPC 482": ["quash quashing fir", "Inherent powers of the High Court"],
  "IEA 25": ["police", "Confession to a police officer"],
  "IEA 27": ["discovery recovery police", "Discovery from information given by the accused"],
  "IEA 32": ["dying declaration death"],
  "IEA 45": ["forensic handwriting"],
  "IEA 65B": ["certificate whatsapp cctv digital evidence"],
  "IEA 101": ["prove"],
  "IEA 114": ["presumption"],
  "IEA 137": ["cross-examination re-examination witness", "Examination-in-chief and cross-examination"],
};

const actLabel = (code: string): string => {
  const act = code.split("_")[0] ?? code;
  return act === "CRPC" ? "CrPC" : act;
};

function sectionRef(code: string, section: string, repealed: boolean): SectionRef {
  const [base = "", sub] = section.replace(")", "").split("(");
  const id = `${code}_SEC_${base.replace("-", "")}${sub !== undefined ? `_SUB_${sub}` : ""}`;
  return { act: actLabel(code), section, chunkId: repealed ? `${id}_REPEALED` : id };
}

function buildTables(rows: readonly (readonly (string | null)[])[]): {
  mappings: SectionMapping[];
  dropped: DroppedSection[];
} {
  const mappings = new Map<string, SectionMapping>();
  const dropped: DroppedSection[] = [];
  for (const [legacyAct, legacySection, title, currentAct, currentSection] of rows) {
    if (!legacyAct || !legacySection || !currentAct) continue;
    const pair = PAIR_BY_ACT[legacyAct];
    if (pair === undefined) continue;
    const base = legacySection.replace(/\(.*$/, "");
    const act = actLabel(legacyAct);
    const key = `${act} ${base}`;
    if (!currentSection) {
      dropped.push({ key, pair, topic: title ?? key, act, section: base });
      continue;
    }
    const current = sectionRef(currentAct, currentSection, false);
    const existing = mappings.get(key);
    if (existing !== undefined) {
      const known = [existing.current, ...existing.alsoIn].map((ref) => ref.section);
      if (!known.includes(current.section)) existing.alsoIn.push(current);
      continue;
    }
    const common = COMMON[key];
    mappings.set(key, {
      key,
      pair,
      topic: common?.[1] ?? title ?? key,
      keywords: common?.[0] ?? "",
      common: common !== undefined,
      legacy: sectionRef(legacyAct, base, true),
      current,
      alsoIn: [],
    });
  }
  const all = [...mappings.values()];
  return { mappings: [...all.filter((m) => m.common), ...all.filter((m) => !m.common)], dropped };
}

/**
 * Every section in the comparison tables printed with the 2023 codes. The JSON is written by
 * backend/app/ingestion/build_crosswalk.py, and bundled so conversion works while the API sleeps.
 */
export const { mappings: MAPPINGS, dropped: DROPPED_SECTIONS } = buildTables(crosswalkData);

/** `41 (1)` to `41(1)`; the brackets stay, so it isn't mistaken for section 411. */
const compact = (s: string): string => s.toLowerCase().replace(/[^a-z0-9()]/g, "");

interface ParsedQuery {
  act: string | null;
  rest: string;
}

function parseQuery(rawQuery: string): ParsedQuery {
  const query = rawQuery
    .trim()
    .toLowerCase()
    .replace(/\b(sections?|secs?|s|u\/s|of|the)\b\.?/g, " ")
    .trim();
  const act = /\b(ipc|crpc|iea|bnss|bns|bsa)\b/.exec(query)?.[1] ?? null;
  return { act, rest: query.replace(/\b(ipc|crpc|iea|bnss|bns|bsa)\b/g, " ").trim() };
}

const hasEveryWord = (haystack: string, words: string): boolean =>
  words.split(/\s+/).every((word) => haystack.toLowerCase().includes(word));

/** Matches a section number in either direction, an act name, or a topic word. */
export function searchMappings(
  mappings: readonly SectionMapping[],
  rawQuery: string,
): SectionMapping[] {
  const { act, rest } = parseQuery(rawQuery);
  if (act === null && rest.length === 0) return [...mappings];
  const sideMatchesAct = (ref: SectionRef) => act === null || ref.act.toLowerCase() === act;

  if (/^\d/.test(rest)) {
    const wanted = compact(rest);
    const wantedBase = compact(rest.replace(/\(.*$/, ""));
    const scored: { mapping: SectionMapping; score: number }[] = [];
    for (const mapping of mappings) {
      let score = 0;
      for (const ref of [mapping.legacy, mapping.current, ...mapping.alsoIn]) {
        if (!sideMatchesAct(ref)) continue;
        const full = compact(ref.section);
        const base = compact(ref.section.replace(/\(.*$/, ""));
        if (full === wanted) score = Math.max(score, 4);
        else if (base === wanted) score = Math.max(score, 3);
        // "41(1)" when only section 41 as a whole is mapped
        else if (full === wantedBase) score = Math.max(score, 3);
        else if (full.startsWith(wanted)) score = Math.max(score, 1);
      }
      if (score > 0) scored.push({ mapping, score });
    }
    const best = Math.max(0, ...scored.map((s) => s.score));
    const cutoff = Math.min(best, 3);
    return scored
      .filter((s) => s.score >= cutoff)
      .sort(
        (a, b) => Number(b.mapping.common) - Number(a.mapping.common) || b.score - a.score,
      )
      .map((s) => s.mapping);
  }

  return mappings.filter(
    (m) =>
      (sideMatchesAct(m.legacy) || sideMatchesAct(m.current)) &&
      hasEveryWord(`${m.topic} ${m.keywords}`, rest),
  );
}

/** Repealed sections with no successor that match a number or topic, e.g. IPC 497. */
export function searchDropped(rawQuery: string): DroppedSection[] {
  const { act, rest } = parseQuery(rawQuery);
  if (rest.length < 2) return [];
  return DROPPED_SECTIONS.filter(
    (d) =>
      (act === null || d.act.toLowerCase() === act) &&
      (/^\d/.test(rest) ? compact(d.section) === compact(rest) : hasEveryWord(d.topic, rest)),
  );
}

export function transitionQuestion(mapping: SectionMapping): string {
  const { legacy, current } = mapping;
  return `What replaced Section ${legacy.section} ${legacy.act} under current law (Section ${current.section} ${current.act}), and what are the key statutory requirements?`;
}
