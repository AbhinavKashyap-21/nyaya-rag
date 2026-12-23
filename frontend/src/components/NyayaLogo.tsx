interface NyayaLogoProps {
  compact?: boolean;
  className?: string;
}

/** Scales on a court-fee stamp, with the Nyaya wordmark. */
export function NyayaLogo({ compact = false, className = "" }: NyayaLogoProps) {
  return (
    <span className={`logo ${compact ? "logo--compact" : ""} ${className}`}>
      <svg viewBox="0 0 48 48" fill="none" aria-hidden="true">
        <rect width="48" height="48" rx="9" fill="var(--red)" />
        <rect
          x="4.5"
          y="4.5"
          width="39"
          height="39"
          rx="5.5"
          stroke="#fff"
          strokeOpacity=".45"
          strokeDasharray="1.5 2.6"
          strokeLinecap="round"
        />
        <g stroke="#fff" strokeWidth="2.3" strokeLinecap="round" strokeLinejoin="round">
          <path d="M13 16h22M24 12v23M17 35.500h14" />
          <path d="M14.500 16 10.500 26h8zM33.500 16l-4 10h8z" fill="#fff" fillOpacity=".22" />
        </g>
      </svg>
      <span className="logo-word">Nyaya</span>
    </span>
  );
}
