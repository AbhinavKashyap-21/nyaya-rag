import React from "react";
import { ShieldAlert } from "lucide-react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import {
  BrowserFrame,
  CaptionBanner,
  MeshGradientBackdrop,
  SoftBlurIn,
} from "../components/MotionPrimitives";
import { NyayaLogo } from "../components/NyayaLogo";

const QUERY_TEXT = "What does Section 999 of BNS prescribe?";

export const Scene4Abstention: React.FC = () => {
  const frame = useCurrentFrame();

  const typedCount = Math.floor(
    interpolate(frame, [10, 65], [0, QUERY_TEXT.length], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
    }),
  );
  const visibleQuery = QUERY_TEXT.slice(0, typedCount);
  const showAbstention = frame >= 86;

  const sceneOpacity = interpolate(frame, [0, 12, 285, 300], [0, 1, 1, 0], {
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
          </div>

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
            <div style={{ display: "flex", flexDirection: "column", gap: 18 }}>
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
                    minHeight: 46,
                    fontSize: 19,
                    color: "#F8FAFC",
                  }}
                >
                  {visibleQuery}
                  {frame < 75 && <span style={{ color: "#E2C044" }}>|</span>}
                </div>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "flex-end",
                    borderTop: "1px solid #1E293B",
                    paddingTop: 12,
                  }}
                >
                  <span
                    style={{
                      padding: "7px 16px",
                      borderRadius: 9,
                      background: "#E2C044",
                      color: "#0B1019",
                      fontWeight: 700,
                      fontSize: 13,
                    }}
                  >
                    Research ↑
                  </span>
                </div>
              </div>

              {showAbstention && (
                <SoftBlurIn delay={0} duration={18}>
                  <div
                    style={{
                      padding: 24,
                      borderRadius: 14,
                      background: "#111927",
                      border: "1px solid rgba(245,158,11,0.5)",
                      display: "flex",
                      flexDirection: "column",
                      gap: 16,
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
                          gap: 8,
                          padding: "6px 14px",
                          borderRadius: 999,
                          background: "rgba(245,158,11,0.14)",
                          border: "1px solid rgba(245,158,11,0.45)",
                          color: "#FBBF24",
                          fontSize: 13,
                          fontWeight: 700,
                        }}
                      >
                        <ShieldAlert size={15} />
                        Abstained · Zero-Hallucination Guard
                      </span>
                      <span
                        style={{
                          padding: "4px 10px",
                          borderRadius: 999,
                          background: "rgba(244,63,94,0.14)",
                          border: "1px solid rgba(244,63,94,0.35)",
                          color: "#FDA4AF",
                          fontFamily: "'JetBrains Mono', monospace",
                          fontSize: 12,
                        }}
                      >
                        NO_CORPUS_MATCH
                      </span>
                    </div>

                    <p
                      style={{
                        margin: 0,
                        fontSize: 17,
                        lineHeight: 1.6,
                        color: "#E2E8F0",
                      }}
                    >
                      I cannot provide a verified legal answer because the
                      retrieved corpus does not contain authoritative, active
                      provisions or precedent supporting this query.
                    </p>

                    <div
                      style={{
                        padding: 14,
                        borderRadius: 10,
                        background: "rgba(245,158,11,0.08)",
                        border: "1px solid rgba(245,158,11,0.28)",
                        color: "#FDE68A",
                        fontSize: 14,
                      }}
                    >
                      <strong>Guardrail Triggered:</strong> No relevant
                      authorities found for “Section 999 BNS” — abstained
                      instead of fabricating a statutory provision.
                    </div>
                  </div>
                </SoftBlurIn>
              )}
            </div>

            {/* Right Inspector */}
            <div
              style={{
                padding: 20,
                borderRadius: 14,
                background: "#111927",
                border: "1px solid #253347",
                display: "flex",
                flexDirection: "column",
                gap: 16,
              }}
            >
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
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
                  Inspector · Trace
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
                  0 cited
                </span>
              </div>

              {showAbstention && (
                <SoftBlurIn delay={6} duration={18}>
                  <div
                    style={{
                      padding: 18,
                      borderRadius: 12,
                      background: "#0D1420",
                      border: "1px solid rgba(244,63,94,0.35)",
                      display: "flex",
                      flexDirection: "column",
                      gap: 12,
                    }}
                  >
                    <span
                      style={{
                        alignSelf: "flex-start",
                        padding: "5px 12px",
                        borderRadius: 999,
                        background: "rgba(244,63,94,0.14)",
                        color: "#FDA4AF",
                        fontSize: 12,
                        fontWeight: 600,
                      }}
                    >
                      0 grounded citations · Hallucination prevented
                    </span>
                    <p
                      style={{
                        margin: 0,
                        fontSize: 14,
                        lineHeight: 1.55,
                        color: "#94A3B8",
                      }}
                    >
                      Fail-closed verification halted synthesis before any
                      ungrounded section number could be asserted.
                    </p>
                  </div>
                </SoftBlurIn>
              )}
            </div>
          </div>
        </BrowserFrame>
      </AbsoluteFill>

      <CaptionBanner text="Fail-closed entailment verification. Zero fabricated sections." />
    </AbsoluteFill>
  );
};
