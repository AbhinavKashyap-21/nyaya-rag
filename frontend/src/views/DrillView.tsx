import { ArrowRight, RotateCcw } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useStoredState } from "../hooks/useStoredState";
import type { SectionMapping } from "../lib/crosswalk";
import { type DrillQuestion, buildRound, refLabel } from "../lib/drill";
import { type Schedule, answerCard, daysUntilNext, dueKeys, isSchedule } from "../lib/revision";

interface DrillViewProps {
  mappings: readonly SectionMapping[];
  onCompare: (mapping: SectionMapping) => void;
}

const ROUND_LENGTH = 10;
const isNumber = (value: unknown): value is number => typeof value === "number";

export function DrillView({ mappings, onCompare }: DrillViewProps) {
  const [schedule, setSchedule] = useStoredState<Schedule>("nyaya-revision-v1", {}, isSchedule);
  const [round, setRound] = useState<DrillQuestion[]>(() => {
    const due = dueKeys(schedule, mappings);
    return buildRound(mappings, ROUND_LENGTH, due.length > 0 ? due.slice(0, ROUND_LENGTH) : undefined);
  });
  const [index, setIndex] = useState(0);
  const [picked, setPicked] = useState<string | null>(null);
  const [missed, setMissed] = useState<SectionMapping[]>([]);
  const [streak, setStreak] = useState(0);
  const [best, setBest] = useStoredState("nyaya-drill-best-streak", 0, isNumber);
  const nextRef = useRef<HTMLButtonElement | null>(null);

  const due = dueKeys(schedule, mappings);
  const nextDue = daysUntilNext(schedule);
  const question = round[index];
  const correct = index + (picked !== null ? 1 : 0) - missed.length;

  const start = (only?: readonly string[]) => {
    setRound(buildRound(mappings, ROUND_LENGTH, only));
    setIndex(0);
    setPicked(null);
    setMissed([]);
  };

  const answer = (option: string) => {
    if (question === undefined || picked !== null) return;
    setPicked(option);
    setSchedule((prev) => answerCard(prev, question.mapping.key, option === question.answer));
    if (option === question.answer) {
      const next = streak + 1;
      setStreak(next);
      if (next > best) setBest(next);
    } else {
      setStreak(0);
      setMissed((prev) => [...prev, question.mapping]);
    }
  };

  useEffect(() => {
    if (picked !== null) nextRef.current?.focus({ preventScroll: true });
  }, [picked]);

  useEffect(() => {
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey || e.altKey || document.querySelector("dialog[open]") !== null) return;
      const option = question?.options[Number(e.key) - 1];
      if (option !== undefined) answer(option);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  });

  return (
    <main className="page drill">
      <header className="page-head">
        <h1>Learn the new numbers</h1>
        <p>
          Streak {streak}, best {best}
        </p>
      </header>
      <p className="drill-due">
        {due.length > 0
          ? `${due.length} ${due.length === 1 ? "section is" : "sections are"} due for revision today.`
          : nextDue !== null
            ? `Nothing due today. Next revision ${nextDue === 1 ? "tomorrow" : `in ${nextDue} days`}.`
            : "Sections you answer come back just before you’d forget them."}
      </p>

      {question !== undefined ? (
        <>
          <div
            className="drill-progress"
            role="progressbar"
            aria-label="Round progress"
            aria-valuemin={0}
            aria-valuemax={round.length}
            aria-valuenow={index}
          >
            {round.map((q, i) => (
              <i
                key={q.mapping.key}
                data-state={
                  i > index || (i === index && picked === null)
                    ? "next"
                    : missed.includes(q.mapping)
                      ? "wrong"
                      : "right"
                }
              />
            ))}
          </div>

          <section key={question.mapping.key} className={`drill-card drill-card--${question.direction}`}>
            <span className="ticket-act">{question.prompt.act}</span>
            <strong className="drill-num">{question.prompt.section}</strong>
            <p>{question.mapping.topic}</p>
          </section>

          <h2 className="drill-ask">
            {question.direction === "forward" ? "Where does it live now?" : "What was it before July 2024?"}
          </h2>
          <div className="drill-options">
            {question.options.map((option) => (
              <button
                key={option}
                type="button"
                disabled={picked !== null}
                data-state={
                  picked === null
                    ? undefined
                    : option === question.answer
                      ? "right"
                      : option === picked
                        ? "wrong"
                        : "faded"
                }
                onClick={() => answer(option)}
              >
                {option}
              </button>
            ))}
          </div>

          <div className="drill-foot" aria-live="polite">
            {picked !== null && (
              <>
                <p>
                  <b>{picked === question.answer ? "Correct." : "Not quite."}</b>{" "}
                  {refLabel(question.mapping.legacy)} became {refLabel(question.mapping.current)}.
                  {question.mapping.key === "CrPC 482" &&
                    " Watch out: section 482 of the BNSS is anticipatory bail."}
                  {question.mapping.key === "CrPC 438" &&
                    " Watch out: section 482 of the old CrPC was the High Court’s inherent powers."}
                </p>
                <button
                  ref={nextRef}
                  type="button"
                  className="btn btn--red"
                  onClick={() => {
                    setIndex((i) => i + 1);
                    setPicked(null);
                  }}
                >
                  {index + 1 < round.length ? "Next" : "See score"}
                  <ArrowRight size={18} aria-hidden="true" />
                </button>
              </>
            )}
          </div>
        </>
      ) : (
        <section className="drill-score">
          <strong>
            {correct}/{round.length}
          </strong>
          <h2>{missed.length === 0 ? "Every one right" : "Worth another look"}</h2>
          {missed.length > 0 && (
            <div className="rows">
              {missed.map((m) => (
                <button key={m.key} type="button" onClick={() => onCompare(m)}>
                  <s>{refLabel(m.legacy)}</s>
                  <b>{refLabel(m.current)}</b>
                  <span>{m.topic}</span>
                </button>
              ))}
            </div>
          )}
          <div className="btn-row">
            {missed.length > 0 && (
              <button type="button" className="btn btn--red" onClick={() => start(missed.map((m) => m.key))}>
                <RotateCcw size={18} aria-hidden="true" />
                Retry the ones I missed
              </button>
            )}
            {due.length > 0 && (
              <button
                type="button"
                className={`btn ${missed.length > 0 ? "btn--line" : "btn--red"}`}
                onClick={() => start(due.slice(0, ROUND_LENGTH))}
              >
                Revise {Math.min(due.length, ROUND_LENGTH)} due
              </button>
            )}
            <button
              type="button"
              className={`btn ${missed.length > 0 || due.length > 0 ? "btn--line" : "btn--red"}`}
              onClick={() => start()}
            >
              New round
            </button>
          </div>
        </section>
      )}
    </main>
  );
}
