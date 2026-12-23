import { ArrowLeftRight, BookMarked, GraduationCap, MessageSquareText, Swords } from "lucide-react";

export type View = "ask" | "study" | "convert" | "drill" | "casebook";

export const VIEWS = [
  { id: "ask", label: "Ask", icon: MessageSquareText },
  { id: "study", label: "Study", icon: GraduationCap },
  { id: "convert", label: "Convert", icon: ArrowLeftRight },
  { id: "drill", label: "Drill", icon: Swords },
  { id: "casebook", label: "Casebook", icon: BookMarked },
] as const;

export function viewFromHash(hash: string): View {
  const name = hash.slice(1).split("/")[0];
  return VIEWS.find((v) => v.id === name)?.id ?? "ask";
}

interface ViewNavProps {
  view: View;
  savedCount: number;
  className?: string;
}

export function ViewNav({ view, savedCount, className = "" }: ViewNavProps) {
  return (
    <nav className={`view-nav ${className}`} aria-label="Main">
      {VIEWS.map(({ id, label, icon: Icon }) => (
        <a key={id} href={`#${id}`} aria-current={view === id ? "page" : undefined}>
          <Icon size={20} aria-hidden="true" />
          <span>{label}</span>
          {id === "casebook" && savedCount > 0 && <b>{savedCount}</b>}
        </a>
      ))}
    </nav>
  );
}
