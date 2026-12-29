import React from "react";
import { AbsoluteFill, interpolate, useCurrentFrame, useVideoConfig } from "remotion";

const CATEGORY_COLOR: Record<string, string> = {
  tech: "#38BDF8",
  economy: "#10B981",
  culture: "#A855F7",
  sports: "#F59E0B",
  world: "#EF4444",
};

export function getAccent(category: string): string {
  return CATEGORY_COLOR[category?.toLowerCase()] || "#38BDF8";
}

export const BroadcastChrome: React.FC<{
  category: string;
  sourceName: string;
  sceneCount: number;
  activeSceneIndex: number;
  children: React.ReactNode;
}> = ({ category, sourceName, sceneCount, activeSceneIndex, children }) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const accent = getAccent(category);
  const driftX = interpolate(frame, [0, Math.max(1, durationInFrames)], [-40, 40]);
  const driftY = interpolate(frame, [0, Math.max(1, durationInFrames)], [-25, 25]);

  return (
    <AbsoluteFill
      style={{
        background: "radial-gradient(circle at 30% 20%, #24385B 0%, #111B2E 58%, #0B1220 100%)",
        fontFamily: "'Inter', 'Helvetica Neue', Arial, sans-serif",
        color: "#F8FAFC",
        overflow: "hidden",
      }}
    >
      {/* Subtle animated broadcast grid & ambient glow */}
      <AbsoluteFill
        style={{
          backgroundImage:
            "radial-gradient(rgba(148, 163, 184, 0.14) 1px, transparent 1px)",
          backgroundSize: "38px 38px",
          transform: `translate(${driftX * 0.25}px, ${driftY * 0.25}px)`,
          opacity: 0.45,
        }}
      />
      <div
        style={{
          position: "absolute",
          width: 680,
          height: 680,
          borderRadius: "50%",
          background: accent,
          opacity: 0.11,
          filter: "blur(120px)",
          top: -120 + driftY,
          right: -180 + driftX,
        }}
      />

      {children}

      {/* Top safe-zone progress & brand bar */}
      <div
        style={{
          position: "absolute",
          top: 96,
          left: 56,
          right: 56,
          display: "flex",
          flexDirection: "column",
          gap: 16,
          zIndex: 30,
        }}
      >
        <div style={{ display: "flex", gap: 8 }}>
          {Array.from({ length: Math.max(1, sceneCount) }).map((_, i) => (
            <div
              key={i}
              style={{
                flex: 1,
                height: 5,
                borderRadius: 99,
                background: i <= activeSceneIndex ? accent : "rgba(255,255,255,0.22)",
              }}
            />
          ))}
        </div>
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
          <div style={{ display: "flex", alignItems: "center", gap: 12 }}>
            <div
              style={{
                width: 12,
                height: 12,
                borderRadius: "50%",
                background: accent,
                boxShadow: `0 0 12px ${accent}`,
              }}
            />
            <span style={{ fontSize: 26, fontWeight: 800, letterSpacing: 2.2 }}>GLOBECUE</span>
          </div>
          <span
            style={{
              fontSize: 21,
              fontWeight: 700,
              letterSpacing: 1.5,
              padding: "6px 18px",
              borderRadius: 99,
              background: "rgba(15, 23, 42, 0.72)",
              border: `1.5px solid ${accent}`,
              color: accent,
            }}
          >
            {(category || "WORLD").toUpperCase()}
          </span>
        </div>
      </div>

      {/* Bottom safe-zone attribution */}
      <div
        style={{
          position: "absolute",
          bottom: 245,
          left: 56,
          right: 110,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          fontSize: 22,
          color: "rgba(226, 232, 240, 0.78)",
          fontWeight: 600,
          zIndex: 30,
        }}
      >
        <span>globecue.tech</span>
        <span>Source: {sourceName || "GlobeCue"}</span>
      </div>
    </AbsoluteFill>
  );
};
