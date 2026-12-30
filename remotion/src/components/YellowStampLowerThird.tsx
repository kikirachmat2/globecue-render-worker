import React from "react";
import { Easing, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { FONT_DISPLAY, FONT_MONO } from "../fonts";

export const YellowStampLowerThird: React.FC<{
  title: string;
  sourceLine: string;
  stampStartFrame: number;
  stampEndFrame: number;
}> = ({ title, sourceLine, stampStartFrame, stampEndFrame }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();

  if (frame < stampStartFrame || frame > stampEndFrame + 2) {
    return null;
  }

  const localFrame = frame - stampStartFrame;

  // Smooth clip-path wipe-in from left + spring settle
  const enterProgress = spring({
    frame: localFrame,
    fps,
    config: { damping: 16, stiffness: 135 },
  });
  const wipeRightPct = interpolate(enterProgress, [0, 1], [100, 0]);
  const textOpacity = interpolate(localFrame, [4, 14], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  // Smooth slide-down + fade-out at end of Beat 3
  const exitStart = Math.max(20, stampEndFrame - 14);
  const exitProgress = interpolate(frame, [exitStart, stampEndFrame], [0, 1], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
    easing: Easing.in(Easing.cubic),
  });
  const translateY = interpolate(exitProgress, [0, 1], [0, 28]);
  const opacity = 1 - exitProgress;

  const cleanTitle = (title || "").trim();
  const displayTitle =
    cleanTitle.length > 68
      ? cleanTitle.slice(0, 65).replace(/\s+\S*$/, "") + "..."
      : cleanTitle;

  return (
    <div
      style={{
        position: "absolute",
        bottom: 770,
        left: 0,
        width: 912,
        zIndex: 35,
        opacity,
        transform: `translateY(${translateY}px)`,
        clipPath: `inset(0 ${wipeRightPct}% 0 0)`,
        boxShadow: "14px 22px 48px rgba(0, 0, 0, 0.48)",
      }}
    >
      <div
        style={{
          backgroundColor: "#FACC15",
          color: "#0B0D12",
          padding: "26px 44px 26px 64px",
          fontFamily: FONT_DISPLAY,
          fontSize: displayTitle.length > 48 ? 40 : displayTitle.length > 36 ? 44 : 48,
          fontWeight: 700,
          lineHeight: 1.12,
          letterSpacing: -1.0,
          textTransform: "uppercase",
        }}
      >
        <span style={{ opacity: textOpacity }}>{displayTitle}</span>
      </div>

      <div
        style={{
          backgroundColor: "#0B0D12",
          color: "#F8FAFC",
          padding: "14px 44px 14px 64px",
          fontFamily: FONT_MONO,
          fontSize: 25,
          fontWeight: 700,
          letterSpacing: 1.5,
          display: "inline-block",
        }}
      >
        <span style={{ color: "#FACC15", marginRight: 10 }}>▸</span>
        <span style={{ opacity: textOpacity }}>{sourceLine}</span>
      </div>
    </div>
  );
};
