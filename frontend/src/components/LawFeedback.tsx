import { Check } from "lucide-react";
import { useState } from "react";

import { useStoredState } from "../hooks/useStoredState";
import { sharePick } from "../lib/studyApi";
import type { LawSection } from "../types/api";

interface LawFeedbackProps {
  question: string;
  sections: readonly LawSection[];
  /** The section being read, and its short name. */
  current: { id: string; name: string };
}

type Sharing = "ask" | "yes" | "no";
const isSharing = (v: unknown): v is Sharing => v === "ask" || v === "yes" || v === "no";

/** Asks which section was right. Nothing is sent until the reader agrees to share. */
export function LawFeedback({ question, sections, current }: LawFeedbackProps) {
  const [sharing, setSharing] = useStoredState<Sharing>("nyaya-share-picks", "ask", isSharing);
  // undefined: no pick yet. null: none of the sections was right.
  const [pick, setPick] = useState<string | null | undefined>(undefined);
  const [state, setState] = useState<"idle" | "sent" | "failed">("idle");

  const send = async (id: string | null) => {
    try {
      await sharePick(
        question,
        sections.map((s) => s.section_id),
        id,
      );
      setState("sent");
    } catch {
      setState("failed");
    }
  };
  const choose = (id: string | null) => {
    setPick(id);
    if (sharing === "yes") void send(id);
  };

  if (sharing === "no") {
    return (
      <p className="study-note">
        Your picks aren’t shared.{" "}
        <button type="button" className="more" onClick={() => setSharing("ask")}>
          Help improve search
        </button>
      </p>
    );
  }
  if (pick === undefined) {
    return (
      <div className="law-feedback" role="group" aria-label="Was this the right section?">
        <button type="button" className="btn btn--line" onClick={() => choose(current.id)}>
          <Check size={18} aria-hidden="true" />
          {current.name} is the right section
        </button>
        <button type="button" className="btn btn--line" onClick={() => choose(null)}>
          None of these
        </button>
      </div>
    );
  }
  if (sharing === "ask") {
    return (
      <div className="law-feedback law-feedback--ask" role="group" aria-label="Permission to share">
        <p>
          <b>Share this to improve search?</b> We save your question, the sections shown, your pick and the
          date. Don’t share it if it includes names or private details.
        </p>
        <button
          type="button"
          className="btn btn--red"
          onClick={() => {
            setSharing("yes");
            void send(pick);
          }}
        >
          Share
        </button>
        <button type="button" className="btn btn--line" onClick={() => setSharing("no")}>
          Don’t share
        </button>
      </div>
    );
  }
  return (
    <p className="study-note" role="status">
      {state === "sent" && "Thank you. Your question and pick were shared. "}
      {state === "idle" && "Sharing…"}
      {state === "failed" && "That couldn’t be sent, so nothing was shared. "}
      {state === "failed" && (
        <button
          type="button"
          className="more"
          onClick={() => {
            setState("idle");
            void send(pick);
          }}
        >
          Try again
        </button>
      )}
      {state === "sent" && (
        <button type="button" className="more" onClick={() => setSharing("no")}>
          Stop sharing
        </button>
      )}
    </p>
  );
}
