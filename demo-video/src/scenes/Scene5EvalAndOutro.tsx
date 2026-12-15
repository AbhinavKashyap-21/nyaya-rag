import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import {
  BrowserFrame,
  MeshGradientBackdrop,
  SoftBlurIn,
} from "../components/MotionPrimitives";
import { NyayaLogo } from "../components/NyayaLogo";

export const Scene5EvalAndOutro: React.FC = () => {
  const frame = useCurrentFrame();

  // Part A: Golden-Set Benchmark modal cut (frames 0 -> 130)
  // Part B: Closing Brand Lockup + GitHub URL (frames 120 -> 270)
  const evalOpacity = interpolate(frame, [0, 12, 115, 138], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const outroOpacity = interpolate(frame, [120, 145], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill>
      <MeshGradientBackdrop />

      {/* Part A: EvalModal Highlight */}
      {frame < 140 && (
        <AbsoluteFill
          style={{
            opacity: evalOpacity,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          <BrowserFrame>
            <div
              style={{
                position: "absolute",
                inset: 0,
                background: "rgba(9, 13, 20, 0.88)",
                display: "flex",
                alignItems: "center",
                justifyContent: "center",
                padding: 36,
              }}
            >
              <div
                style={{
                  width: 1120,
                  borderRadius: 16,
                  background: "#111927",
                  border: "1px solid #2A384F",
                  boxShadow: "0 30px 70px rgba(0,0,0,0.65)",
                  overflow: "hidden",
                }}
              >
                <div
                  style={{
                    padding: "18px 24px",
                    borderBottom: "1px solid #1E293B",
                    background: "#0B1019",
                    display: "flex",
                    alignItems: "center",
                    gap: 14,
                  }}
                >
                  <NyayaLogo compact />
                  <div>
                    <div
                      style={{
                        fontFamily: "Georgia, serif",
                        fontSize: 22,
                        color: "#F8FAFC",
                        fontWeight: 600,
                      }}
                    >
                      Golden-Set Benchmark
                    </div>
                    <div style={{ fontSize: 13, color: "#94A3B8" }}>
                      Audits citation accuracy, temporal compliance, and
                      abstention discipline across 24 curated Indian law
                      benchmarks.
                    </div>
                  </div>
                </div>

                <div
                  style={{
                    padding: 24,
                    display: "flex",
                    flexDirection: "column",
                    gap: 20,
                  }}
                >
                  {/* 3 KPI Cards */}
                  <div
                    style={{
                      display: "grid",
                      gridTemplateColumns: "repeat(3, 1fr)",
                      gap: 16,
                    }}
                  >
                    <div
                      style={{
                        padding: 18,
                        borderRadius: 12,
                        background: "#0D1420",
                        border: "1px solid #1E293B",
                      }}
                    >
                      <div
                        style={{
                          fontSize: 11,
                          letterSpacing: "0.08em",
                          color: "#94A3B8",
                          fontWeight: 700,
                        }}
                      >
                        AUTHORITY RETRIEVAL
                      </div>
                      <div
                        style={{
                          fontSize: 38,
                          fontWeight: 700,
                          color: "#F8FAFC",
                          marginTop: 6,
                        }}
                      >
                        97.2%
                      </div>
                      <div style={{ fontSize: 12, color: "#64748B", marginTop: 4 }}>
                        24 / 24 deterministic retrieval + temporal pass
                      </div>
                    </div>

                    <div
                      style={{
                        padding: 18,
                        borderRadius: 12,
                        background: "#0D1420",
                        border: "1px solid rgba(16,185,129,0.4)",
                      }}
                    >
                      <div
                        style={{
                          fontSize: 11,
                          letterSpacing: "0.08em",
                          color: "#94A3B8",
                          fontWeight: 700,
                        }}
                      >
                        REPEALED LAW LEAKS
                      </div>
                      <div
                        style={{
                          fontSize: 38,
                          fontWeight: 700,
                          color: "#34D399",
                          marginTop: 6,
                        }}
                      >
                        0.0%
                      </div>
                      <div style={{ fontSize: 12, color: "#64748B", marginTop: 4 }}>
                        Outdated IPC/CrPC/IEA citations
                      </div>
                    </div>

                    <div
                      style={{
                        padding: 18,
                        borderRadius: 12,
                        background: "#0D1420",
                        border: "1px solid #1E293B",
                      }}
                    >
                      <div
                        style={{
                          fontSize: 11,
                          letterSpacing: "0.08em",
                          color: "#94A3B8",
                          fontWeight: 700,
                        }}
                      >
                        GUARDRAIL DISCIPLINE
                      </div>
                      <div
                        style={{
                          fontSize: 38,
                          fontWeight: 700,
                          color: "#E2C044",
                          marginTop: 6,
                        }}
                      >
                        87.5%
                      </div>
                      <div style={{ fontSize: 12, color: "#64748B", marginTop: 4 }}>
                        Precision &amp; Catch Rate Verified
                      </div>
                    </div>
                  </div>

                  {/* 2x2 Citation & Abstention Audit */}
                  <div style={{ display: "flex", flexDirection: "column", gap: 10 }}>
                    <span
                      style={{
                        fontSize: 11,
                        letterSpacing: "0.08em",
                        color: "#94A3B8",
                        fontWeight: 700,
                      }}
                    >
                      CITATION &amp; ABSTENTION AUDIT
                    </span>
                    <div
                      style={{
                        display: "grid",
                        gridTemplateColumns: "repeat(4, 1fr)",
                        gap: 12,
                      }}
                    >
                      {[
                        {
                          label: "PROPERLY DECLINED",
                          val: "6",
                          sub: "Refused unsupported query",
                          accent: "#34D399",
                        },
                        {
                          label: "OVER-CAUTIOUS REFUSAL",
                          val: "2",
                          sub: "Valid question declined",
                          accent: "#FBBF24",
                        },
                        {
                          label: "UNVERIFIED ANSWER",
                          val: "0",
                          sub: "Answered without full proof",
                          accent: "#34D399",
                        },
                        {
                          label: "VERIFIED BRIEF",
                          val: "16",
                          sub: "Grounded in binding text",
                          accent: "#34D399",
                        },
                      ].map((cell) => (
                        <div
                          key={cell.label}
                          style={{
                            padding: 14,
                            borderRadius: 10,
                            background: "#0D1420",
                            border: "1px solid #1E293B",
                          }}
                        >
                          <div
                            style={{
                              fontSize: 11,
                              color: "#94A3B8",
                              fontWeight: 700,
                            }}
                          >
                            {cell.label}
                          </div>
                          <div
                            style={{
                              fontSize: 28,
                              fontWeight: 700,
                              color: cell.accent,
                              marginTop: 4,
                            }}
                          >
                            {cell.val}
                          </div>
                          <div style={{ fontSize: 12, color: "#64748B" }}>
                            {cell.sub}
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </BrowserFrame>
        </AbsoluteFill>
      )}

      {/* Part B: Closing Brand Lockup */}
      {frame >= 120 && (
        <AbsoluteFill
          style={{
            opacity: outroOpacity,
            display: "flex",
            flexDirection: "column",
            alignItems: "center",
            justifyContent: "center",
            gap: 28,
          }}
        >
          <SoftBlurIn delay={122} duration={24}>
            <NyayaLogo scale={1.4} />
          </SoftBlurIn>

          <SoftBlurIn delay={142} duration={22} yOffset={12}>
            <div
              style={{
                padding: "12px 26px",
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
          </SoftBlurIn>

          <SoftBlurIn delay={156} duration={20} yOffset={10}>
            <div
              style={{
                fontFamily: "Inter, system-ui, sans-serif",
                fontSize: 16,
                color: "#64748B",
                letterSpacing: "0.04em",
              }}
            >
              Created by Abhinav Kashyap · FastAPI · Google ADK · ChromaDB ·
              SQLite FTS5
            </div>
          </SoftBlurIn>
        </AbsoluteFill>
      )}
    </AbsoluteFill>
  );
};
