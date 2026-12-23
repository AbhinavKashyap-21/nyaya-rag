import {
  Check,
  Copy,
  Download,
  Languages,
  Link2,
  MessageSquarePlus,
  PencilLine,
  Printer,
  RotateCcw,
  Square,
  Volume2,
} from "lucide-react";
import { useCopy } from "../hooks/useCopy";
import { useReadAloud } from "../hooks/useReadAloud";
import { downloadText } from "../lib/casebook";
import { formatPinpointCitation, parseChunkId } from "../lib/chunkParser";
import { OUTCOME_LABELS, answerOutcome } from "../lib/outcome";
import type { ChunkDetailResponse, HistoryEntry, ResponseMode } from "../types/api";
import { formatShortCitation } from "../utils/citations";
import { AnswerText } from "./AnswerText";
import { RESPONSE_MODES } from "./Composer";
import { Guilloche } from "./Guilloche";
import { InLanguage } from "./InLanguage";
import { LawText } from "./LawText";

interface AnswerPanelProps {
  entry: HistoryEntry;
  selectedChunkId: string | null;
  chunkCache: Readonly<Record<string, ChunkDetailResponse>>;
  onSelectChunk: (chunkId: string) => void;
  onRetryFresh: () => void;
  onRerunAs: (mode: ResponseMode) => void;
  onNewQuestion: () => void;
  onEditEnglish: (question: string) => void;
}

function explainAbstention(reason: string): string {
  const lower = reason.toLowerCase();
  if (lower.startsWith("translation_failed")) {
    return "Nyaya searches in English and couldn’t translate this question, so it searched for nothing. Try again, or ask it in English.";
  }
  if (/rate_limited|rate limit|429/.test(lower)) {
    return "The model is rate limited right now. The sections it found are listed as sources. Wait about 15 seconds, then try again.";
  }
  if (/synthesis_timeout|timed out/.test(lower)) {
    return "The answer took too long to write. The sections it found are listed as sources, or you can try again.";
  }
  if (lower.includes("ambiguous_query")) {
    return "The question mentions a section without saying which Act. Add the Act or the section number.";
  }
  if (/no_corpus_match|no relevant authorities|insufficient|no retrieved/.test(lower)) {
    return "Nothing in the library covers this. Check the section number, or search repealed law too.";
  }
  if (/missing_citations|no \[chunk_id\]|omitted required/.test(lower)) {
    return "The draft answer did not cite its sources, so it was held back.";
  }
  if (/unretrieved|fabricated/.test(lower)) {
    return "The draft cited a source that was never found, so it was held back.";
  }
  if (/entailment|failed closed/.test(lower)) {
    return "The sources did not support the draft answer, so it was held back.";
  }
  return "The sources did not back up an answer, so none was given.";
}

/** Why there is no AI answer, when the law it was working from is shown instead. */
function explainFallback(reason: string): string {
  if (/^(rate_limited|synthesis_timeout|model_unavailable|empty_draft)/i.test(reason)) {
    return "The AI didn’t reply in time, so here is the law it would have used.";
  }
  if (/^no_corpus_match/i.test(reason)) {
    return "The AI found no clear answer in these sections. Read them before relying on them.";
  }
  return "The AI’s answer didn’t match its sources closely enough, so it was held back. Here is the law itself.";
}

const plural = (n: number, noun: string) => `${n} ${noun}${n === 1 ? "" : "s"}`;

const REWRITES: Record<ResponseMode, string> = {
  law: "the law itself",
  research: "a plain explanation",
  irac: "an IRAC brief",
  moot_pack: "a moot pack",
};

function buildBrief(
  entry: HistoryEntry,
  status: string,
  text: string,
  chunkCache: Readonly<Record<string, ChunkDetailResponse>>,
): string {
  const { question, response } = entry;
  const lines = [
    "# Nyaya research brief",
    "",
    `- **Question:** ${question}`,
    ...(response.english_question ? [`- **Searched in English as:** ${response.english_question}`] : []),
    `- **Status:** ${status}`,
    `- **Checker note:** ${response.verification_reason}`,
    `- **Generated:** ${entry.timestamp}`,
    "",
    "## Analysis",
    "",
    text,
    "",
    "## Authorities",
    "",
  ];
  if (response.cited_chunk_ids.length === 0) lines.push("_None cited._");
  for (const rawId of response.cited_chunk_ids) {
    const id = rawId.trim().toUpperCase();
    const detail = chunkCache[id];
    lines.push(`### ${formatPinpointCitation(parseChunkId(id), detail)} (\`${id}\`)`);
    if (detail !== undefined) {
      lines.push(`- **Status:** ${detail.status}`, "", `> ${detail.text.replace(/\n/g, "\n> ")}`);
    }
    lines.push("");
  }
  return lines.join("\n");
}

export function AnswerPanel({
  entry,
  selectedChunkId,
  chunkCache,
  onSelectChunk,
  onRetryFresh,
  onRerunAs,
  onNewQuestion,
  onEditEnglish,
}: AnswerPanelProps) {
  const { question, response, latencyMs } = entry;
  const [copied, copy] = useCopy();
  const law = response.law ?? [];
  const english = response.english_question ?? null;
  const lawText = law
    .map((s) => [s.title, ...s.passages.map((p) => `${p.text} [${p.chunk_id}]`)].filter(Boolean).join("\n\n"))
    .join("\n\n");
  const shownText = law.length > 0 ? lawText : response.answer;
  const speech = useReadAloud(shownText);

  const outcome = answerOutcome(response);
  const sealWord = OUTCOME_LABELS[outcome];
  const answered = !response.abstained || law.length > 0;
  const closest = new Set(law[0]?.passages.map((p) => p.chunk_id));
  const replaced = (response.crosswalks ?? []).filter((cw) => law.length === 0 || closest.has(cw.chunk_id));
  const citedIds = new Set(response.cited_chunk_ids.map((id) => id.trim().toUpperCase()));
  const sourceCount = citedIds.size;
  const mode = entry.mode ?? "research";

  return (
    <article className="answer" aria-label="Answer">
      <header className="answer-head">
        <div>
          <h2>{question}</h2>
          <p className="answer-meta">
            {law.length > 0 ? plural(law.length, "section") + " found" : plural(sourceCount, "source")},{" "}
            {(latencyMs / 1000).toFixed(1)}{" "}
            seconds{entry.asOfYear !== undefined ? `, law in ${entry.asOfYear}` : ""}
          </p>
        </div>
        <div key={entry.id} className={`seal seal--${outcome}`}>
          <Guilloche />
          <strong>{sealWord}</strong>
        </div>
      </header>

      {english !== null && (
        <div className="fallback searched-as" role="note">
          <p>
            <Languages size={16} aria-hidden="true" /> An AI put your question into English to search:{" "}
            <b lang="en">“{english}”</b> If that isn’t what you meant, change it.
          </p>
          <button type="button" className="tool" onClick={() => onEditEnglish(english)}>
            <PencilLine size={16} aria-hidden="true" />
            Change the English
          </button>
        </div>
      )}

      {law.length > 0 ? (
        <>
          {response.abstained && (
            <div className="fallback" role="note">
              <p>{explainFallback(response.verification_reason)}</p>
              <button type="button" className="tool" onClick={onRetryFresh}>
                <RotateCcw size={16} aria-hidden="true" />
                Try the AI again
              </button>
            </div>
          )}
          <LawText key={entry.id} question={english ?? question} sections={law} selectedChunkId={selectedChunkId} onSelectChunk={onSelectChunk} />
          <p className="study-note">
            Copied word for word from the library. Search can pick the wrong section, so check that it fits
            your facts.
          </p>
        </>
      ) : response.abstained ? (
        <div className="declined" role="note">
          <h3>No answer is better than a wrong one</h3>
          <p>{explainAbstention(response.verification_reason)}</p>
          <button type="button" className="btn btn--violet" onClick={onRetryFresh}>
            <RotateCcw size={16} aria-hidden="true" />
            Try again
          </button>
        </div>
      ) : (
        <AnswerText
          text={response.answer}
          citedIds={citedIds}
          selectedChunkId={selectedChunkId}
          onSelectChunk={onSelectChunk}
        />
      )}

      {!response.abstained && law.length === 0 && <InLanguage text={response.answer} />}

      {replaced.length > 0 && answered && (
        <div className="replaced" aria-label="Old and new sections">
          {replaced.map((cw) => {
            const repealed = cw.status.toLowerCase() === "repealed";
            const others = repealed ? cw.superseded_by : cw.supersedes;
            return (
              <button key={cw.chunk_id} type="button" onClick={() => onSelectChunk(cw.chunk_id)}>
                <b>{formatShortCitation(cw.chunk_id)}</b>
                <span>
                  {repealed ? "replaced by" : "replaced"} {others.map(formatShortCitation).join(", ")}
                </span>
              </button>
            );
          })}
        </div>
      )}

      <div className="answer-tools">
        {speech.supported && answered && (
          <button type="button" className="tool" onClick={speech.toggle} aria-pressed={speech.speaking}>
            {speech.speaking ? <Square size={16} aria-hidden="true" /> : <Volume2 size={16} aria-hidden="true" />}
            {speech.speaking ? "Stop" : "Listen"}
          </button>
        )}
        <button type="button" className="tool" onClick={() => copy("answer", shownText)}>
          {copied === "answer" ? <Check size={16} aria-hidden="true" /> : <Copy size={16} aria-hidden="true" />}
          {copied === "answer" ? "Copied" : "Copy"}
        </button>
        <button type="button" className="tool" onClick={() => copy("link", window.location.href)}>
          {copied === "link" ? <Check size={16} aria-hidden="true" /> : <Link2 size={16} aria-hidden="true" />}
          {copied === "link" ? "Link copied" : "Share link"}
        </button>
        <button
          type="button"
          className="tool"
          onClick={() => downloadText(`nyaya-brief-${Date.now()}.md`, buildBrief(entry, sealWord, shownText, chunkCache))}
        >
          <Download size={16} aria-hidden="true" />
          Export
        </button>
        <button type="button" className="tool" onClick={() => window.print()}>
          <Printer size={16} aria-hidden="true" />
          Print
        </button>
        <button type="button" className="tool" onClick={onNewQuestion}>
          <MessageSquarePlus size={16} aria-hidden="true" />
          New question
        </button>
      </div>

      {answered && (
        <div className="rerun">
          <span>{mode === "law" ? "Ask the AI for" : "See this as"}</span>
          {RESPONSE_MODES.filter((m) => m.id !== mode).map((m) => (
            <button key={m.id} type="button" className="chip" title={m.hint} onClick={() => onRerunAs(m.id)}>
              {REWRITES[m.id]}
            </button>
          ))}
        </div>
      )}

      <details className="checker">
        <summary>How this was checked</summary>
        <p>
          {response.verification_reason.replace(/\[CHUNK_ID\]/g, "source").replace(/^QUOTED: /, "").replace("No AI was used.", english === null ? "No AI was used." : "AI was used only to put your question into English.") ||
            "No note was returned."}
        </p>
        <p>
          {response.repealed_excluded !== false
            ? "Repealed law was left out of the search."
            : "Repealed law was included in the search."}
        </p>
      </details>
    </article>
  );
}
