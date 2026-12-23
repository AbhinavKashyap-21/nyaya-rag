import type { QueryResponse } from "../types/api";

export type Outcome = "quoted" | "declined" | "verified" | "unverified";

export const OUTCOME_LABELS: Record<Outcome, string> = {
  quoted: "Exact text",
  declined: "Not answered",
  verified: "Verified",
  unverified: "Unchecked",
};

/** "quoted" means the reader sees the law itself, whether they asked for it or the AI answer failed. */
export function answerOutcome(response: QueryResponse): Outcome {
  if ((response.law?.length ?? 0) > 0) return "quoted";
  if (response.abstained) return "declined";
  return response.verified ? "verified" : "unverified";
}
