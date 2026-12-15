import { useEffect, useState } from "react";

import { NyayaLogo } from "./NyayaLogo";

const INTRO_SEEN_KEY = "nyaya_intro_seen_v1";
const MIN_REVEAL_MS = 1200;
const FADE_DURATION_MS = 340;

interface OpeningSplashProps {
  backendReady: boolean;
}

function hasSeenIntro(): boolean {
  try {
    return sessionStorage.getItem(INTRO_SEEN_KEY) === "1";
  } catch {
    return false;
  }
}

export function OpeningSplash({ backendReady }: OpeningSplashProps) {
  const [alreadySeen] = useState(hasSeenIntro);
  const [minElapsed, setMinElapsed] = useState(false);
  const [isFadingOut, setIsFadingOut] = useState(false);
  const [unmounted, setUnmounted] = useState(alreadySeen);

  useEffect(() => {
    if (alreadySeen) return;
    const timer = window.setTimeout(() => {
      setMinElapsed(true);
    }, MIN_REVEAL_MS);
    return () => window.clearTimeout(timer);
  }, [alreadySeen]);

  useEffect(() => {
    if (alreadySeen || !minElapsed || !backendReady || isFadingOut) return;

    try {
      sessionStorage.setItem(INTRO_SEEN_KEY, "1");
    } catch {
      // ignore storage errors
    }

    setIsFadingOut(true);
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const fadeDelay = prefersReduced ? 40 : FADE_DURATION_MS;
    const unmountTimer = window.setTimeout(() => {
      setUnmounted(true);
    }, fadeDelay);

    return () => window.clearTimeout(unmountTimer);
  }, [alreadySeen, minElapsed, backendReady, isFadingOut]);

  if (unmounted) return null;

  const isColdStartWait = minElapsed && !backendReady;
  const statusCaption = isColdStartWait
    ? "Waking server & verifying statutory index…"
    : "BNS · BNSS · BSA · Supreme Court Precedent";

  return (
    <div
      className={`opening-splash ${isFadingOut ? "opening-splash--fading" : ""}`}
      role="status"
      aria-live="polite"
      aria-label="Loading Nyaya-RAG workbench"
    >
      <div className="opening-splash-inner">
        <NyayaLogo tone="dark" />

        <div className="opening-splash-progress-track" aria-hidden="true">
          <div
            className={`opening-splash-progress-bar ${
              isColdStartWait ? "opening-splash-progress-bar--indeterminate" : ""
            }`}
          />
        </div>

        <p className="opening-splash-caption">{statusCaption}</p>
      </div>
    </div>
  );
}
