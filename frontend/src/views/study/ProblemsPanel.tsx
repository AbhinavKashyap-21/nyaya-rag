import { useRef, useState } from "react";

import { useStoredState } from "../../hooks/useStoredState";
import { KINDS, PROBLEMS, type PointKind, type Problem, quickCheck } from "../../study/problems";
import { formatShortCitation } from "../../utils/citations";
import type { OpenSource } from "./StudyView";

type Draft = Record<PointKind, string>;
const EMPTY: Draft = { Issue: "", Rule: "", Application: "", Conclusion: "" };
const PROMPTS: Record<PointKind, string> = {
  Issue: "What legal question do these facts raise?",
  Rule: "Which sections apply, and what does each require?",
  Application: "Match each requirement to a fact.",
  Conclusion: "Who is liable, and for what?",
};
const MIN_LENGTH = 40;

const isString = (value: unknown): value is string => typeof value === "string";
const isDrafts = (value: unknown): value is Record<string, Draft> =>
  typeof value === "object" &&
  value !== null &&
  Object.values(value).every(
    (d: unknown) =>
      typeof d === "object" && d !== null && KINDS.every((k) => typeof (d as Record<string, unknown>)[k] === "string"),
  );

export function ProblemsPanel({ onOpenSource }: { onOpenSource: OpenSource }) {
  const [selected, setSelected] = useStoredState("nyaya-problem", "phone", isString);
  const [drafts, setDrafts] = useStoredState<Record<string, Draft>>("nyaya-problem-drafts", {}, isDrafts);
  const problem = PROBLEMS.find((p) => p.id === selected) ?? (PROBLEMS[0] as Problem);

  return (
    <>
      <header className="page-head">
        <h1>Problem questions</h1>
        <p>Write your answer in four parts. Then mark it against the points a full answer makes.</p>
      </header>
      <label className="study-pick">
        <span>Problem</span>
        <select value={problem.id} onChange={(e) => setSelected(e.target.value)}>
          {PROBLEMS.map((p) => (
            <option key={p.id} value={p.id}>
              {p.title}: {p.topic.toLowerCase()}
            </option>
          ))}
        </select>
      </label>
      <Coach
        key={problem.id}
        problem={problem}
        draft={drafts[problem.id] ?? EMPTY}
        onDraft={(draft) => setDrafts((prev) => ({ ...prev, [problem.id]: draft }))}
        onOpenSource={onOpenSource}
      />
    </>
  );
}

interface CoachProps {
  problem: Problem;
  draft: Draft;
  onDraft: (draft: Draft) => void;
  onOpenSource: OpenSource;
}

function Coach({ problem, draft, onDraft, onOpenSource }: CoachProps) {
  const [made, setMade] = useState<ReadonlySet<string> | null>(null);
  const resultRef = useRef<HTMLElement | null>(null);

  const answer = KINDS.map((k) => draft[k].trim()).filter(Boolean).join("\n\n");
  const ready = answer.length >= MIN_LENGTH;

  const check = () => {
    setMade(quickCheck(problem, draft));
    window.setTimeout(() => resultRef.current?.scrollIntoView({ block: "start" }), 0);
  };

  const toggle = (id: string) =>
    setMade((prev) => {
      const next = new Set(prev);
      if (!next.delete(id)) next.add(id);
      return next;
    });

  return (
    <div className="coach">
      <section className="facts">
        <h2>{problem.title}</h2>
        <p>{problem.facts}</p>
        <p>
          <b>{problem.ask}</b>
        </p>
      </section>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (ready) check();
        }}
      >
        {KINDS.map((kind) => (
          <label key={kind} className="irac">
            <span>{kind}</span>
            <textarea
              value={draft[kind]}
              rows={kind === "Application" ? 6 : 3}
              maxLength={3000}
              placeholder={PROMPTS[kind]}
              onChange={(e) => onDraft({ ...draft, [kind]: e.target.value })}
            />
          </label>
        ))}
        <button type="submit" className="btn btn--red" disabled={!ready}>
          Check my answer
        </button>
        {!ready && <p className="study-note">Write a sentence or two first. Your draft saves in this browser.</p>}
      </form>

      {made !== null && (
        <section ref={resultRef} className="marks" aria-live="polite">
          <h2>
            {made.size} of {problem.points.length} points made
          </h2>
          <p className="study-note">
            The ticks are a first guess from key words. Compare each point with your answer and tick or
            untick it yourself.
          </p>
          <ul>
            {problem.points.map((point) => (
              <li key={point.id}>
                <label>
                  <input type="checkbox" checked={made.has(point.id)} onChange={() => toggle(point.id)} />
                  <span>
                    <b>{point.kind}</b>
                    {point.text}
                  </span>
                </label>
              </li>
            ))}
          </ul>
          <p className="watch">{problem.trap}</p>
          <h3>Read the sources</h3>
          <div className="chips">
            {problem.sources.map((id) => (
              <button key={id} type="button" className="chip" onClick={() => onOpenSource(id)}>
                {formatShortCitation(id)}
              </button>
            ))}
          </div>
        </section>
      )}
    </div>
  );
}
