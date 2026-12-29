import React from "react";
import { Audio, Sequence, staticFile } from "remotion";
import { ReelV3Props } from "./types";
import { Watermark } from "./components/Watermark";
import { EditorialSubtitles } from "./components/EditorialSubtitles";
import { NewspaperHookStage } from "./components/NewspaperHookStage";
import { BrollFullStage } from "./components/BrollFullStage";
import { SplitEditorialStage } from "./components/SplitEditorialStage";
import { CartographicMapStage } from "./components/CartographicMapStage";
import { DataOverlayStage } from "./components/DataOverlayStage";
import { PaperQuoteStage } from "./components/PaperQuoteStage";

export const ReelV3Composition: React.FC<ReelV3Props> = ({
  category,
  audioSrc,
  beats,
  captions,
}) => {
  return (
    <>
      {audioSrc ? <Audio src={staticFile(audioSrc)} /> : null}

      {beats.map((beat) => (
        <Sequence
          key={beat.id}
          from={beat.startFrame}
          durationInFrames={beat.durationInFrames}
        >
          {beat.visualType === "newspaper_hook" ? (
            <NewspaperHookStage beat={beat} category={category} />
          ) : beat.visualType === "split_editorial" ? (
            <SplitEditorialStage beat={beat} />
          ) : beat.visualType === "map_zoom" ? (
            <CartographicMapStage beat={beat} />
          ) : beat.visualType === "data_overlay" ? (
            <DataOverlayStage beat={beat} category={category} />
          ) : beat.visualType === "paper_quote" ? (
            <PaperQuoteStage beat={beat} category={category} />
          ) : (
            <BrollFullStage beat={beat} />
          )}
          <Watermark theme={beat.theme} />
        </Sequence>
      ))}

      {/* Global root-timeline subtitles (never resets inside Sequence) */}
      <EditorialSubtitles captions={captions} />
    </>
  );
};
