import { useEffect, useState } from "react";

import { PIPELINE_STAGES } from "../lib/constants";
import { Guilloche } from "./Guilloche";

interface LoadingPipelineProps {
  question: string;
  /** Quoting the law involves no writing or checking, only the search. */
  searchOnly: boolean;
  onCancel: () => void;
}

/** The API sends one final response, so the stage shown is an estimate from elapsed time. */
export function LoadingPipeline({ question, searchOnly, onCancel }: LoadingPipelineProps) {
  const [elapsedMs, setElapsedMs] = useState(0);

  useEffect(() => {
    const start = performance.now();
    const timer = window.setInterval(() => setElapsedMs(performance.now() - start), 200);
    return () => window.clearInterval(timer);
  }, []);

  const stages = searchOnly ? PIPELINE_STAGES.slice(0, 1) : PIPELINE_STAGES;
  const active = searchOnly || elapsedMs < 1800 ? 0 : elapsedMs < 4600 ? 1 : 2;

  return (
    <section className="loading" aria-label="Working on your question">
      <Guilloche className="loading-seal" />
      <div>
        <h2>{question}</h2>
        <ol role="status">
          {stages.map((stage, i) => (
            <li key={stage.id} data-state={i < active ? "done" : i === active ? "active" : "next"}>
              <strong>{stage.label}</strong>
              <span>{stage.detail}</span>
            </li>
          ))}
        </ol>
        <div className="loading-foot">
          <span>{Math.floor(elapsedMs / 1000)}s</span>
          {elapsedMs > 12000 && <span>Longer than usual. The server may be waking up.</span>}
          <button type="button" className="btn btn--line" onClick={onCancel}>
            Cancel
          </button>
        </div>
      </div>
    </section>
  );
}
