import { useId } from "react";

interface NyayaLogoProps {
  compact?: boolean;
  tone?: "auto" | "dark";
  className?: string;
}

export function NyayaLogo({
  compact = false,
  tone = "auto",
  className = "",
}: NyayaLogoProps) {
  const uid = useId().replace(/:/g, "");
  const goldId = `nyayaGold-${uid}`;
  const cardBgId = `nyayaCardBg-${uid}`;
  const emblemSize = compact ? 32 : 42;
  const wordmarkColor = tone === "dark" ? "#F3F6FA" : "var(--ink, #F3F6FA)";
  const accentColor = tone === "dark" ? "#E2C044" : "#B68B1C";
  const subtitleColor = tone === "dark" ? "#94A3B8" : "var(--ink-muted, #94A3B8)";

  return (
    <div
      className={className}
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: compact ? "10px" : "12px",
        userSelect: "none",
        lineHeight: 1.15,
        flexShrink: 0,
      }}
    >
      <svg
        width={emblemSize}
        height={emblemSize}
        viewBox="0 0 48 48"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        aria-hidden="true"
        style={{
          width: `${emblemSize}px`,
          height: `${emblemSize}px`,
          minWidth: `${emblemSize}px`,
          flexShrink: 0,
          display: "block",
        }}
      >
        <defs>
          <linearGradient
            id={goldId}
            x1="8"
            y1="8"
            x2="40"
            y2="40"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="#FDE68A" />
            <stop offset="55%" stopColor="#E2C044" />
            <stop offset="100%" stopColor="#B68B1C" />
          </linearGradient>
          <linearGradient
            id={cardBgId}
            x1="0"
            y1="0"
            x2="48"
            y2="48"
            gradientUnits="userSpaceOnUse"
          >
            <stop offset="0%" stopColor="#0F1622" />
            <stop offset="100%" stopColor="#0B1019" />
          </linearGradient>
        </defs>

        <rect
          x="1.5"
          y="1.5"
          width="45"
          height="45"
          rx="11"
          fill={`url(#${cardBgId})`}
          stroke="#2C374B"
          strokeWidth="1.5"
        />

        {/* Top Beam */}
        <line
          x1="13"
          y1="15"
          x2="35"
          y2="15"
          stroke={`url(#${goldId})`}
          strokeWidth="2.2"
          strokeLinecap="round"
        />

        {/* Center Pillar */}
        <line
          x1="24"
          y1="15"
          x2="24"
          y2="34"
          stroke="#F3F6FA"
          strokeWidth="2"
          strokeLinecap="round"
        />

        {/* Left Scale Pan */}
        <path
          d="M15 15L11.5 23.5H18.5L15 15Z"
          stroke={`url(#${goldId})`}
          strokeWidth="1.75"
          strokeLinejoin="round"
        />

        {/* Right Scale Pan */}
        <path
          d="M33 15L29.5 23.5H36.5L33 15Z"
          stroke={`url(#${goldId})`}
          strokeWidth="1.75"
          strokeLinejoin="round"
        />

        {/* Base Pedestal */}
        <line
          x1="12"
          y1="35"
          x2="36"
          y2="35"
          stroke="#F3F6FA"
          strokeWidth="2.2"
          strokeLinecap="round"
        />

        {/* Grounded Citation Accent */}
        <circle
          cx="38.5"
          cy="9.5"
          r="3.5"
          fill="#E2C044"
          stroke="#0B1019"
          strokeWidth="1.5"
        />
      </svg>

      <div
        style={{
          display: "flex",
          flexDirection: "column",
          alignItems: "flex-start",
          gap: compact ? "0px" : "3px",
        }}
      >
        <span
          style={{
            fontFamily: "var(--font-serif)",
            fontSize: compact ? "16px" : "22px",
            fontWeight: 600,
            letterSpacing: "-0.02em",
            color: wordmarkColor,
            whiteSpace: "nowrap",
          }}
        >
          Nyaya<span style={{ color: accentColor }}>-RAG</span>
        </span>
        {!compact && (
          <span
            style={{
              fontSize: "11px",
              fontWeight: 500,
              letterSpacing: "0.06em",
              textTransform: "uppercase",
              color: subtitleColor,
              whiteSpace: "nowrap",
            }}
          >
            Citation-Grounded Indian Legal Research
          </span>
        )}
      </div>
    </div>
  );
}
