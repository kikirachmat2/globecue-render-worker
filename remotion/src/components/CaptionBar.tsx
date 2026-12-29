import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame } from "remotion";
import { CaptionChunk } from "../types";
import { getAccent } from "./BroadcastChrome";

export const CaptionBar: React.FC<{
  captions: CaptionChunk[];
  category: string;
}> = ({ captions, category }) => {
  const frame = useCurrentFrame();
  const accent = getAccent(category);
  const active = captions.find((c) => frame >= c.startFrame && frame <= c.endFrame);
  if (!active) {
    return null;
  }

  const fadeIn = interpolate(frame, [active.startFrame, active.startFrame + 3], [0.7, 1], {
    extrapolateRight: "clamp",
  });

  return (
    <AbsoluteFill
      style={{
        justifyContent: "flex-end",
        alignItems: "center",
        paddingBottom: 330,
        paddingLeft: 56,
        paddingRight: 108,
        pointerEvents: "none",
        zIndex: 25,
      }}
    >
      <div
        style={{
          opacity: fadeIn,
          background: "rgba(9, 14, 26, 0.9)",
          border: `2px solid ${accent}`,
          borderRadius: 18,
          padding: "16px 30px",
          boxShadow: "0 12px 32px rgba(0, 0, 0, 0.55)",
          textAlign: "center",
          maxWidth: 900,
        }}
      >
        <span
          style={{
            fontSize: 40,
            fontWeight: 800,
            color: "#FFFFFF",
            letterSpacing: 0.4,
            lineHeight: 1.25,
          }}
        >
          {active.text}
        </span>
      </div>
    </AbsoluteFill>
  );
};
