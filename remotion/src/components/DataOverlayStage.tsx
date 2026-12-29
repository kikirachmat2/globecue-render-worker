import React from "react";
import { AbsoluteFill, OffthreadVideo, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { BeatItem } from "../types";
import { FONT_MONO, FONT_SERIF } from "../fonts";
import { getCategoryAccent } from "./Watermark";

export const DataOverlayStage: React.FC<{ beat: BeatItem; category: string }> = ({ beat, category }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const accent = getCategoryAccent(category);
  const cardIn = spring({ frame, fps, config: { damping: 15, stiffness: 130 } });
  const barWidth = interpolate(frame, [5, 28], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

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
              filter: "brightness(0.72) contrast(1.08)",
            }}
          />
          <AbsoluteFill
            style={{
              background:
                "linear-gradient(180deg, rgba(17,19,24,0.35) 0%, rgba(17,19,24,0.18) 55%, rgba(17,19,24,0.82) 100%)",
            }}
          />
        </AbsoluteFill>
      ) : null}

      <div
        style={{
          position: "absolute",
          top: 290,
          left: 52,
          right: 96,
          backgroundColor: "rgba(246, 243, 236, 0.96)",
          padding: "36px 38px",
          borderTop: `8px solid ${accent}`,
          boxShadow: "0 24px 60px rgba(0,0,0,0.35)",
          transform: `translateY(${(1 - cardIn) * 28}px)`,
        }}
      >
        <div
          style={{
            fontFamily: FONT_MONO,
            fontSize: 20,
            fontWeight: 700,
            color: accent,
            letterSpacing: 2,
            marginBottom: 14,
          }}
        >
          {(beat.kicker || "KEY FIGURE").toUpperCase()}
        </div>

        <div
          style={{
            fontFamily: FONT_SERIF,
            fontSize: 78,
            fontWeight: 800,
            color: "#111318",
            lineHeight: 1.05,
            marginBottom: 18,
          }}
        >
          {beat.statValue || "2026"}
        </div>

        <div
          style={{
            height: 7,
            width: "100%",
            backgroundColor: "#E2E8F0",
            marginBottom: 18,
            overflow: "hidden",
          }}
        >
          <div style={{ height: "100%", width: `${barWidth}%`, backgroundColor: "#FFE047" }} />
        </div>

        <div
          style={{
            fontFamily: FONT_SERIF,
            fontSize: 34,
            fontWeight: 700,
            color: "#1E293B",
            lineHeight: 1.25,
          }}
        >
          {beat.statLabel || beat.headline || ""}
        </div>
      </div>
    </AbsoluteFill>
  );
};
