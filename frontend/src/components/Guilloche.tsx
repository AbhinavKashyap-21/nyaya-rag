interface GuillocheProps {
  className?: string;
}

/** Engraved rosette, the security pattern printed on Indian stamp paper. */
function rosette(radius: number, depth: number, petals: number, phase: number): string {
  const steps = 360;
  let d = "";
  for (let i = 0; i <= steps; i++) {
    const t = (i / steps) * Math.PI * 2;
    const r = radius * (1 + depth * Math.sin(petals * t + phase));
    d += `${i === 0 ? "M" : "L"}${(r * Math.cos(t)).toFixed(1)} ${(r * Math.sin(t)).toFixed(1)}`;
  }
  return `${d}Z`;
}

const BANDS = [
  { radius: 370, depth: 0.075, petals: 24, lines: 8 },
  { radius: 275, depth: 0.13, petals: 16, lines: 8 },
  { radius: 165, depth: 0.24, petals: 12, lines: 8 },
  { radius: 70, depth: 0.34, petals: 8, lines: 6 },
] as const;

const PATHS = BANDS.flatMap((band) =>
  Array.from({ length: band.lines }, (_, i) =>
    rosette(band.radius, band.depth, band.petals, (i / band.lines) * Math.PI * 2),
  ),
);

export function Guilloche({ className = "" }: GuillocheProps) {
  return (
    <svg
      className={`guilloche ${className}`}
      viewBox="-400 -400 800 800"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.1"
      aria-hidden="true"
    >
      {PATHS.map((d, i) => (
        <path key={i} d={d} />
      ))}
    </svg>
  );
}
