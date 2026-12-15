import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { MeshGradientBackdrop, SoftBlurIn } from "../components/MotionPrimitives";
import { NyayaLogo } from "../components/NyayaLogo";

export const Scene1BrandReveal: React.FC = () => {
  const frame = useCurrentFrame();

  const barScale = interpolate(frame, [12, 115], [0.06, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const fadeOut = interpolate(frame, [132, 150], [1, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill style={{ opacity: fadeOut }}>
      <MeshGradientBackdrop />

      <AbsoluteFill
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "center",
          justifyContent: "center",
          gap: 32,
          padding: 64,
        }}
      >
        <SoftBlurIn delay={4} duration={24}>
          <NyayaLogo scale={1.35} />
        </SoftBlurIn>

        <div
          style={{
            width: 340,
            height: 4,
            borderRadius: 999,
            background: "rgba(255,255,255,0.08)",
            overflow: "hidden",
          }}
        >
          <div
            style={{
              width: "100%",
              height: "100%",
              borderRadius: 999,
              background:
                "linear-gradient(90deg, #B68B1C 0%, #E2C044 50%, #FDE68A 100%)",
              transformOrigin: "left center",
              transform: `scaleX(${barScale})`,
            }}
          />
        </div>

        <SoftBlurIn delay={34} duration={24} yOffset={14}>
          <div
            style={{
              maxWidth: 1020,
              textAlign: "center",
              fontFamily: "Georgia, 'Times New Roman', serif",
              fontSize: 38,
              lineHeight: 1.32,
              fontWeight: 500,
              color: "#F1F5F9",
              letterSpacing: "-0.015em",
            }}
          >
            Indian Criminal Law Changed on{" "}
            <span style={{ color: "#E2C044" }}>July 1, 2024</span>.
            <br />
            <span style={{ color: "#94A3B8", fontSize: 32 }}>
              Generic LLMs Still Hallucinate.
            </span>
          </div>
        </SoftBlurIn>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
