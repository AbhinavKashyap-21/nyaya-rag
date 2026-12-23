import { History, Moon, Search, Sun } from "lucide-react";
import type { ComponentProps } from "react";

import type { ThemeMode } from "../types/api";
import { CorpusStatus } from "./CorpusStatus";
import { NyayaLogo } from "./NyayaLogo";
import { ViewNav } from "./ViewNav";

interface HeaderProps {
  nav: ComponentProps<typeof ViewNav>;
  corpus: ComponentProps<typeof CorpusStatus>;
  theme: ThemeMode;
  onToggleTheme: () => void;
  onOpenPalette: () => void;
  onOpenHistory: () => void;
}

const isMac = typeof navigator !== "undefined" && /mac/i.test(navigator.userAgent);

export function Header({ nav, corpus, theme, onToggleTheme, onOpenPalette, onOpenHistory }: HeaderProps) {
  const themeLabel = theme === "light" ? "Use dark theme" : "Use light theme";
  return (
    <header className="header">
      <a href="#ask" className="header-logo" aria-label="Nyaya home">
        <NyayaLogo />
      </a>
      <ViewNav {...nav} className="header-nav" />
      <div className="header-tools">
        <CorpusStatus {...corpus} />
        <button type="button" className="search-btn" onClick={onOpenPalette} aria-label="Search">
          <Search size={18} aria-hidden="true" />
          <kbd>{isMac ? "⌘" : "Ctrl"} K</kbd>
        </button>
        <button type="button" className="icon-btn" onClick={onOpenHistory} aria-label="History" title="History">
          <History size={19} aria-hidden="true" />
        </button>
        <button type="button" className="icon-btn" onClick={onToggleTheme} aria-label={themeLabel} title={themeLabel}>
          {theme === "light" ? <Moon size={19} aria-hidden="true" /> : <Sun size={19} aria-hidden="true" />}
        </button>
      </div>
    </header>
  );
}
