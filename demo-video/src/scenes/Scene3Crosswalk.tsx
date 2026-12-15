import React from "react";
import { ArrowLeftRight, ArrowRight } from "lucide-react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import {
  BrowserFrame,
  CaptionBanner,
  MeshGradientBackdrop,
  SoftBlurIn,
} from "../components/MotionPrimitives";
import { NyayaLogo } from "../components/NyayaLogo";

const MAPPINGS = [
  {
    group: "ipc_bns",
    legacy: "IPC 1860 · s. 302",
    active: "BNS 2023 · s. 103(1)",
    topic: "Punishment for murder",
  },
  {
    group: "ipc_bns",
    legacy: "IPC 1860 · s. 420",
    active: "BNS 2023 · s. 318(4)",
    topic: "Cheating and dishonestly inducing delivery of property",
  },
  {
    group: "crpc_bnss",
    legacy: "CrPC 1973 · s. 41",
    active: "BNSS 2023 · s. 35(1)",
    topic: "When police may arrest without warrant",
  },
  {
    group: "crpc_bnss",
    legacy: "CrPC 1973 · s. 438",
    active: "BNSS 2023 · s. 482",
    topic: "Direction for grant of bail to person apprehending arrest",
  },
  {
    group: "iea_bsa",
    legacy: "IEA 1872 · s. 65B(4)",
    active: "BSA 2023 · s. 63(4)",
    topic: "Admissibility of electronic records & certificate",
  },
];

export const Scene3Crosswalk: React.FC = () => {
  const frame = useCurrentFrame();

  // Filter animation: All (0-70) -> IPC -> BNS (70-140) -> CrPC -> BNSS (140-300)
  const activeChip =
    frame < 70 ? "all" : frame < 140 ? "ipc_bns" : "crpc_bnss";
  // Swap Direction toggles at frame 195
  const swapped = frame >= 195;

  const visibleRows = MAPPINGS.filter(
    (m) => activeChip === "all" || m.group === activeChip,
  );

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
          {/* Dimmed background workbench + centered CrosswalkModal */}
          <div
            style={{
              position: "absolute",
              inset: 0,
              background: "rgba(9, 13, 20, 0.85)",
              display: "flex",
              alignItems: "center",
              justifyContent: "center",
              padding: 36,
            }}
          >
            <SoftBlurIn delay={4} duration={18}>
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
                {/* Modal Header */}
                <div
                  style={{
                    padding: "18px 24px",
                    borderBottom: "1px solid #1E293B",
                    background: "#0B1019",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                  }}
                >
                  <div style={{ display: "flex", alignItems: "center", gap: 14 }}>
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
                        Criminal Law Crosswalk Explorer
                      </div>
                      <div style={{ fontSize: 13, color: "#94A3B8" }}>
                        Legacy IPC 1860 · CrPC 1973 · IEA 1872 ↔ Current BNS ·
                        BNSS · BSA 2023
                      </div>
                    </div>
                  </div>

                  <div
                    style={{
                      display: "inline-flex",
                      alignItems: "center",
                      gap: 7,
                      padding: "7px 14px",
                      borderRadius: 8,
                      background: swapped ? "#E2C044" : "#182234",
                      color: swapped ? "#0B1019" : "#E2E8F0",
                      border: "1px solid #2C374B",
                      fontSize: 13,
                      fontWeight: 600,
                    }}
                  >
                    <ArrowLeftRight size={14} />
                    {swapped ? "New → Old" : "Old → New"}
                  </div>
                </div>

                {/* Filter Bar */}
                <div
                  style={{
                    padding: "14px 24px",
                    borderBottom: "1px solid #1E293B",
                    background: "#0F1622",
                    display: "flex",
                    alignItems: "center",
                    justifyContent: "space-between",
                  }}
                >
                  <div style={{ display: "flex", gap: 8 }}>
                    {[
                      { id: "all", label: "All" },
                      {
                        id: "ipc_bns",
                        label: swapped ? "BNS → IPC" : "IPC → BNS",
                      },
                      {
                        id: "crpc_bnss",
                        label: swapped ? "BNSS → CrPC" : "CrPC → BNSS",
                      },
                      {
                        id: "iea_bsa",
                        label: swapped ? "BSA → IEA" : "IEA → BSA",
                      },
                    ].map((chip) => {
                      const active = activeChip === chip.id;
                      return (
                        <span
                          key={chip.id}
                          style={{
                            padding: "6px 14px",
                            borderRadius: 999,
                            fontSize: 13,
                            fontWeight: 600,
                            background: active ? "#E2C044" : "#182234",
                            color: active ? "#0B1019" : "#CBD5E1",
                          }}
                        >
                          {chip.label}
                        </span>
                      );
                    })}
                  </div>
                  <span style={{ fontSize: 13, color: "#94A3B8" }}>
                    {visibleRows.length} mappings
                  </span>
                </div>

                {/* Mapping Cards */}
                <div
                  style={{
                    padding: 20,
                    display: "flex",
                    flexDirection: "column",
                    gap: 12,
                  }}
                >
                  {visibleRows.map((row, idx) => {
                    const leftText = swapped ? row.active : row.legacy;
                    const rightText = swapped ? row.legacy : row.active;
                    const highlightBtn = frame >= 245 && idx === 0;
                    return (
                      <div
                        key={row.legacy}
                        style={{
                          padding: "14px 18px",
                          borderRadius: 12,
                          background: "#0D1420",
                          border: highlightBtn
                            ? "1px solid rgba(226,192,68,0.65)"
                            : "1px solid #1E293B",
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "space-between",
                          gap: 18,
                        }}
                      >
                        <div
                          style={{
                            display: "flex",
                            alignItems: "center",
                            gap: 16,
                            flex: 1,
                          }}
                        >
                          <span
                            style={{
                              padding: "5px 12px",
                              borderRadius: 999,
                              background: swapped
                                ? "rgba(16,185,129,0.14)"
                                : "rgba(244,63,94,0.14)",
                              color: swapped ? "#34D399" : "#FDA4AF",
                              fontSize: 13,
                              fontWeight: 600,
                              minWidth: 165,
                              textAlign: "center",
                            }}
                          >
                            {leftText}
                          </span>
                          <ArrowRight size={16} color="#64748B" />
                          <div style={{ display: "flex", flexDirection: "column", gap: 3 }}>
                            <span
                              style={{
                                padding: "5px 12px",
                                borderRadius: 999,
                                background: swapped
                                  ? "rgba(244,63,94,0.14)"
                                  : "rgba(16,185,129,0.14)",
                                color: swapped ? "#FDA4AF" : "#34D399",
                                fontSize: 13,
                                fontWeight: 600,
                                alignSelf: "flex-start",
                              }}
                            >
                              {rightText}
                            </span>
                            <span style={{ fontSize: 13, color: "#94A3B8" }}>
                              {row.topic}
                            </span>
                          </div>
                        </div>

                        <span
                          style={{
                            display: "inline-flex",
                            alignItems: "center",
                            gap: 6,
                            padding: "8px 14px",
                            borderRadius: 8,
                            background: highlightBtn ? "#E2C044" : "#182234",
                            color: highlightBtn ? "#0B1019" : "#E2E8F0",
                            fontSize: 13,
                            fontWeight: 600,
                          }}
                        >
                          Research Transition
                          <ArrowRight size={13} />
                        </span>
                      </div>
                    );
                  })}
                </div>
              </div>
            </SoftBlurIn>
          </div>
        </BrowserFrame>
      </AbsoluteFill>

      <CaptionBanner text="IPC 1860 · CrPC 1973 · IEA 1872 ↔ BNS · BNSS · BSA 2023." />
    </AbsoluteFill>
  );
};
