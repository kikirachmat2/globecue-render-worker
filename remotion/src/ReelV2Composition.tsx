import React from "react";
import { Audio, Sequence, staticFile } from "remotion";
import { ReelV2Props } from "./types";
import { BroadcastChrome } from "./components/BroadcastChrome";
import { HeroPhotoStage } from "./components/HeroPhotoStage";
import { BroadcastCardStage } from "./components/BroadcastCardStage";
import { CaptionBar } from "./components/CaptionBar";

export const ReelV2Composition: React.FC<ReelV2Props> = ({
  category,
  sourceName,
  audioSrc,
  scenes,
  captions,
}) => {
  return (
    <>
      {audioSrc ? <Audio src={staticFile(audioSrc)} /> : null}
      {scenes.map((scene, idx) => (
        <Sequence
          key={scene.id}
          from={scene.startFrame}
          durationInFrames={scene.durationInFrames}
        >
          <BroadcastChrome
            category={category}
            sourceName={sourceName}
            sceneCount={scenes.length}
            activeSceneIndex={idx}
          >
            {scene.visualType === "hero_photo" || scene.visualType === "inline_photo" ? (
              <HeroPhotoStage scene={scene} category={category} />
            ) : scene.visualType === "outro_photo" ? (
              <HeroPhotoStage scene={scene} category={category} reverseMotion />
            ) : (
              <BroadcastCardStage scene={scene} category={category} />
            )}
            <CaptionBar captions={captions} category={category} />
          </BroadcastChrome>
        </Sequence>
      ))}
    </>
  );
};
