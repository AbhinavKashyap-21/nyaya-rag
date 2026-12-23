import { ArrowUp, Clock3, Loader2 } from "lucide-react";
import { type FormEvent, type KeyboardEvent, type RefObject, useLayoutEffect, useState } from "react";

import { QUESTION_MAX_LENGTH, QUESTION_MIN_LENGTH } from "../lib/constants";
import type { ResponseMode } from "../types/api";
import { LawTimeline } from "./LawTimeline";

export const RESPONSE_MODES: ReadonlyArray<{ id: ResponseMode; label: string; hint: string }> = [
  { id: "law", label: "The law", hint: "The sections that apply, word for word, without AI" },
  { id: "research", label: "Explain", hint: "An AI explanation, checked against its sources" },
  { id: "irac", label: "IRAC", hint: "Issue, rule, application, conclusion" },
  { id: "moot_pack", label: "Moot", hint: "Propositions with grouped authorities" },
];

interface ComposerProps {
  question: string;
  userId: string;
  includeRepealed: boolean;
  asOfYear: number;
  responseMode: ResponseMode;
  isLoading: boolean;
  textareaRef: RefObject<HTMLTextAreaElement | null>;
  onQuestionChange: (value: string) => void;
  onUserIdChange: (value: string) => void;
  onIncludeRepealedChange: (value: boolean) => void;
  onAsOfYearChange: (value: number) => void;
  onResponseModeChange: (value: ResponseMode) => void;
  onSubmit: () => void;
}

export function Composer({
  question,
  userId,
  includeRepealed,
  asOfYear,
  responseMode,
  isLoading,
  textareaRef,
  onQuestionChange,
  onUserIdChange,
  onIncludeRepealedChange,
  onAsOfYearChange,
  onResponseModeChange,
  onSubmit,
}: ComposerProps) {
  const [optionsOpen, setOptionsOpen] = useState(false);
  const canSubmit = !isLoading && question.trim().length >= QUESTION_MIN_LENGTH;
  const remaining = QUESTION_MAX_LENGTH - question.length;

  useLayoutEffect(() => {
    const el = textareaRef.current;
    if (el === null) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 260)}px`;
    el.style.overflowY = el.scrollHeight > 260 ? "auto" : "hidden";
  }, [question, textareaRef]);

  const handleSubmit = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (canSubmit) onSubmit();
  };

  const handleKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key !== "Enter" || e.shiftKey || e.nativeEvent.isComposing) return;
    // Phone keyboards have no Shift+Enter, so Enter stays a line break there.
    if (!e.metaKey && !e.ctrlKey && window.matchMedia("(pointer: coarse)").matches) return;
    e.preventDefault();
    if (canSubmit) onSubmit();
  };

  return (
    <form className="composer" onSubmit={handleSubmit}>
      <label htmlFor="nyaya-query-input" className="sr-only">
        Your legal question
      </label>
      <textarea
        ref={textareaRef}
        id="nyaya-query-input"
        value={question}
        onChange={(e) => onQuestionChange(e.target.value)}
        onKeyDown={handleKeyDown}
        placeholder="Can the police arrest me without a warrant?"
        maxLength={QUESTION_MAX_LENGTH}
        rows={1}
      />

      <div className="composer-row">
        <div className="segmented" role="group" aria-label="Answer format">
          {RESPONSE_MODES.map((mode) => (
            <button
              key={mode.id}
              type="button"
              title={mode.hint}
              aria-pressed={responseMode === mode.id}
              onClick={() => onResponseModeChange(mode.id)}
            >
              {mode.label}
            </button>
          ))}
        </div>

        <button
          type="button"
          className={`year-btn ${includeRepealed ? "year-btn--past" : ""}`}
          aria-expanded={optionsOpen}
          aria-controls="composer-options"
          onClick={() => setOptionsOpen((prev) => !prev)}
        >
          <Clock3 size={16} aria-hidden="true" />
          Law in {asOfYear}
        </button>

        {remaining < 200 && <span className="composer-count">{remaining} left</span>}

        <button type="submit" className="btn btn--red composer-submit" disabled={!canSubmit}>
          {isLoading ? (
            <Loader2 size={18} className="spin" aria-hidden="true" />
          ) : (
            <ArrowUp size={18} strokeWidth={2.5} aria-hidden="true" />
          )}
          {isLoading ? "Searching" : "Ask"}
        </button>
      </div>

      {optionsOpen && (
        <div id="composer-options" className="composer-options">
          <LawTimeline
            year={asOfYear}
            includeRepealed={includeRepealed}
            onYearChange={onAsOfYearChange}
            onIncludeRepealedChange={onIncludeRepealedChange}
          />
          <label className="user-id">
            Researcher ID
            <input
              value={userId}
              onChange={(e) => onUserIdChange(e.target.value)}
              maxLength={128}
              autoComplete="off"
            />
          </label>
        </div>
      )}
    </form>
  );
}
