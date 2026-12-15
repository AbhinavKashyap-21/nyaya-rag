import "./index.css";
import React from "react";
import { Composition } from "remotion";
import { NyayaDemoVideo } from "./Composition";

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
    </>
  );
};
