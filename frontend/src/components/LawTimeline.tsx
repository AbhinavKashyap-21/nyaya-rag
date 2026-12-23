import { Minus, Plus } from "lucide-react";
import type React from "react";

interface LawTimelineProps {
  year: number;
  includeRepealed: boolean;
  onYearChange: (year: number) => void;
  onIncludeRepealedChange: (value: boolean) => void;
}

export const FIRST_YEAR = 1860;
export const CURRENT_YEAR = new Date().getFullYear();
/** The Sanhitas were enacted in 2023 and took effect on 1 July 2024. */
export const SWITCH_YEAR = 2024;

const MARKS = [
  { year: 1860, label: "IPC" },
  { year: 1872, label: "Evidence Act" },
  { year: 1973, label: "CrPC" },
  { year: SWITCH_YEAR, label: "BNS, BNSS, BSA" },
] as const;

const position = (year: number): number =>
  ((year - FIRST_YEAR) / (CURRENT_YEAR - FIRST_YEAR)) * 100;

function describe(year: number): string {
  if (year > SWITCH_YEAR) return "BNS, BNSS and BSA are in force.";
  if (year === SWITCH_YEAR) return "The new codes took over on 1 July 2024.";
  if (year === 2023) return "The new codes were passed but not yet in force. IPC, CrPC and the Evidence Act applied.";
  if (year >= 1973) return "IPC, CrPC and the Evidence Act applied.";
  if (year >= 1872) return "IPC and the Evidence Act applied. The 1973 CrPC did not exist yet.";
  return "Only the IPC was on the books.";
}

export function LawTimeline({
  year,
  includeRepealed,
  onYearChange,
  onIncludeRepealedChange,
}: LawTimelineProps) {
  const step = (delta: number) =>
    onYearChange(Math.min(CURRENT_YEAR, Math.max(FIRST_YEAR, year + delta)));

  return (
    <div className={`timeline ${year < SWITCH_YEAR ? "timeline--past" : ""}`}>
      <div className="timeline-head">
        <label htmlFor="law-year">Law as it stood in</label>
        <div className="timeline-year">
          <button type="button" onClick={() => step(-1)} disabled={year <= FIRST_YEAR} aria-label="One year earlier">
            <Minus size={16} aria-hidden="true" />
          </button>
          <output htmlFor="law-year">{year}</output>
          <button type="button" onClick={() => step(1)} disabled={year >= CURRENT_YEAR} aria-label="One year later">
            <Plus size={16} aria-hidden="true" />
          </button>
        </div>
      </div>

      <div className="timeline-track">
        <input
          id="law-year"
          type="range"
          min={FIRST_YEAR}
          max={CURRENT_YEAR}
          value={year}
          onChange={(e) => onYearChange(Number(e.target.value))}
          style={{ "--at": `${position(year)}%`, "--switch": `${position(SWITCH_YEAR)}%` } as React.CSSProperties}
        />
        <div className="timeline-marks">
          {MARKS.map((mark) => (
            <button
              key={mark.year}
              type="button"
              style={{ left: `${position(mark.year)}%` }}
              data-year={mark.year}
              onClick={() => onYearChange(mark.year === SWITCH_YEAR ? CURRENT_YEAR : mark.year)}
            >
              {mark.label}
            </button>
          ))}
        </div>
      </div>

      <div className="timeline-foot">
        <p>{describe(year)}</p>
        <label className="switch">
          <input
            type="checkbox"
            checked={includeRepealed}
            onChange={(e) => onIncludeRepealedChange(e.target.checked)}
          />
          <span aria-hidden="true" />
          Search repealed law too
        </label>
      </div>
    </div>
  );
}
