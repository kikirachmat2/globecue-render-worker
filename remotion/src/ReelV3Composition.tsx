import React from "react";
import {
  AbsoluteFill,
  Audio,
  Img,
  OffthreadVideo,
  Sequence,
  interpolate,
  staticFile,
  useCurrentFrame,
} from "remotion";
import { BeatItem, ReelV3Props } from "./types";
import { GlobeCueLogo } from "./components/GlobeCueLogo";
import { YellowStampLowerThird } from "./components/YellowStampLowerThird";
import { CenteredSubtitles } from "./components/CenteredSubtitles";

const BeatStage: React.FC<{ beat: BeatItem; isFirst: boolean }> = ({ beat, isFirst }) => {
  const frame = useCurrentFrame();
  const dur = Math.max(1, beat.durationInFrames);
  const style = beat.motionStyle || "punch_in";

  let transform = "scale(1.05)";
  if (style === "punch_in") {
    const s = interpolate(frame, [0, dur], [1.02, 1.16]);
    transform = `scale(${s})`;
  } else if (style === "zoom_out") {
    const s = interpolate(frame, [0, dur], [1.18, 1.03]);
    transform = `scale(${s})`;
  } else if (style === "pan_left") {
    const tx = interpolate(frame, [0, dur], [38, -38]);
    transform = `scale(1.18) translateX(${tx}px)`;
  } else if (style === "pan_right") {
    const tx = interpolate(frame, [0, dur], [-38, 38]);
    transform = `scale(1.18) translateX(${tx}px)`;
  }

  const flashOpacity = isFirst
    ? 0
    : interpolate(frame, [0, 3], [0.24, 0], { extrapolateRight: "clamp" });

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0D12" }}>
      {beat.kind === "photo" && beat.src ? (
        <Img
          src={staticFile(beat.src)}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            transform,
          }}
        />
      ) : beat.src ? (
        <OffthreadVideo
          src={staticFile(beat.src)}
          muted
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            transform,
          }}
        />
      ) : null}
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(11,13,18,0.42) 0%, rgba(11,13,18,0.0) 26%, rgba(11,13,18,0.12) 60%, rgba(11,13,18,0.82) 100%)",
        }}
      />
      {flashOpacity > 0 ? (
        <AbsoluteFill style={{ backgroundColor: "#FFFFFF", opacity: flashOpacity }} />
      ) : null}
    </AbsoluteFill>
  );
};

export const ReelV3Composition: React.FC<ReelV3Props> = ({
  title,
  sourceLine,
  audioSrc,
  stampStartFrame,
  stampEndFrame,
  beats,
  captions,
}) => {
  return (
    <>
      {audioSrc ? <Audio src={staticFile(audioSrc)} /> : null}
      {beats.map((beat, idx) => (
        <Sequence
          key={beat.id}
          from={beat.startFrame}
          durationInFrames={beat.durationInFrames}
        >
          <BeatStage beat={beat} isFirst={idx === 0} />
        </Sequence>
      ))}
      <GlobeCueLogo />
      <YellowStampLowerThird
        title={title}
        sourceLine={sourceLine}
        stampStartFrame={stampStartFrame}
        stampEndFrame={stampEndFrame}
      />
      <CenteredSubtitles captions={captions} />
    </>
  );
};
