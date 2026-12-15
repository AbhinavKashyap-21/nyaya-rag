import React from "react";
import { Check, Copy, ShieldCheck } from "lucide-react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import {
  BrowserFrame,
  CaptionBanner,
  MeshGradientBackdrop,
  SoftBlurIn,
} from "../components/MotionPrimitives";
import { NyayaLogo } from "../components/NyayaLogo";

const QUERY_TEXT =
  "What replaced Section 41 CrPC for arrest without warrant under current law?";

export const Scene2TemporalQuery: React.FC = () => {
  const frame = useCurrentFrame();

  // Typing animation: frames 12 -> 85
  const typedCount = Math.floor(
    interpolate(frame, [12, 84], [0, QUERY_TEXT.length], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }),
  );
  const visibleQuery = QUERY_TEXT.slice(0, typedCount);

  // Loading pipeline: frames 92 -> 130
  const showPipeline = frame >= 92 && frame < 130;
  // Grounded answer appears at frame 130
  const showAnswer = frame >= 130;
  // Inspector expands verbatim source at frame 185
  const expandedSource = frame >= 185;
  // Copy Pinpoint feedback at frame 245
  const copiedPinpoint = frame >= 245;

  const sceneOpacity = interpolate(frame, [0, 12, 315, 330], [0, 1, 1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill style={{ opacity: sceneOpacity }}>
      <MeshGradientBackdrop />

      <AbsoluteFill
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "center",
          paddingBottom: 42,
        }}
      >
        <BrowserFrame>
          {/* App TopBar */}
          <div
            style={{
              height: 62,
              padding: "0 28px",
              borderBottom: "1px solid #1E293B",
              background: "#0B1019",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
            }}
          >
            <NyayaLogo compact />
            <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
              <span
                style={{
                  padding: "5px 12px",
                  borderRadius: 999,
                  background: "rgba(16,185,129,0.12)",
                  border: "1px solid rgba(16,185,129,0.35)",
                  color: "#34D399",
                  fontFamily: "'JetBrains Mono', monospace",
                  fontSize: 12,
                }}
              >
                ● 3,202 chunks indexed
              </span>
              <span
                style={{
                  padding: "5px 12px",
                  borderRadius: 8,
                  border: "1px solid #2C374B",
                  color: "#CBD5E1",
                  fontSize: 13,
                }}
              >
                Crosswalk
              </span>
              <span
                style={{
                  padding: "5px 12px",
                  borderRadius: 8,
                  border: "1px solid #2C374B",
                  color: "#CBD5E1",
                  fontSize: 13,
                }}
              >
                Run Evals
              </span>
            </div>
          </div>

          {/* 2-Column Main Workbench */}
          <div
            style={{
              display: "grid",
              gridTemplateColumns: "1.2fr 0.85fr",
              gap: 24,
              padding: 28,
              height: "calc(100% - 62px)",
              background: "#0D131E",
            }}
          >
            {/* Left: Composer + Grounded Answer */}
            <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
              {/* Query Composer */}
              <div
                style={{
                  padding: 18,
                  borderRadius: 14,
                  background: "#111927",
                  border: "1px solid #253347",
                  display: "flex",
                  flexDirection: "column",
                  gap: 14,
                }}
              >
                <div
                  style={{
                    minHeight: 54,
                    fontFamily: "Inter, system-ui, sans-serif",
                    fontSize: 18,
                    lineHeight: 1.5,
                    color: "#F8FAFC",
                  }}
                >
                  {visibleQuery}
                  {frame < 92 && (
                    <span style={{ color: "#E2C044", fontWeight: 700 }}>|</span>
                  )}
                </div>

                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                    borderTop: "1px solid #1E293B",
                    paddingTop: 12,
                  }}
                >
                  <div style={{ display: "flex", gap: 8 }}>
                    {["Research", "IRAC Brief", "Moot Pack"].map((mode, idx) => (
                      <span
                        key={mode}
                        style={{
                          padding: "5px 12px",
                          borderRadius: 999,
                          fontSize: 12,
                          fontWeight: 600,
                          background: idx === 0 ? "#E2C044" : "#182234",
                          color: idx === 0 ? "#0B1019" : "#94A3B8",
                        }}
                      >
                        {mode}
                      </span>
                    ))}
                  </div>
                  <div
                    style={{
                      padding: "7px 16px",
                      borderRadius: 9,
                      background: frame >= 86 && frame < 95 ? "#FDE68A" : "#E2C044",
                      color: "#0B1019",
                      fontWeight: 700,
                      fontSize: 13,
                      transform:
                        frame >= 86 && frame < 94 ? "scale(0.96)" : "scale(1)",
                    }}
                  >
                    Research ↑
                  </div>
                </div>
              </div>

              {showPipeline && (
                <SoftBlurIn delay={0} duration={14}>
                  <div
                    style={{
                      padding: "16px 20px",
                      borderRadius: 12,
                      background: "#111927",
                      border: "1px solid rgba(226,192,68,0.4)",
                      color: "#E2C044",
                      fontFamily: "'JetBrains Mono', monospace",
                      fontSize: 13,
                    }}
                  >
                    Hybrid RRF + Rerank → ADK Multi-Hop Synthesis → Entailment Verifier…
                  </div>
                </SoftBlurIn>
              )}

              {showAnswer && (
                <SoftBlurIn delay={0} duration={18}>
                  <div
                    style={{
                      padding: 22,
                      borderRadius: 14,
                      background: "#111927",
                      border: "1px solid rgba(16,185,129,0.4)",
                      display: "flex",
                      flexDirection: "column",
                      gap: 14,
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                      }}
                    >
                      <span
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 7,
                          padding: "5px 12px",
                          borderRadius: 999,
                          background: "rgba(16,185,129,0.14)",
                          border: "1px solid rgba(16,185,129,0.45)",
                          color: "#34D399",
                          fontSize: 13,
                          fontWeight: 600,
                        }}
                      >
                        <ShieldCheck size={15} />
                        Verified Grounded
                      </span>
                      <span
                        style={{
                          padding: "4px 10px",
                          borderRadius: 999,
                          background: "rgba(226,192,68,0.12)",
                          border: "1px solid rgba(226,192,68,0.35)",
                          color: "#FDE68A",
                          fontSize: 12,
                        }}
                      >
                        Replaces CrPC 1973 s. 41
                      </span>
                    </div>

                    <p
                      style={{
                        margin: 0,
                        fontFamily: "Inter, system-ui, sans-serif",
                        fontSize: 16,
                        lineHeight: 1.65,
                        color: "#E2E8F0",
                      }}
                    >
                      Under current Indian criminal procedure, Section 41 of the
                      repealed CrPC 1973 has been replaced by{" "}
                      <strong style={{ color: "#F8FAFC" }}>
                        Section 35 of the Bharatiya Nagarik Suraksha Sanhita
                        (BNSS), 2023
                      </strong>{" "}
                      <span
                        style={{
                          display: "inline-block",
                          padding: "2px 8px",
                          borderRadius: 6,
                          background: "rgba(226,192,68,0.18)",
                          border: "1px solid rgba(226,192,68,0.5)",
                          color: "#FDE68A",
                          fontSize: 13,
                          fontWeight: 600,
                        }}
                      >
                        BNSS s. 35(1)
                      </span>
                      . For offences punishable with imprisonment up to seven
                      years, a police officer must first issue a written notice
                      of appearance rather than arresting automatically{" "}
                      <span
                        style={{
                          display: "inline-block",
                          padding: "2px 8px",
                          borderRadius: 6,
                          background: "rgba(59,130,246,0.14)",
                          border: "1px solid rgba(59,130,246,0.35)",
                          color: "#93C5FD",
                          fontSize: 13,
                          fontWeight: 600,
                        }}
                      >
                        BNSS s. 35(3)
                      </span>
                      .
                    </p>
                  </div>
                </SoftBlurIn>
              )}
            </div>

            {/* Right: Cited Authorities Inspector */}
            <div
              style={{
                padding: 20,
                borderRadius: 14,
                background: "#111927",
                border: "1px solid #253347",
                display: "flex",
                flexDirection: "column",
                gap: 14,
              }}
            >
              <div
                style={{
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "space-between",
                }}
              >
                <span
                  style={{
                    fontSize: 12,
                    fontWeight: 700,
                    letterSpacing: "0.08em",
                    textTransform: "uppercase",
                    color: "#94A3B8",
                  }}
                >
                  Inspector · Authorities
                </span>
                <span
                  style={{
                    padding: "4px 10px",
                    borderRadius: 999,
                    background: "#182234",
                    color: "#CBD5E1",
                    fontSize: 12,
                  }}
                >
                  {showAnswer ? "2 cited" : "Waiting"}
                </span>
              </div>

              {showAnswer && (
                <SoftBlurIn delay={8} duration={18}>
                  <div
                    style={{
                      padding: 16,
                      borderRadius: 12,
                      background: "#0D1420",
                      border: "1px solid rgba(226,192,68,0.5)",
                      display: "flex",
                      flexDirection: "column",
                      gap: 10,
                    }}
                  >
                    <div
                      style={{
                        display: "flex",
                        alignItems: "center",
                        justifyContent: "space-between",
                      }}
                    >
                      <span
                        style={{
                          fontWeight: 700,
                          fontSize: 15,
                          color: "#FDE68A",
                        }}
                      >
                        BNSS s. 35(1)
                      </span>
                      <span
                        style={{
                          display: "inline-flex",
                          alignItems: "center",
                          gap: 5,
                          padding: "4px 10px",
                          borderRadius: 8,
                          background: copiedPinpoint
                            ? "rgba(16,185,129,0.18)"
                            : "#182234",
                          border: copiedPinpoint
                            ? "1px solid rgba(16,185,129,0.5)"
                            : "1px solid #2C374B",
                          color: copiedPinpoint ? "#34D399" : "#E2E8F0",
                          fontSize: 12,
                          fontWeight: 600,
                        }}
                      >
                        {copiedPinpoint ? (
                          <>
                            <Check size={12} />
                            Copied pinpoint
                          </>
                        ) : (
                          <>
                            <Copy size={12} />
                            Copy Pinpoint
                          </>
                        )}
                      </span>
                    </div>

                    <div style={{ display: "flex", gap: 6 }}>
                      <span
                        style={{
                          padding: "2px 8px",
                          borderRadius: 999,
                          background: "rgba(16,185,129,0.14)",
                          color: "#34D399",
                          fontSize: 11,
                          fontWeight: 600,
                        }}
                      >
                        ACTIVE
                      </span>
                      <span
                        style={{
                          padding: "2px 8px",
                          borderRadius: 999,
                          background: "#182234",
                          color: "#94A3B8",
                          fontSize: 11,
                        }}
                      >
                        Replaces CrPC 1973 s. 41
                      </span>
                    </div>

                    {expandedSource && (
                      <div
                        style={{
                          marginTop: 4,
                          padding: 12,
                          borderRadius: 8,
                          background: "#0B1019",
                          border: "1px solid #1E293B",
                          fontSize: 13,
                          lineHeight: 1.55,
                          color: "#CBD5E1",
                        }}
                      >
                        “35. (1) Any police officer may without an order from a
                        Magistrate and without a warrant, arrest any person— (a)
                        who commits, in the presence of a police officer, a
                        cognizable offence; (b) against whom a reasonable
                        complaint has been made…”
                      </div>
                    )}
                  </div>
                </SoftBlurIn>
              )}
            </div>
          </div>
        </BrowserFrame>
      </AbsoluteFill>

      <CaptionBanner text="Temporal Transition · CrPC 1973 s. 41 → BNSS 2023 s. 35(1)" />
    </AbsoluteFill>
  );
};
