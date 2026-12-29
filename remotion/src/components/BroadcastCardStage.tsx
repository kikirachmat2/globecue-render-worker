import React from "react";
import { AbsoluteFill, interpolate, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { ReelScene } from "../types";
import { getAccent } from "./BroadcastChrome";

export const BroadcastCardStage: React.FC<{
  scene: ReelScene;
  category: string;
}> = ({ scene, category }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const accent = getAccent(category);
  const entrance = spring({ frame, fps, config: { damping: 16, stiffness: 120 } });
  const driftScale = interpolate(frame, [0, Math.max(1, scene.durationInFrames)], [0.99, 1.03]);

  const isQuote = scene.visualType === "quote_card";
  const isData = scene.visualType === "data_card";
  const bodyLen = scene.displayText.length;
  const bodySize = bodyLen > 105 ? 38 : bodyLen > 75 ? 43 : 48;

  return (
    <AbsoluteFill
      style={{
        justifyContent: "center",
        paddingLeft: 56,
        paddingRight: 108,
        paddingTop: 160,
        paddingBottom: 380,
      }}
    >
      <div
        style={{
          transform: `translateY(${(1 - entrance) * 26}px) scale(${driftScale})`,
          opacity: interpolate(frame, [0, 8], [0.2, 1], { extrapolateRight: "clamp" }),
          background: "rgba(15, 23, 42, 0.84)",
          border: `2px solid rgba(148, 163, 184, 0.25)`,
          borderTop: `8px solid ${accent}`,
          borderRadius: 28,
          padding: "46px 42px",
          boxShadow: "0 26px 60px rgba(0, 0, 0, 0.45)",
        }}
      >
        <div
          style={{
            fontSize: 24,
            fontWeight: 800,
            letterSpacing: 2.2,
            color: accent,
            marginBottom: 20,
          }}
        >
          {scene.eyebrow}
        </div>

        {isData && scene.headline ? (
          <div
            style={{
              fontSize: 64,
              fontWeight: 900,
              lineHeight: 1.08,
              color: "#FFFFFF",
              marginBottom: 22,
            }}
          >
            {scene.headline}
          </div>
        ) : null}

        {isQuote ? (
          <div style={{ fontSize: 64, lineHeight: 0.8, color: accent, fontWeight: 900, marginBottom: 10 }}>
            &ldquo;
          </div>
        ) : null}

        <div
          style={{
            fontSize: bodySize,
            fontWeight: isQuote ? 600 : 700,
            fontStyle: isQuote ? "italic" : "normal",
            lineHeight: 1.32,
            color: "#F1F5F9",
          }}
        >
          {scene.displayText}
        </div>

        {scene.credit ? (
          <div style={{ marginTop: 26, fontSize: 24, color: "#94A3B8", fontWeight: 600 }}>
            {scene.credit}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
