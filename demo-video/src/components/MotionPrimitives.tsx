import React from "react";
import { interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";

export const SoftBlurIn: React.FC<{
  children: React.ReactNode;
  delay?: number;
  duration?: number;
  yOffset?: number;
}> = ({ children, delay = 0, duration = 22, yOffset = 18 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  const progress = spring({
    frame: frame - delay,
    fps,
    config: { damping: 18, stiffness: 110, mass: 0.9 },
    durationInFrames: duration,
  });

  const opacity = interpolate(frame - delay, [0, duration * 0.65], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const blur = interpolate(progress, [0, 1], [12, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const translateY = interpolate(progress, [0, 1], [yOffset, 0], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  return (
    <div
      style={{
        opacity,
        filter: `blur(${blur}px)`,
        transform: `translateY(${translateY}px)`,
      }}
    >
      {children}
    </div>
  );
};

export const MeshGradientBackdrop: React.FC = () => {
  const frame = useCurrentFrame();
  const driftX = Math.sin(frame / 75) * 40;
  const driftY = Math.cos(frame / 90) * 28;

  return (
    <div
      style={{
        position: "absolute",
        inset: 0,
        backgroundColor: "#0B1019",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          position: "absolute",
          width: 980,
          height: 980,
          left: 470 + driftX,
          top: -220 + driftY,
          borderRadius: "9999px",
          background:
            "radial-gradient(circle, rgba(226,192,68,0.14) 0%, rgba(226,192,68,0.03) 45%, transparent 72%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          width: 820,
          height: 820,
          right: -140 - driftX * 0.6,
          bottom: -240 - driftY * 0.6,
          borderRadius: "9999px",
          background:
            "radial-gradient(circle, rgba(16,185,129,0.09) 0%, rgba(30,41,59,0.16) 50%, transparent 75%)",
        }}
      />
      <div
        style={{
          position: "absolute",
          inset: 0,
          backgroundImage:
            "radial-gradient(rgba(148,163,184,0.09) 1px, transparent 1px)",
          backgroundSize: "32px 32px",
          opacity: 0.45,
        }}
      />
    </div>
  );
};

export const BrowserFrame: React.FC<{
  children: React.ReactNode;
  url?: string;
}> = ({ children, url = "http://localhost:5173" }) => {
  return (
    <div
      style={{
        width: 1720,
        height: 900,
        borderRadius: 18,
        background: "#0F1622",
        border: "1px solid #233044",
        boxShadow: "0 36px 90px rgba(0,0,0,0.65)",
        display: "flex",
        flexDirection: "column",
        overflow: "hidden",
      }}
    >
      <div
        style={{
          height: 46,
          background: "#0B1019",
          borderBottom: "1px solid #1E293B",
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          padding: "0 18px",
        }}
      >
        <div style={{ display: "flex", gap: 8 }}>
          <span
            style={{
              width: 12,
              height: 12,
              borderRadius: "999px",
              background: "#EF4444",
              opacity: 0.8,
            }}
          />
          <span
            style={{
              width: 12,
              height: 12,
              borderRadius: "999px",
              background: "#F59E0B",
              opacity: 0.8,
            }}
          />
          <span
            style={{
              width: 12,
              height: 12,
              borderRadius: "999px",
              background: "#10B981",
              opacity: 0.8,
            }}
          />
        </div>
        <div
          style={{
            padding: "5px 22px",
            borderRadius: 8,
            background: "#131C2B",
            border: "1px solid #243247",
            color: "#94A3B8",
            fontFamily: "'JetBrains Mono', monospace",
            fontSize: 13,
          }}
        >
          {url}
        </div>
        <div style={{ width: 64 }} />
      </div>
      <div style={{ flex: 1, position: "relative", overflow: "hidden" }}>
        {children}
      </div>
    </div>
  );
};

export const CaptionBanner: React.FC<{
  text: string;
  delay?: number;
}> = ({ text, delay = 8 }) => {
  return (
    <div
      style={{
        position: "absolute",
        bottom: 28,
        left: 0,
        right: 0,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
      }}
    >
      <SoftBlurIn delay={delay} duration={20} yOffset={12}>
        <div
          style={{
            padding: "12px 26px",
            borderRadius: 999,
            background: "rgba(11, 16, 25, 0.92)",
            border: "1px solid rgba(226, 192, 68, 0.45)",
            boxShadow: "0 12px 32px rgba(0, 0, 0, 0.55)",
            color: "#F8FAFC",
            fontFamily: "Inter, system-ui, sans-serif",
            fontSize: 21,
            fontWeight: 600,
            letterSpacing: "-0.01em",
          }}
        >
          {text}
        </div>
      </SoftBlurIn>
    </div>
  );
};
