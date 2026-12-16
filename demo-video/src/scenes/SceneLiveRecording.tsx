import React from "react";
import {
  AbsoluteFill,
  OffthreadVideo,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
} from "remotion";
import {
  BrowserFrame,
  CaptionBanner,
  MeshGradientBackdrop,
  SoftBlurIn,
} from "../components/MotionPrimitives";
import { NyayaLogo } from "../components/NyayaLogo";
import { Scene1BrandReveal } from "./Scene1BrandReveal";

const CHAPTERS: ReadonlyArray<{ from: number; duration: number; text: string }> = [
  {
    from: 105,
    duration: 330,
    text: "Live on nyaya-rag.vercel.app · BNS · BNSS · BSA 2023",
  },
  {
    from: 435,
    duration: 330,
    text: "Hybrid ChromaDB + SQLite FTS5 Retrieval & Grounded Citations",
  },
  {
    from: 765,
    duration: 330,
    text: "Criminal Law Crosswalk Explorer & Verbatim Source Inspector",
  },
  {
    from: 1095,
    duration: 330,
    text: "Fail-Closed Entailment Guard & 24-Case Golden-Set Audit",
  },
];

const LiveRecordingSegment: React.FC = () => {
  const frame = useCurrentFrame();
  const opacity = interpolate(frame, [0, 12, 1305, 1320], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill style={{ opacity }}>
      <MeshGradientBackdrop />
      <AbsoluteFill
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          paddingBottom: 44,
        }}
      >
        <BrowserFrame url="https://nyaya-rag.vercel.app">
          <OffthreadVideo
            src={staticFile("recording-highlight.mp4")}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "contain",
              backgroundColor: "#0B1019",
            }}
          />
        </BrowserFrame>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

const ClosingLockup: React.FC = () => {
  return (
    <AbsoluteFill>
      <MeshGradientBackdrop />
      <AbsoluteFill
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 26,
        }}
      >
        <SoftBlurIn delay={2} duration={22}>
          <NyayaLogo scale={1.35} />
        </SoftBlurIn>

        <SoftBlurIn delay={18} duration={20} yOffset={12}>
          <div style={{ display: "flex", gap: 16, flexWrap: "wrap", justifyContent: "center" }}>
            <div
              style={{
                padding: "12px 24px",
                borderRadius: 999,
                background: "rgba(16, 185, 129, 0.14)",
                border: "1px solid rgba(16, 185, 129, 0.45)",
                color: "#6EE7B7",
                fontFamily: "'JetBrains Mono', monospace",
                fontSize: 20,
                fontWeight: 600,
              }}
            >
              nyaya-rag.vercel.app
            </div>
            <div
              style={{
                padding: "12px 24px",
                borderRadius: 999,
                background: "rgba(226, 192, 68, 0.1)",
                border: "1px solid rgba(226, 192, 68, 0.45)",
                color: "#FDE68A",
                fontFamily: "'JetBrains Mono', monospace",
                fontSize: 20,
                fontWeight: 600,
              }}
            >
              github.com/AbhinavKashyap-21/nyaya-rag
            </div>
          </div>
        </SoftBlurIn>

        <SoftBlurIn delay={30} duration={18} yOffset={10}>
          <div
            style={{
              fontFamily: "Inter, system-ui, sans-serif",
              fontSize: 16,
              color: "#94A3B8",
              letterSpacing: "0.04em",
            }}
          >
            Created by Abhinav Kashyap · FastAPI · Google ADK · ChromaDB · SQLite FTS5
          </div>
        </SoftBlurIn>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};

export const NyayaLiveDemoVideo: React.FC = () => {
  return (
    <AbsoluteFill style={{ backgroundColor: "#0B1019" }}>
      <Sequence durationInFrames={105}>
        <Scene1BrandReveal />
      </Sequence>
      <Sequence from={105} durationInFrames={1320}>
        <LiveRecordingSegment />
      </Sequence>
      {CHAPTERS.map((ch) => (
        <Sequence key={ch.from} from={ch.from} durationInFrames={ch.duration}>
          <CaptionBanner text={ch.text} delay={6} />
        </Sequence>
      ))}
      <Sequence from={1425} durationInFrames={120}>
        <ClosingLockup />
      </Sequence>
    </AbsoluteFill>
  );
};
