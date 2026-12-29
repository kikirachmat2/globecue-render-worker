import React from "react";
import { Composition } from "remotion";
import { ReelV3Composition } from "./ReelV3Composition";
import { CoverV3Composition } from "./CoverV3Composition";
import { ReelV3Props } from "./types";

const defaultProps: ReelV3Props = {
  title: "Editorial Prototype",
  category: "tech",
  sourceName: "GlobeCue",
  totalFrames: 180,
  fps: 30,
  audioSrc: "",
  beats: [
    {
      id: "b1",
      visualType: "newspaper_hook",
      theme: "dark",
      narration: "Editorial prototype.",
      headline: "Editorial Prototype",
      startFrame: 0,
      durationInFrames: 180,
    },
  ],
  captions: [],
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="GlobeCueReelV3"
        component={ReelV3Composition}
        durationInFrames={180}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={defaultProps}
        calculateMetadata={({ props }) => ({
          durationInFrames: Math.max(60, Number(props.totalFrames || 180)),
          fps: Number(props.fps || 30),
        })}
      />
      <Composition
        id="GlobeCueCoverV3"
        component={CoverV3Composition}
        durationInFrames={1}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={defaultProps}
      />
    </>
  );
};
