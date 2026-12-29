import React from "react";
import { Composition } from "remotion";
import { ReelV2Composition } from "./ReelV2Composition";
import { CoverV2Composition } from "./CoverV2Composition";
import { ReelV2Props } from "./types";

const defaultProps: ReelV2Props = {
  title: "Global Markets Shift Toward Clean Grid Infrastructure",
  category: "economy",
  sourceName: "GlobeCue",
  totalFrames: 180,
  fps: 30,
  audioSrc: "",
  scenes: [
    {
      id: "s1_hook",
      visualType: "hero_photo",
      eyebrow: "ECONOMY",
      headline: "Global Markets Shift Toward Clean Grid Infrastructure",
      displayText: "Major utilities are accelerating grid storage upgrades.",
      narration: "Major utilities are accelerating grid storage upgrades.",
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
        id="GlobeCueReelV2"
        component={ReelV2Composition}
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
        id="GlobeCueCoverV2"
        component={CoverV2Composition}
        durationInFrames={1}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={defaultProps}
      />
    </>
  );
};
