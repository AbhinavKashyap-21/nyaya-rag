import { Gavel, RotateCcw } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { AnswerText } from "../../components/AnswerText";
import { useStoredState } from "../../hooks/useStoredState";
import { type Counter, fetchCounter } from "../../lib/studyApi";
import { formatShortCitation } from "../../utils/citations";
import type { OpenSource } from "./StudyView";

const MOTIONS = [
  "A CCTV clip without a certificate should not be admitted, even if nobody disputes that it is genuine",
  "A person who keeps a borrowed phone commits theft",
  "One blow to the head in a sudden quarrel is murder",
  "A lookout who hurts nobody is liable for injuries caused by the group",
  "A discovery made because of a confession in custody proves the whole confession",
  "Failing to repay a loan is cheating",
] as const;

interface Round {
  mine: string;
  reply: Counter;
}

const isRounds = (value: unknown): value is { motion: string; rounds: Round[] } =>
  typeof value === "object" &&
  value !== null &&
  typeof (value as { motion?: unknown }).motion === "string" &&
  Array.isArray((value as { rounds?: unknown }).rounds) &&
  (value as { rounds: unknown[] }).rounds.every(
    (r) =>
      typeof r === "object" &&
      r !== null &&
      typeof (r as Round).mine === "string" &&
      typeof (r as Round).reply?.argument === "string" &&
      Array.isArray((r as Round).reply.sources),
  );

const MIN_LENGTH = 20;

export function MootPanel({ onOpenSource }: { onOpenSource: OpenSource }) {
  const [{ motion, rounds }, setMoot] = useStoredState<{ motion: string; rounds: Round[] }>(
    "nyaya-moot-v1",
    { motion: MOTIONS[0], rounds: [] },
    isRounds,
  );
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => () => abortRef.current?.abort(), []);

  const submit = async () => {
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    setError(null);
    try {
      const reply = await fetchCounter(
        {
          proposition: motion.trim(),
          argument: text.trim(),
          previous: rounds.map((r) => r.reply.argument).filter(Boolean).slice(-3),
        },
        controller.signal,
      );
      setMoot((prev) => ({ ...prev, rounds: [...prev.rounds, { mine: text.trim(), reply }] }));
      setText("");
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "That didn’t work.");
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  };

  const started = rounds.length > 0;
  return (
    <>
      <header className="page-head">
        <h1>Moot opponent</h1>
        <p>Argue your side. The opponent answers using only sources in the library, and cites each one.</p>
      </header>

      <div className="moot">
        {started ? (
          <section className="facts">
            <p>You are defending</p>
            <h2>{motion}</h2>
            <button type="button" className="tool" onClick={() => setMoot({ motion, rounds: [] })}>
              <RotateCcw size={16} aria-hidden="true" />
              Start again
            </button>
          </section>
        ) : (
          <>
            <label className="irac">
              <span>The point you will defend</span>
              <textarea
                rows={2}
                maxLength={600}
                value={motion}
                onChange={(e) => setMoot({ motion: e.target.value, rounds: [] })}
              />
            </label>
            <div className="chips motions">
              {MOTIONS.filter((m) => m !== motion).map((m) => (
                <button key={m} type="button" className="chip" onClick={() => setMoot({ motion: m, rounds: [] })}>
                  {m}
                </button>
              ))}
            </div>
          </>
        )}

        {rounds.map((round, i) => (
          <article key={i} className="round">
            <div className="round-mine">
              <h3>You</h3>
              <p>{round.mine}</p>
            </div>
            <div className="round-reply">
              <h3>Opponent</h3>
              {round.reply.argument.length > 0 ? (
                <AnswerText
                  text={round.reply.argument}
                  citedIds={new Set(round.reply.sources.map((s) => s.chunk_id))}
                  selectedChunkId={null}
                  onSelectChunk={onOpenSource}
                />
              ) : (
                <>
                  <p>
                    The writing model had no usable reply this round. These are the closest sources in the library.
                    Look for what the other side could take from them.
                  </p>
                  <div className="chips">
                    {round.reply.sources.map((s) => (
                      <button key={s.chunk_id} type="button" className="chip" onClick={() => onOpenSource(s.chunk_id)}>
                        {formatShortCitation(s.chunk_id)}
                      </button>
                    ))}
                  </div>
                </>
              )}
              {round.reply.bench_question.length > 0 && (
                <p className="bench">
                  <Gavel size={20} aria-hidden="true" />
                  <span>
                    <b>From the bench</b> {round.reply.bench_question}
                  </span>
                </p>
              )}
            </div>
          </article>
        ))}

        <form
          onSubmit={(e) => {
            e.preventDefault();
            void submit();
          }}
        >
          <label className="irac">
            <span>{started ? "Your reply" : "Your argument"}</span>
            <textarea
              rows={5}
              maxLength={4000}
              value={text}
              disabled={busy}
              placeholder="My first submission is that"
              onChange={(e) => setText(e.target.value)}
            />
          </label>
          <button
            type="submit"
            className="btn btn--red"
            disabled={busy || text.trim().length < MIN_LENGTH || motion.trim().length < 10}
          >
            {busy ? "Your opponent is thinking" : started ? "Reply" : "Make my case"}
          </button>
          {error !== null && (
            <p className="study-note" role="alert">
              {error}
            </p>
          )}
        </form>
      </div>
    </>
  );
}
