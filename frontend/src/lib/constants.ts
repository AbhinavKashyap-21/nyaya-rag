export interface SamplePrompt {
  id: string;
  label: string;
  question: string;
}

export const SAMPLE_PROMPTS: readonly SamplePrompt[] = [
  {
    id: "temporal",
    label: "Old law, new law",
    question: "What replaced Section 41 CrPC for arrest without warrant under current law?",
  },
  {
    id: "multi-hop",
    label: "Statute and judgment",
    question:
      "How do Section 63(4) BSA and Arjun Panditrao Khotkar (2020 INSC 453) govern electronic record certificates?",
  },
  {
    id: "abstention",
    label: "A section that doesn’t exist",
    question: "What does Section 999 of BNS prescribe?",
  },
] as const;

export interface PipelineStage {
  id: string;
  label: string;
  detail: string;
}

export const PIPELINE_STAGES: readonly PipelineStage[] = [
  {
    id: "retrieval",
    label: "Find the sections",
    detail: "Searching statutes and Supreme Court judgments",
  },
  {
    id: "synthesis",
    label: "Write the answer",
    detail: "Matching old sections to new ones",
  },
  {
    id: "verification",
    label: "Check every citation",
    detail: "Holding back anything the text doesn’t support",
  },
] as const;

export const DEFAULT_USER_ID = "researcher";
export const QUESTION_MIN_LENGTH = 3;
export const QUESTION_MAX_LENGTH = 4000;
