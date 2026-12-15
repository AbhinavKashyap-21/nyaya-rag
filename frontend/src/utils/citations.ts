const ACT_DISPLAY_MAP: Readonly<Record<string, string>> = {
  CRPC: "CrPC",
};

/**
 * Formats a raw Nyaya-RAG chunk ID (with or without outer brackets) into a clean,
 * readable Indian legal citation for inline pills and Authority card headers.
 *
 * Examples:
 * - `[BNSS_2023_SEC_35_SUB_1]` -> `BNSS s. 35(1)`
 * - `IPC_1860_SEC_420_REPEALED` -> `IPC s. 420 (Repealed)`
 * - `2020_INSC_453_PARA_73` -> `2020 INSC 453, ¶ 73`
 */
export function formatShortCitation(rawId: string): string {
  const clean = rawId.trim().replace(/^\[+|\]+$/g, "").toUpperCase();
  if (!clean) return rawId;

  // 1. Neutral-citation judgment pattern: 2020_INSC_453_PARA_73 or 2020_INSC_453_HEADER_META
  const judgmentMatch =
    /^(\d{4})_([A-Z]+)_(\d+)(?:_(HEADER_META|PARA_([A-Z0-9]+)))?(?:_V\d+)?$/.exec(clean);
  if (judgmentMatch !== null) {
    const year = judgmentMatch[1] ?? "";
    const court = judgmentMatch[2] ?? "INSC";
    const num = judgmentMatch[3] ?? "";
    const paraNum = judgmentMatch[5];
    const base = `${year} ${court} ${num}`.trim();
    return paraNum !== undefined ? `${base}, ¶ ${paraNum}` : base;
  }

  // 2. Statute section/subsection pattern:
  //    e.g. BNSS_2023_SEC_35_SUB_1, IPC_1860_SEC_420_REPEALED,
  //    IPC_1860_SEC_120B_SUB_2_REPEALED_EXPLANATION_1
  const statuteMatch =
    /^([A-Z]+)_(\d{4})_SEC_([A-Z0-9]+)(?:_SUB_([A-Z0-9]+))?(?:_(REPEALED|ACTIVE|AMENDED))?(?:_(PROVISO|EXPLANATION)_([A-Z0-9]+))?(?:_(REPEALED|ACTIVE|AMENDED))?(?:_V\d+)?$/.exec(
      clean,
    );
  if (statuteMatch !== null) {
    const actRaw = statuteMatch[1] ?? "STATUTE";
    const act = ACT_DISPLAY_MAP[actRaw] ?? actRaw;
    const sec = statuteMatch[3] ?? "";
    const sub = statuteMatch[4];
    const status1 = statuteMatch[5];
    const childKind = statuteMatch[6];
    const childNum = statuteMatch[7];
    const status2 = statuteMatch[8];

    const secPart = sub !== undefined && sub !== "PRE" ? `s. ${sec}(${sub})` : `s. ${sec}`;
    const childPart =
      childKind === "PROVISO"
        ? ` Proviso ${childNum ?? ""}`.trimEnd()
        : childKind === "EXPLANATION"
          ? ` Expl. ${childNum ?? ""}`.trimEnd()
          : "";
    const isRepealed = status1 === "REPEALED" || status2 === "REPEALED";
    const isAmended = status1 === "AMENDED" || status2 === "AMENDED";
    const statusPart = isRepealed ? " (Repealed)" : isAmended ? " (Amended)" : "";

    return `${act} ${secPart}${childPart}${statusPart}`;
  }

  // 3. Schedule pattern: e.g. BSA_2023_SCHEDULE_PART_A
  const scheduleMatch = /^([A-Z]+)_(\d{4})_SCHEDULE(?:_([A-Z0-9_]+))?$/.exec(clean);
  if (scheduleMatch !== null) {
    const actRaw = scheduleMatch[1] ?? "";
    const act = ACT_DISPLAY_MAP[actRaw] ?? actRaw;
    const year = scheduleMatch[2] ?? "";
    const tail = (scheduleMatch[3] ?? "").replace(/_/g, " ");
    return `${act} ${year} Schedule${tail ? ` ${tail}` : ""}`.trim();
  }

  // 4. Graceful fallback
  return clean.replace(/_/g, " ");
}
