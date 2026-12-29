import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { CaptionPhrase } from "../types";
import { FONT_SANS } from "../fonts";

export const EditorialSubtitles: React.FC<{ captions: CaptionPhrase[] }> = ({ captions }) => {
  const frame = useCurrentFrame();
  const active = captions.find((c) => frame >= c.startFrame && frame <= c.endFrame);
  if (!active || !active.words.length) {
    return null;
  }

  const isLightBg = active.theme === "light";

  return (
    <AbsoluteFill
      style={{
        justifyContent: "flex-end",
        alignItems: "center",
        paddingBottom: 335,
        paddingLeft: 56,
        paddingRight: 112,
        pointerEvents: "none",
        zIndex: 50,
      }}
    >
      <div
        style={{
          fontFamily: FONT_SANS,
          fontSize: 45,
          fontWeight: 800,
          lineHeight: 1.24,
          textAlign: "center",
          maxWidth: 910,
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: "8px 13px",
        }}
      >
        {active.words.map((w, idx) => {
          const isCurrent = frame >= w.startFrame && frame <= w.endFrame;
          return (
            <span
              key={`${w.startFrame}-${idx}`}
              style={{
                color: isLightBg ? "#111318" : isCurrent ? "#FFE047" : "#FFFFFF",
                backgroundColor: isLightBg && isCurrent ? "#FFE047" : "transparent",
                padding: isLightBg && isCurrent ? "1px 8px" : "0",
                borderRadius: 6,
                textShadow: isLightBg
                  ? "none"
                  : "0 3px 14px rgba(0,0,0,0.85), 0 1px 4px rgba(0,0,0,0.95)",
                transform: isCurrent ? "scale(1.06)" : "scale(1)",
                display: "inline-block",
              }}
            >
              {w.word}
            </span>
          );
        })}
      </div>
    </AbsoluteFill>
  );
};
