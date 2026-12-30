import React from "react";
import { useCurrentFrame } from "remotion";
import { CaptionPhrase } from "../types";
import { FONT_SANS } from "../fonts";

export const CenteredSubtitles: React.FC<{ captions: CaptionPhrase[] }> = ({ captions }) => {
  const frame = useCurrentFrame();
  const active = captions.find((c) => frame >= c.startFrame && frame <= c.endFrame);
  if (!active || !active.words.length) {
    return null;
  }

  return (
    <div
      style={{
        position: "absolute",
        top: 1212,
        left: 0,
        right: 0,
        paddingLeft: 96,
        paddingRight: 96,
        display: "flex",
        justifyContent: "center",
        pointerEvents: "none",
        zIndex: 50,
      }}
    >
      <div
        style={{
          fontFamily: FONT_SANS,
          fontSize: 46,
          fontWeight: 800,
          lineHeight: 1.26,
          textAlign: "center",
          maxWidth: 888,
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "center",
          gap: "10px 22px",
        }}
      >
        {active.words.map((w, idx) => {
          const isCurrent = frame >= w.startFrame && frame <= w.endFrame;
          return (
            <span
              key={`${w.startFrame}-${idx}`}
              style={{
                color: isCurrent ? "#FACC15" : "#FFFFFF",
                WebkitTextStroke: "2px rgba(11, 13, 18, 0.88)",
                paintOrder: "stroke fill",
                textShadow:
                  "0 4px 16px rgba(0, 0, 0, 0.92), 0 2px 6px rgba(0, 0, 0, 0.96)",
                transform: isCurrent ? "scale(1.03)" : "scale(1)",
                padding: "0 2px",
                display: "inline-block",
              }}
            >
              {w.word}
            </span>
          );
        })}
      </div>
    </div>
  );
};
