import React from "react";
import { ReelV2Props } from "./types";
import { BroadcastChrome } from "./components/BroadcastChrome";
import { HeroPhotoStage } from "./components/HeroPhotoStage";

export const CoverV2Composition: React.FC<ReelV2Props> = ({
  category,
  sourceName,
  scenes,
}) => {
  const firstScene = scenes[0];
  return (
    <BroadcastChrome
      category={category}
      sourceName={sourceName}
      sceneCount={scenes.length || 6}
      activeSceneIndex={0}
    >
      {firstScene ? <HeroPhotoStage scene={firstScene} category={category} /> : null}
    </BroadcastChrome>
  );
};
