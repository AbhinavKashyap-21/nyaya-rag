import React from "react";
import { AbsoluteFill, Sequence } from "remotion";
import { Scene1BrandReveal } from "./scenes/Scene1BrandReveal";
import { Scene2TemporalQuery } from "./scenes/Scene2TemporalQuery";
import { Scene3Crosswalk } from "./scenes/Scene3Crosswalk";
import { Scene4Abstention } from "./scenes/Scene4Abstention";
import { Scene5EvalAndOutro } from "./scenes/Scene5EvalAndOutro";

export const NyayaDemoVideo: React.FC = () => {
  return (
    <AbsoluteFill style={{ backgroundColor: "#0B1019" }}>
      <Sequence durationInFrames={150}>
        <Scene1BrandReveal />
      </Sequence>
      <Sequence from={150} durationInFrames={330}>
        <Scene2TemporalQuery />
      </Sequence>
      <Sequence from={480} durationInFrames={300}>
        <Scene3Crosswalk />
      </Sequence>
      <Sequence from={780} durationInFrames={300}>
        <Scene4Abstention />
      </Sequence>
      <Sequence from={1080} durationInFrames={270}>
        <Scene5EvalAndOutro />
      </Sequence>
    </AbsoluteFill>
  );
};
