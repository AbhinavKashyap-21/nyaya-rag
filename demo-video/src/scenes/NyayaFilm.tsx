import React from "react";
import {
  AbsoluteFill,
  Easing,
  OffthreadVideo,
  Sequence,
  continueRender,
  delayRender,
  interpolate,
  staticFile,
  useCurrentFrame,
} from "remotion";

const FPS = 30;
const INK = "#0A1122";
const PAPER = "#EFE3CB";
const BRASS = "#D9AE55";
const SERIF = "Fraunces, Georgia, serif";
const EASE = Easing.bezier(0.22, 1, 0.36, 1);

// The same typeface as the intro, so the captions belong to it.
const fontHandle = delayRender("Loading Fraunces");
new FontFace(
  "Fraunces",
  "url(https://cdn.jsdelivr.net/fontsource/fonts/fraunces@latest/latin-500-normal.woff2)",
)
  .load()
  .then((face) => document.fonts.add(face))
  .catch(() => undefined)
  .finally(() => continueRender(fontHandle));

interface Cut {
  /** File in public/recordings, without its extension. */
  clip: string;
  /** Seconds into the recording. */
  from: number;
  to: number;
  rate: number;
}

interface Chapter {
  caption: string | null;
  cuts: readonly Cut[];
}

// The recordings are of the real app. A faster rate shortens typing and waiting.
export const CHAPTERS: readonly Chapter[] = [
  {
    caption: null,
    cuts: [
      { clip: "intro", from: 0.3, to: 6, rate: 1 },
      { clip: "intro", from: 6, to: 14.6, rate: 1.7 },
      { clip: "intro", from: 14.6, to: 20.2, rate: 1.1 },
    ],
  },
  {
    caption: "Ask in your own words. Read the exact section.",
    cuts: [
      { clip: "ask", from: 0.3, to: 9, rate: 1.8 },
      { clip: "ask", from: 9, to: 16.2, rate: 1 },
    ],
  },
  {
    caption: "The old Acts are here too, marked as repealed.",
    cuts: [{ clip: "old", from: 7.4, to: 12.8, rate: 1 }],
  },
  {
    caption: "Know the IPC number? See the new one, side by side.",
    cuts: [{ clip: "convert", from: 0.2, to: 8.6, rate: 1.15 }],
  },
  {
    caption: "Tick off what must be proved.",
    cuts: [{ clip: "ingredients", from: 0.2, to: 7.9, rate: 1.15 }],
  },
  {
    caption: "Every line of a case brief opens its paragraph.",
    cuts: [{ clip: "brief", from: 0.3, to: 7.4, rate: 0.95 }],
  },
  {
    caption: "Drill the new numbers until they stick.",
    cuts: [{ clip: "drill", from: 0.4, to: 8.6, rate: 1.3 }],
  },
];

const cutFrames = (cut: Cut) => Math.round(((cut.to - cut.from) / cut.rate) * FPS);
const chapterFrames = (chapter: Chapter) =>
  chapter.cuts.reduce((sum, cut) => sum + cutFrames(cut), 0);
const CLOSING = 5 * FPS;
export const FILM_FRAMES =
  CHAPTERS.reduce((sum, chapter) => sum + chapterFrames(chapter), 0) + CLOSING;

const Footage: React.FC<{ cuts: readonly Cut[] }> = ({ cuts }) => {
  let at = 0;
  return (
    <>
      {cuts.map((cut) => {
        const start = at;
        at += cutFrames(cut);
        return (
          <Sequence key={start} from={start} durationInFrames={cutFrames(cut)}>
            <OffthreadVideo
              muted
              src={staticFile(`recordings/${cut.clip}.mp4`)}
              trimBefore={Math.round(cut.from * FPS)}
              playbackRate={cut.rate}
              style={{ width: "100%", height: "100%" }}
            />
          </Sequence>
        );
      })}
    </>
  );
};

const Framed: React.FC<{ chapter: Chapter; caption: string; first: boolean }> = ({
  chapter,
  caption,
  first,
}) => {
  const frame = useCurrentFrame();
  const enter = interpolate(frame, [0, first ? 26 : 16], [0, 1], {
    extrapolateRight: "clamp",
    easing: EASE,
  });
  const words = interpolate(frame, [first ? 14 : 5, first ? 34 : 22], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: EASE,
  });
  // The first chapter shrinks out of the intro's full screen; the rest fade over the last one.
  const scale = first ? interpolate(enter, [0, 1], [1, 0.84]) : 0.84;
  return (
    <AbsoluteFill>
      <div
        style={{
          position: "absolute",
          inset: 0,
          opacity: first ? 1 : enter,
          transform: `translateY(${-54 * (first ? enter : 1)}px) scale(${scale})`,
          borderRadius: 20 * (first ? enter : 1),
          overflow: "hidden",
          boxShadow: "0 40px 110px rgba(0, 0, 0, 0.6)",
        }}
      >
        <Footage cuts={chapter.cuts} />
      </div>
      <div
        style={{
          position: "absolute",
          left: 0,
          right: 0,
          bottom: 42,
          textAlign: "center",
          fontFamily: SERIF,
          fontWeight: 500,
          fontSize: 50,
          letterSpacing: "-0.01em",
          color: PAPER,
          opacity: words,
          transform: `translateY(${(1 - words) * 14}px)`,
        }}
      >
        {caption}
      </div>
    </AbsoluteFill>
  );
};

const Closing: React.FC = () => {
  const frame = useCurrentFrame();
  const rise = (delay: number) => {
    const k = interpolate(frame, [delay, delay + 20], [0, 1], {
      extrapolateLeft: "clamp",
      extrapolateRight: "clamp",
      easing: EASE,
    });
    return { opacity: k, transform: `translateY(${(1 - k) * 16}px)` };
  };
  return (
    <AbsoluteFill
      style={{
        backgroundColor: INK,
        alignItems: "center",
        justifyContent: "center",
        textAlign: "center",
        fontFamily: SERIF,
        fontWeight: 500,
        color: PAPER,
      }}
    >
      <div style={{ fontSize: 150, letterSpacing: "0.08em", ...rise(2) }}>NYAYA</div>
      <div style={{ fontSize: 46, marginTop: 14, ...rise(9) }}>
        Indian criminal law, with its sources.
      </div>
      <div style={{ fontSize: 34, marginTop: 64, color: BRASS, ...rise(17) }}>
        github.com/AbhinavKashyap-21/nyaya-rag
      </div>
      <div style={{ position: "absolute", bottom: 64, fontSize: 28, opacity: 0.8 }}>
        A study aid, not legal advice. Verify every citation.
      </div>
    </AbsoluteFill>
  );
};

export const NyayaFilm: React.FC = () => {
  let at = 0;
  return (
    <AbsoluteFill style={{ backgroundColor: INK }}>
      {CHAPTERS.map((chapter, i) => {
        const start = at;
        at += chapterFrames(chapter);
        return (
          <Sequence key={start} from={start} durationInFrames={chapterFrames(chapter)}>
            {chapter.caption === null ? (
              <Footage cuts={chapter.cuts} />
            ) : (
              <Framed chapter={chapter} caption={chapter.caption} first={i === 1} />
            )}
          </Sequence>
        );
      })}
      <Sequence from={at} durationInFrames={CLOSING}>
        <Closing />
      </Sequence>
    </AbsoluteFill>
  );
};
