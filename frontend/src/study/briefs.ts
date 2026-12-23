/** Case briefs written from the judgments in the library. Every statement names its paragraph. */

export type BriefPart = "facts" | "issue" | "ruling" | "reasoning";

export const BRIEF_PARTS: readonly { id: BriefPart; title: string; hint: string }[] = [
  { id: "facts", title: "Facts", hint: "Who did what, and how the case got here" },
  { id: "issue", title: "Issue", hint: "The question the court had to answer" },
  { id: "ruling", title: "Ruling", hint: "What the court decided and ordered" },
  { id: "reasoning", title: "Reasoning", hint: "Why, step by step" },
];

export interface BriefPoint {
  text: string;
  paras: readonly number[];
}

export interface PreparedBrief {
  key: string;
  /** Library IDs for paragraphs whose number is also used by a list or headnote. */
  ids?: Readonly<Record<number, string>>;
  citation: string;
  title: string;
  oneLine: string;
  parts: Record<BriefPart, readonly BriefPoint[]>;
  today: string;
}

export const PREPARED_BRIEFS: readonly PreparedBrief[] = [
  {
    key: "2020_INSC_453",
    ids: { 7: "2020_INSC_453_PARA_7_V2" },
    citation: "2020 INSC 453",
    title: "Arjun Panditrao Khotkar v. Kailash Kushanrao Gorantyal",
    oneLine: "A copy of an electronic record needs a certificate, unless the original device is produced.",
    parts: {
      facts: [
        { text: "In an election dispute, the High Court ordered video recordings made on the nomination days to be produced. The Election Commission sent them on CDs and VCDs.", paras: [5] },
        { text: "The point in dispute was whether the winning candidate’s forms came in after 3 p.m. on the last day. The High Court found that they did.", paras: [7] },
        { text: "No official gave the written certificate that section 65B(4) of the Evidence Act required.", paras: [8] },
        { text: "Two earlier Supreme Court decisions, Anvar and Shafhi Mohammad, pulled in different directions, so the question went to three judges.", paras: [2] },
      ],
      issue: [
        { text: "Is a section 65B(4) certificate always needed before a copy of an electronic record is admitted?", paras: [2] },
        { text: "What happens when the person who should give it refuses?", paras: [45] },
      ],
      ruling: [
        { text: "The certificate is a condition precedent to admissibility. Oral evidence cannot replace it.", paras: [59] },
        { text: "It is not needed if the original device is itself produced, for example by its owner in the witness box.", paras: [32, 72] },
        { text: "Anvar is confirmed as clarified. Shafhi Mohammad is overruled.", paras: [72] },
        { text: "The appeals were dismissed with costs.", paras: [73] },
      ],
      reasoning: [
        { text: "Shafhi Mohammad assumed that a party without the device cannot get a certificate. That is wrong, because a judge can be asked to order one.", paras: [43] },
        { text: "The law does not demand the impossible. A party who did everything possible to get a certificate from someone outside their control is excused.", paras: [45, 49] },
        { text: "Section 65B does not say when the certificate must be filed. While the trial is still being heard, the judge can direct it at any stage.", paras: [50, 57] },
        { text: "Phone companies and internet providers were told to preserve records seized during an investigation, so that they can be certified later.", paras: [62] },
      ],
    },
    today: "The Evidence Act was repealed on 1 July 2024. Section 63 of the BSA now governs electronic records and has its own certificate rule in 63(4). Cite Khotkar for how the old section 65B was read, and read section 63 beside it.",
  },
  {
    key: "2026_INSC_668",
    citation: "2026 INSC 668",
    title: "Pooja Ramesh Singh v. Jammu and Kashmir Bank Ltd.",
    oneLine: "A decision that rests on fake AI-generated precedents is no decision at all.",
    parts: {
      facts: [
        { text: "Pooja Ramesh Singh was a suspended director of Essel Infraprojects, which had guaranteed another company’s bank loans.", paras: [10] },
        { text: "The borrower defaulted and the bank began insolvency proceedings against the guarantor.", paras: [10, 11] },
        { text: "The NCLT admitted the application on 28 August 2024 and the NCLAT dismissed the appeal on 11 September 2025.", paras: [12, 13] },
        { text: "Before the Supreme Court it was undisputed that judgments the NCLT relied on did not exist, or had invented paragraphs attributed to real citations.", paras: [14, 15] },
        { text: "The bank said its counsel had not cited them. The tribunal had found them through its own research.", paras: [16] },
      ],
      issue: [
        { text: "Can a decision stand if it relies on fake or hallucinated precedents?", paras: [6, 17] },
      ],
      ruling: [
        { text: "No. Such a decision is no decision in the eyes of the law and must be set aside.", paras: [7, 17] },
        { text: "Both orders were set aside and the insolvency application was restored for a fresh decision, preferably within two weeks.", paras: [18, 20] },
        { text: "The Court gave no opinion on the merits.", paras: [19] },
        { text: "The Bar Council of India was directed to form a committee and prescribe principles and disciplinary action.", paras: [9] },
      ],
      reasoning: [
        { text: "AI can help adjudication, but control over adjudication must stay with the court.", paras: [1, 5] },
        { text: "It does not matter whether the fake material had a direct or an indirect bearing on the result.", paras: [7] },
        { text: "Citing AI-generated judgments without verification is misconduct by an advocate, and relying on them is a serious lapse by a judge.", paras: [7] },
        { text: "Relying on invented precedent subverts the rule of law.", paras: [17] },
      ],
    },
    today: "Check every citation in the reported judgment before you use it, including the ones this app gives you.",
  },
];

export interface BriefNote {
  id: string;
  part: BriefPart;
  chunkId: string | null;
  label: string;
  excerpt: string;
  note: string;
}
export type BriefNotes = Record<string, BriefNote[]>;

export function isBriefNotes(value: unknown): value is BriefNotes {
  return (
    typeof value === "object" &&
    value !== null &&
    Object.values(value).every(
      (list: unknown) =>
        Array.isArray(list) &&
        list.every(
          (n: unknown) =>
            typeof n === "object" && n !== null && typeof (n as BriefNote).note === "string" && typeof (n as BriefNote).part === "string",
        ),
    )
  );
}

export function briefToMarkdown(title: string, citation: string, notes: readonly BriefNote[]): string {
  const lines = [`# ${title}`, citation, ""];
  for (const { id, title: heading } of BRIEF_PARTS) {
    const rows = notes.filter((n) => n.part === id);
    if (rows.length === 0) continue;
    lines.push(`## ${heading}`, "");
    for (const n of rows) {
      lines.push(`- ${n.note.trim() || n.excerpt} (${n.label})`);
    }
    lines.push("");
  }
  return lines.join("\n");
}
