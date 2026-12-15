import { ArrowUp, ChevronDown, ChevronUp, Loader2, User } from "lucide-react";
import { type FormEvent, type KeyboardEvent, type RefObject, useEffect, useState } from "react";

import {
  QUESTION_MAX_LENGTH,
  QUESTION_MIN_LENGTH,
  SAMPLE_PROMPTS,
} from "../lib/constants";
import type { ResponseMode } from "../types/api";

interface QueryWorkbenchProps {
  question: string;
  userId: string;
  includeRepealed: boolean;
  asOfYear: number | undefined;
  responseMode: ResponseMode;
  isLoading: boolean;
  hasActiveResult: boolean;
  textareaRef: RefObject<HTMLTextAreaElement | null>;
  onQuestionChange: (value: string) => void;
  onUserIdChange: (value: string) => void;
  onIncludeRepealedChange: (value: boolean) => void;
  onAsOfYearChange: (value: number | undefined) => void;
  onResponseModeChange: (value: ResponseMode) => void;
  onSubmit: () => void;
  onSelectSample: (question: string) => void;
}

const RESPONSE_MODE_OPTIONS: ReadonlyArray<{ id: ResponseMode; label: string; hint: string }> = [
  { id: "research", label: "Research", hint: "Direct citation-grounded answer" },
  { id: "irac", label: "IRAC Brief", hint: "Issue, Rule, Application, Conclusion" },
  { id: "moot_pack", label: "Moot Pack", hint: "Propositions & grouped authorities" },
];

export function QueryWorkbench({
  question,
  userId,
  includeRepealed,
  asOfYear,
  responseMode,
  isLoading,
  hasActiveResult,
  textareaRef,
  onQuestionChange,
  onUserIdChange,
  onIncludeRepealedChange,
  onAsOfYearChange,
  onResponseModeChange,
  onSubmit,
  onSelectSample,
}: QueryWorkbenchProps) {
  const [samplesExpanded, setSamplesExpanded] = useState(!hasActiveResult);

  useEffect(() => {
    setSamplesExpanded(!hasActiveResult);
  }, [hasActiveResult]);
  const trimmedLen = question.trim().length;
  const canSubmit = !isLoading && trimmedLen >= QUESTION_MIN_LENGTH && trimmedLen <= QUESTION_MAX_LENGTH;

  const handleFormSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (canSubmit) {
      onSubmit();
    }
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
      e.preventDefault();
      if (canSubmit) {
        onSubmit();
      }
    }
  };

  return (
    <section aria-label="Legal research query composer">
      <form className="card composer-card" onSubmit={handleFormSubmit}>
        <label htmlFor="nyaya-query-input" className="sr-only" style={{ display: "none" }}>
          Legal research question
        </label>
        <textarea
          ref={textareaRef}
          id="nyaya-query-input"
          className="composer-textarea"
          value={question}
          onChange={(e) => onQuestionChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder="Ask a question on BNS, BNSS, BSA, legacy IPC/CrPC/IEA transitions, or Supreme Court precedent…"
          maxLength={QUESTION_MAX_LENGTH}
          rows={2}
          aria-label="Legal research question"
        />

        <div className="composer-footer">
          <div className="composer-meta-row">
            <label className="user-field" title="Optional user_id sent with POST /query">
              <User size={12} aria-hidden="true" />
              <input
                type="text"
                value={userId}
                onChange={(e) => onUserIdChange(e.target.value)}
                placeholder="researcher"
                maxLength={128}
                aria-label="User ID"
              />
            </label>

            <label className="as-of-year-field" title="Only authorities published in or before this year (1860–2030)">
              <span>Law as of</span>
              <input
                type="number"
                min={1860}
                max={2030}
                step={1}
                value={asOfYear ?? ""}
                onChange={(e) => {
                  const raw = e.target.value.trim();
                  if (raw === "") {
                    onAsOfYearChange(undefined);
                    return;
                  }
                  const parsed = Number.parseInt(raw, 10);
                  if (!Number.isNaN(parsed)) {
                    onAsOfYearChange(parsed);
                  }
                }}
                onBlur={() => {
                  if (asOfYear === undefined) return;
                  const clamped = Math.min(2030, Math.max(1860, Math.trunc(asOfYear)));
                  if (clamped !== asOfYear) {
                    onAsOfYearChange(clamped);
                  }
                }}
                placeholder="2026"
                aria-label="Law as of year"
              />
            </label>

            <div className="repealed-control-group">
              <label
                className="repealed-toggle"
                title="Repealed provisions (IPC, CrPC, IEA) are excluded from active-law answers by default. Enable to include historical text."
              >
                <input
                  type="checkbox"
                  checked={includeRepealed}
                  onChange={(e) => onIncludeRepealedChange(e.target.checked)}
                  aria-label="Include repealed IPC, CrPC, and IEA provisions"
                />
                <span className="repealed-toggle-track" aria-hidden="true">
                  <span className="repealed-toggle-thumb" />
                </span>
                <span>Include repealed (IPC/CrPC/IEA)</span>
              </label>
              <span
                className={`crosswalk-status-pill ${
                  includeRepealed ? "crosswalk-status-pill--repealed" : ""
                }`}
                title={
                  includeRepealed
                    ? "Repealed IPC, CrPC, and IEA provisions are included"
                    : "Active law only (post-Jul 1, 2024)"
                }
              >
                {includeRepealed ? "Repealed included" : "Active law only"}
              </span>
            </div>
          </div>

          <div className="composer-action-row">
            <div className="mode-segmented" role="group" aria-label="Output format mode">
              {RESPONSE_MODE_OPTIONS.map((opt) => (
                <button
                  key={opt.id}
                  type="button"
                  className={`mode-pill ${responseMode === opt.id ? "mode-pill--active" : ""}`}
                  onClick={() => onResponseModeChange(opt.id)}
                  title={opt.hint}
                  aria-pressed={responseMode === opt.id}
                >
                  {opt.label}
                </button>
              ))}
            </div>

            <div className="composer-action-hints">
              <span
                className={`char-counter ${question.length > QUESTION_MAX_LENGTH - 200 ? "char-counter--warn" : ""}`}
              >
                {question.length} / {QUESTION_MAX_LENGTH}
              </span>

              <button
                type="submit"
                className="btn-primary"
                disabled={!canSubmit}
              >
                {isLoading ? (
                  <>
                    <Loader2 size={14} className="spin" aria-hidden="true" />
                    <span>Researching</span>
                  </>
                ) : (
                  <>
                    <span>Research</span>
                    <ArrowUp size={14} strokeWidth={2.2} aria-hidden="true" />
                  </>
                )}
              </button>
            </div>
          </div>
        </div>
      </form>

      <div className="samples-wrap" style={{ marginTop: 12 }}>
        <div className="samples-header-row">
          <span className="section-label">Sample Evaluations</span>
          {hasActiveResult && (
            <button
              type="button"
              className="text-link-btn samples-toggle-btn"
              onClick={() => setSamplesExpanded((prev) => !prev)}
              aria-expanded={samplesExpanded}
            >
              <span>{samplesExpanded ? "Hide samples" : "Show samples (3)"}</span>
              {samplesExpanded ? (
                <ChevronUp size={12} aria-hidden="true" />
              ) : (
                <ChevronDown size={12} aria-hidden="true" />
              )}
            </button>
          )}
        </div>

        {samplesExpanded ? (
          <div className="samples-grid">
            {SAMPLE_PROMPTS.map((sample) => (
              <button
                key={sample.id}
                type="button"
                className="sample-pill"
                disabled={isLoading}
                onClick={() => onSelectSample(sample.question)}
                title={sample.description}
              >
                <div className="sample-pill-head">
                  <span className="sample-pill-label">{sample.label}</span>
                  <span className="sample-pill-tag">{sample.categoryTag}</span>
                </div>
                <p className="sample-pill-query">{sample.question}</p>
              </button>
            ))}
          </div>
        ) : (
          <div className="samples-compact-strip">
            {SAMPLE_PROMPTS.map((sample) => (
              <button
                key={sample.id}
                type="button"
                className="sample-compact-chip"
                disabled={isLoading}
                onClick={() => onSelectSample(sample.question)}
                title={sample.question}
              >
                <span>{sample.label}</span>
                <span className="sample-pill-tag">{sample.categoryTag}</span>
              </button>
            ))}
          </div>
        )}
      </div>
    </section>
  );
}
