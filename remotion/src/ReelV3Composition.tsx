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
  const framing = beat.framing || "full_bleed";
  const focusPct = Math.round(Math.max(0.05, Math.min(0.95, beat.focusX ?? 0.5)) * 100);

  let transform = "scale(1.04)";
  if (style === "punch_in") {
    transform = `scale(${interpolate(frame, [0, dur], [1.0, 1.09])})`;
  } else if (style === "zoom_out") {
    transform = `scale(${interpolate(frame, [0, dur], [1.09, 1.0])})`;
  } else if (style === "pan_left") {
    transform = `scale(1.08) translateX(${interpolate(frame, [0, dur], [18, -18])}px)`;
  } else if (style === "pan_right") {
    transform = `scale(1.08) translateX(${interpolate(frame, [0, dur], [-18, 18])}px)`;
  }

  const flashOpacity = isFirst
    ? 0
    : interpolate(frame, [0, 3], [0.2, 0], { extrapolateRight: "clamp" });

  const mediaStyle: React.CSSProperties =
    framing === "cinematic_fit"
      ? {
          width: "100%",
          height: "100%",
          objectFit: "contain",
          transform: `scale(${interpolate(frame, [0, dur], [1.0, 1.04])})`,
        }
      : {
          width: "100%",
          height: "100%",
          objectFit: "cover",
          objectPosition: `${focusPct}% 50%`,
          transform,
        };

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0D12" }}>
      {framing === "cinematic_fit" && beat.src ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          {beat.backdropSrc ? (
            <Img
              src={staticFile(beat.backdropSrc)}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
              }}
            />
          ) : beat.kind === "photo" ? (
            <Img
              src={staticFile(beat.src)}
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
                filter: "blur(26px) brightness(0.35)",
                transform: "scale(1.15)",
              }}
            />
          ) : (
            <OffthreadVideo
              src={staticFile(beat.src)}
              muted
              style={{
                width: "100%",
                height: "100%",
                objectFit: "cover",
                filter: "blur(26px) brightness(0.35)",
                transform: "scale(1.15)",
              }}
            />
          )}
        </AbsoluteFill>
      ) : null}

      {beat.kind === "photo" && beat.src ? (
        <Img src={staticFile(beat.src)} style={mediaStyle} />
      ) : beat.src ? (
        <OffthreadVideo src={staticFile(beat.src)} muted style={mediaStyle} />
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
  stampTitle,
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
        title={stampTitle || title}
        sourceLine={sourceLine}
        stampStartFrame={stampStartFrame}
        stampEndFrame={stampEndFrame}
      />
      <CenteredSubtitles captions={captions} />
    </>
  );
};
