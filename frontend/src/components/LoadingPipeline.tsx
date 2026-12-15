import { CheckCircle2, Circle, Loader2, X } from "lucide-react";
import { useEffect, useState } from "react";

import { PIPELINE_STAGES } from "../lib/constants";

interface LoadingPipelineProps {
  onCancel: () => void;
}

export function LoadingPipeline({ onCancel }: LoadingPipelineProps) {
  const [elapsedMs, setElapsedMs] = useState(0);

  useEffect(() => {
    const start = performance.now();
    const timer = window.setInterval(() => {
      setElapsedMs(performance.now() - start);
    }, 100);
    return () => window.clearInterval(timer);
  }, []);

  const activeIndex = elapsedMs < 1800 ? 0 : elapsedMs < 4600 ? 1 : 2;
  const progressPct =
    activeIndex === 0
      ? Math.min(34, 10 + (elapsedMs / 1800) * 24)
      : activeIndex === 1
        ? Math.min(72, 34 + ((elapsedMs - 1800) / 2800) * 38)
        : Math.min(94, 72 + ((elapsedMs - 4600) / 5000) * 22);

  return (
    <section
      className="card loading-card enter-glide"
      role="status"
      aria-live="polite"
      aria-label="Query pipeline in progress"
    >
      <div className="pipeline-progress-track" aria-hidden="true">
        <div
          className="pipeline-progress-fill"
          style={{ width: `${progressPct.toFixed(1)}%` }}
        />
      </div>

      <div className="loading-head">
        <div className="loading-title-wrap">
          <Loader2 size={15} className="spin" aria-hidden="true" />
          <h3 className="loading-title">Running grounded research pipeline…</h3>
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span className="loading-elapsed">{(elapsedMs / 1000).toFixed(1)}s</span>
          <button
            type="button"
            className="copy-btn"
            onClick={onCancel}
            aria-label="Cancel query"
          >
            <X size={11} aria-hidden="true" />
            <span>Cancel</span>
          </button>
        </div>
      </div>

      <div className="pipeline-steps">
        {PIPELINE_STAGES.map((stage, idx) => {
          const isDone = idx < activeIndex;
          const isActive = idx === activeIndex;
          const stepClass = isDone
            ? "pipeline-step pipeline-step--done"
            : isActive
              ? "pipeline-step pipeline-step--active"
              : "pipeline-step";

          return (
            <div key={stage.id} className={stepClass}>
              <div className="pipeline-step-top">
                {isDone ? (
                  <CheckCircle2 size={14} aria-hidden="true" />
                ) : isActive ? (
                  <Loader2 size={14} className="spin" aria-hidden="true" />
                ) : (
                  <Circle size={14} aria-hidden="true" />
                )}
                <span>{stage.label}</span>
              </div>
              <p className="pipeline-step-detail">{stage.detail}</p>
            </div>
          );
        })}
      </div>
    </section>
  );
}
