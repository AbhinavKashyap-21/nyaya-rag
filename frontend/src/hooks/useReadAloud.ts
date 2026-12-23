import { useCallback, useEffect, useState } from "react";

const supported = typeof window !== "undefined" && "speechSynthesis" in window;

/** Reads text with the device's own voice, preferring Indian English. */
export function useReadAloud(text: string): {
  supported: boolean;
  speaking: boolean;
  toggle: () => void;
} {
  const [speaking, setSpeaking] = useState(false);

  useEffect(() => {
    return () => {
      if (supported) window.speechSynthesis.cancel();
      setSpeaking(false);
    };
  }, [text]);

  const toggle = useCallback(() => {
    if (!supported) return;
    window.speechSynthesis.cancel();
    if (speaking) {
      setSpeaking(false);
      return;
    }
    const spoken = text
      .replace(/\[[A-Z0-9_]+\]/g, "")
      .replace(/[#*_`]/g, "")
      .replace(/\bs\.\s*(?=\d)/g, "section ");
    // Chrome stops long utterances after about 15 seconds, so speak a sentence at a time.
    const sentences = spoken.match(/[^.!?\n]+[.!?]*/g)?.map((s) => s.trim()).filter(Boolean) ?? [];
    const voices = window.speechSynthesis.getVoices();
    const voice =
      voices.find((v) => v.lang === "en-IN") ?? voices.find((v) => v.lang.startsWith("en"));
    sentences.forEach((sentence, i) => {
      const utterance = new SpeechSynthesisUtterance(sentence);
      utterance.lang = "en-IN";
      if (voice !== undefined) utterance.voice = voice;
      if (i === sentences.length - 1) utterance.onend = () => setSpeaking(false);
      utterance.onerror = () => setSpeaking(false);
      window.speechSynthesis.speak(utterance);
    });
    setSpeaking(sentences.length > 0);
  }, [speaking, text]);

  return { supported, speaking, toggle };
}
