import React, { useId } from "react";

interface NyayaLogoProps {
  compact?: boolean;
  scale?: number;
}

export const NyayaLogo: React.FC<NyayaLogoProps> = ({
  compact = false,
  scale = 1,
}) => {
  const uid = useId().replace(/:/g, "");
  const goldId = `nyayaGold-${uid}`;
  const cardBgId = `nyayaCardBg-${uid}`;
  const emblemSize = (compact ? 36 : 64) * scale;

  return (
    <div
      style={{
        display: "inline-flex",
        alignItems: "center",
        gap: `${(compact ? 12 : 18) * scale}px`,
        userSelect: "none",
        lineHeight: 1.15,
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

        <line
          x1="13"
          y1="15"
          x2="35"
          y2="15"
          stroke={`url(#${goldId})`}
          strokeWidth="2.2"
          strokeLinecap="round"
        />

        <line
          x1="24"
          y1="15"
          x2="24"
          y2="34"
          stroke="#F3F6FA"
          strokeWidth="2"
          strokeLinecap="round"
        />

        <path
          d="M15 15L11.5 23.5H18.5L15 15Z"
          stroke={`url(#${goldId})`}
          strokeWidth="1.75"
          strokeLinejoin="round"
        />

        <path
          d="M33 15L29.5 23.5H36.5L33 15Z"
          stroke={`url(#${goldId})`}
          strokeWidth="1.75"
          strokeLinejoin="round"
        />

        <line
          x1="12"
          y1="35"
          x2="36"
          y2="35"
          stroke="#F3F6FA"
          strokeWidth="2.2"
          strokeLinecap="round"
        />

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
          gap: `${(compact ? 0 : 6) * scale}px`,
        }}
      >
        <span
          style={{
            fontFamily: "Georgia, 'Times New Roman', serif",
            fontSize: `${(compact ? 22 : 46) * scale}px`,
            fontWeight: 700,
            letterSpacing: "-0.02em",
            color: "#F3F6FA",
            whiteSpace: "nowrap",
          }}
        >
          Nyaya<span style={{ color: "#E2C044" }}>-RAG</span>
        </span>
        {!compact && (
          <span
            style={{
              fontFamily: "Inter, system-ui, sans-serif",
              fontSize: `${15 * scale}px`,
              fontWeight: 500,
              letterSpacing: "0.12em",
              textTransform: "uppercase",
              color: "#94A3B8",
              whiteSpace: "nowrap",
            }}
          >
            Citation-Grounded Indian Legal Research
          </span>
        )}
      </div>
    </div>
  );
};
