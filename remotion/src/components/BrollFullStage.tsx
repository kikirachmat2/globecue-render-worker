import React from "react";
import { AbsoluteFill, OffthreadVideo, interpolate, staticFile, useCurrentFrame } from "remotion";
import { BeatItem } from "../types";
import { FONT_MONO } from "../fonts";

export const BrollFullStage: React.FC<{ beat: BeatItem }> = ({ beat }) => {
  const frame = useCurrentFrame();
  const dur = Math.max(1, beat.durationInFrames);
  const scale = interpolate(frame, [0, dur], [1.0, 1.05]);

  return (
    <AbsoluteFill style={{ backgroundColor: "#111318" }}>
      {beat.videoSrc ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          <OffthreadVideo
            src={staticFile(beat.videoSrc)}
            muted
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: `scale(${scale})`,
            }}
          />
          <AbsoluteFill
            style={{
              background:
                "linear-gradient(180deg, rgba(17,19,24,0.32) 0%, rgba(17,19,24,0.0) 28%, rgba(17,19,24,0.08) 65%, rgba(17,19,24,0.78) 100%)",
            }}
          />
        </AbsoluteFill>
      ) : null}

      {beat.kicker ? (
        <div
          style={{
            position: "absolute",
            top: 106,
            right: 52,
            backgroundColor: "rgba(246, 243, 236, 0.92)",
            color: "#111318",
            fontFamily: FONT_MONO,
            fontSize: 19,
            fontWeight: 700,
            letterSpacing: 1.4,
            padding: "6px 14px",
            borderRadius: 4,
          }}
        >
          {beat.kicker.toUpperCase()}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};
