import React from "react";
import { AbsoluteFill, Img, OffthreadVideo, interpolate, staticFile, useCurrentFrame } from "remotion";
import { BeatItem } from "../types";
import { FONT_MONO } from "../fonts";

export const SplitEditorialStage: React.FC<{ beat: BeatItem }> = ({ beat }) => {
  const frame = useCurrentFrame();
  const dur = Math.max(1, beat.durationInFrames);
  const photoScale = interpolate(frame, [0, dur], [1.0, 1.07]);
  const videoScale = interpolate(frame, [0, dur], [1.02, 1.0]);

  return (
    <AbsoluteFill style={{ backgroundColor: "#F6F3EC" }}>
      {/* Top 46%: Crisp News Photo */}
      <div
        style={{
          position: "absolute",
          top: 0,
          left: 0,
          right: 0,
          height: "46%",
          overflow: "hidden",
        }}
      >
        {beat.imageSrc ? (
          <Img
            src={staticFile(beat.imageSrc)}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${photoScale})`,
            }}
          />
        ) : null}
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "linear-gradient(180deg, rgba(17,19,24,0.35) 0%, rgba(17,19,24,0) 35%)",
          }}
        />
      </div>

      {/* Magazine Divider */}
      <div
        style={{
          position: "absolute",
          top: "46%",
          left: 0,
          right: 0,
          height: 8,
          backgroundColor: "#F6F3EC",
          zIndex: 10,
        }}
      />

      {/* Bottom 54%: Moving HD B-roll */}
      <div
        style={{
          position: "absolute",
          top: "46%",
          left: 0,
          right: 0,
          bottom: 0,
          overflow: "hidden",
        }}
      >
        {beat.videoSrc ? (
          <OffthreadVideo
            src={staticFile(beat.videoSrc)}
            muted
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${videoScale})`,
            }}
          />
        ) : null}
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "linear-gradient(180deg, rgba(17,19,24,0) 45%, rgba(17,19,24,0.78) 100%)",
          }}
        />
      </div>

      {beat.kicker ? (
        <div
          style={{
            position: "absolute",
            top: "calc(46% - 20px)",
            left: 52,
            zIndex: 15,
            backgroundColor: "#FFE047",
            color: "#111318",
            fontFamily: FONT_MONO,
            fontSize: 19,
            fontWeight: 700,
            letterSpacing: 1.5,
            padding: "5px 14px",
          }}
        >
          {beat.kicker.toUpperCase()}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
