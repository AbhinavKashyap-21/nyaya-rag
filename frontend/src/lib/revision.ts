import type { SectionMapping } from "./crosswalk";

/** Leitner boxes: each right answer waits longer, a wrong one starts over tomorrow. */
export interface CardState {
  box: number;
  /** Day number, counted in the student's own time zone. */
  due: number;
}
export type Schedule = Record<string, CardState>;

const WAIT_DAYS = [1, 3, 7, 16, 35, 90] as const;

export const dayNumber = (date: Date = new Date()): number =>
  Math.floor((date.getTime() - date.getTimezoneOffset() * 60_000) / 86_400_000);

export function isSchedule(value: unknown): value is Schedule {
  return (
    typeof value === "object" &&
    value !== null &&
    !Array.isArray(value) &&
    Object.values(value).every(
      (c: unknown) =>
        typeof c === "object" &&
        c !== null &&
        Number.isInteger((c as CardState).box) &&
        Number.isInteger((c as CardState).due),
    )
  );
}

export function answerCard(schedule: Schedule, key: string, right: boolean, today = dayNumber()): Schedule {
  const card = schedule[key];
  // Extra practice before a card is due shouldn't push it further away.
  if (right && card !== undefined && card.due > today) return schedule;
  const box = right ? Math.min((card?.box ?? -1) + 1, WAIT_DAYS.length - 1) : 0;
  return { ...schedule, [key]: { box, due: today + (WAIT_DAYS[box] ?? 1) } };
}

export function dueKeys(schedule: Schedule, mappings: readonly SectionMapping[], today = dayNumber()): string[] {
  return mappings
    .filter((m) => m.common && (schedule[m.key]?.due ?? Infinity) <= today)
    .sort((a, b) => (schedule[a.key]?.due ?? 0) - (schedule[b.key]?.due ?? 0))
    .map((m) => m.key);
}

/** Days until the next card is due, or null if nothing is scheduled. */
export function daysUntilNext(schedule: Schedule, today = dayNumber()): number | null {
  const waits = Object.values(schedule).map((c) => c.due - today).filter((d) => d > 0);
  return waits.length > 0 ? Math.min(...waits) : null;
}
