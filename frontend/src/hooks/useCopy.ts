import { useCallback, useEffect, useRef, useState } from "react";

/** Copies text and reports which control was used last, for a short confirmation. */
export function useCopy(): [copied: string | null, copy: (key: string, text: string) => void] {
  const [copied, setCopied] = useState<string | null>(null);
  const timer = useRef<number | undefined>(undefined);

  useEffect(() => () => window.clearTimeout(timer.current), []);

  const copy = useCallback((key: string, text: string) => {
    navigator.clipboard
      .writeText(text)
      .then(() => {
        setCopied(key);
        window.clearTimeout(timer.current);
        timer.current = window.setTimeout(() => setCopied(null), 1600);
      })
      .catch(() => setCopied(null));
  }, []);

  return [copied, copy];
}
