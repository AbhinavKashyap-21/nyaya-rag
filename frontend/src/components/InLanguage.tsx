import { Languages } from "lucide-react";
import { useEffect, useRef, useState } from "react";

import { useStoredState } from "../hooks/useStoredState";
import { parseAnswerSegments } from "../lib/chunkParser";
import { translateText } from "../lib/studyApi";
import { formatShortCitation } from "../utils/citations";

const LANGUAGES = [
  ["hi", "हिन्दी"],
  ["bn", "বাংলা"],
  ["mr", "मराठी"],
  ["te", "తెలుగు"],
  ["ta", "தமிழ்"],
  ["gu", "ગુજરાતી"],
  ["ur", "اردو"],
  ["kn", "ಕನ್ನಡ"],
  ["or", "ଓଡ଼ିଆ"],
  ["ml", "മലയാളം"],
  ["pa", "ਪੰਜਾਬੀ"],
] as const;

const MAX_CHARS = 7500;
const isString = (value: unknown): value is string => typeof value === "string";
const cache = new Map<string, string>();

/** Shows the text again in the student's language. The English above it stays the authority. */
export function InLanguage({ text }: { text: string }) {
  const [language, setLanguage] = useStoredState("nyaya-language", "hi", isString);
  const [shown, setShown] = useState<{ language: string; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abortRef = useRef<AbortController | null>(null);

  useEffect(() => {
    setShown(null);
    setError(null);
    setBusy(false);
    return () => abortRef.current?.abort();
  }, [text]);

  const translate = async (code: string) => {
    const source = text.slice(0, MAX_CHARS);
    const key = `${code}|${source}`;
    const known = cache.get(key);
    setError(null);
    if (known !== undefined) {
      setShown({ language: code, text: known });
      return;
    }
    abortRef.current?.abort();
    const controller = new AbortController();
    abortRef.current = controller;
    setBusy(true);
    try {
      const result = await translateText(source, code, controller.signal);
      cache.set(key, result.text);
      setShown({ language: code, text: result.text });
    } catch (err) {
      if (!controller.signal.aborted) setError(err instanceof Error ? err.message : "That didn’t work.");
    } finally {
      if (abortRef.current === controller) setBusy(false);
    }
  };

  return (
    <div className="in-language">
      <div className="in-language-pick">
        <Languages size={18} aria-hidden="true" />
        <select
          aria-label="Language"
          value={language}
          onChange={(e) => {
            setLanguage(e.target.value);
            setShown(null);
          }}
        >
          {LANGUAGES.map(([code, name]) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </select>
        <button type="button" className="tool" disabled={busy} onClick={() => void translate(language)}>
          {busy ? "Translating" : "Translate"}
        </button>
      </div>
      {error !== null && (
        <p className="study-note" role="alert">
          {error}
        </p>
      )}
      {shown !== null && (
        <div className="in-language-text">
          <p lang={shown.language} dir={shown.language === "ur" ? "rtl" : "ltr"}>
            {parseAnswerSegments(shown.text).map((s, i) =>
              s.type === "text" ? s.content.replace(/\*\*/g, "") : <b key={i}>{formatShortCitation(s.chunkId)}</b>,
            )}
          </p>
          <small>Machine translation, for study only. The English text is the law.</small>
        </div>
      )}
    </div>
  );
}
