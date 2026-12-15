export interface SamplePrompt {
  id: string;
  label: string;
  categoryTag: string;
  description: string;
  question: string;
}

export const SAMPLE_PROMPTS: readonly SamplePrompt[] = [
  {
    id: "temporal",
    label: "Temporal Transition",
    categoryTag: "CrPC → BNSS",
    description: "Legacy colonial citation mapped to current governing law.",
    question:
      "What replaced Section 41 CrPC for arrest without warrant under current law?",
  },
  {
    id: "multi-hop",
    label: "Multi-Hop Statute + Precedent",
    categoryTag: "BSA + SC",
    description: "Combines enacted statute text with Supreme Court precedent.",
    question:
      "How do Section 63(4) BSA and Arjun Panditrao Khotkar (2020 INSC 453) govern electronic record certificates?",
  },
  {
    id: "abstention",
    label: "Zero-Hallucination Abstention",
    categoryTag: "Guardrail",
    description: "Non-existent provision triggers strict verifier abstention.",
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
    label: "Hybrid Retrieval",
    detail: "Dense ChromaDB + sparse BM25 RRF fusion with temporal status filters",
  },
  {
    id: "synthesis",
    label: "ADK Synthesis",
    detail: "Statutory crosswalk lookup and multi-hop legal reasoning",
  },
  {
    id: "verification",
    label: "Citation Verification",
    detail: "Deterministic chunk ID check and entailment grounding guard",
  },
] as const;

export const DEFAULT_USER_ID = "researcher";
export const QUESTION_MIN_LENGTH = 3;
export const QUESTION_MAX_LENGTH = 4000;
