import "./index.css";
import React from "react";
import { Composition } from "remotion";
import { NyayaDemoVideo } from "./Composition";
import { NyayaLiveDemoVideo } from "./scenes/SceneLiveRecording";
import { FILM_FRAMES, NyayaFilm } from "./scenes/NyayaFilm";

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="NyayaDemoVideo"
        component={NyayaDemoVideo}
        durationInFrames={1350}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="NyayaLiveDemoVideo"
        component={NyayaLiveDemoVideo}
        durationInFrames={1545}
        fps={30}
        width={1920}
        height={1080}
      />
      <Composition
        id="NyayaFilm"
        component={NyayaFilm}
        durationInFrames={FILM_FRAMES}
        fps={30}
        width={1920}
        height={1080}
      />
    </>
  );
};
