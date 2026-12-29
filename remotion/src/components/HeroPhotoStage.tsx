import React from "react";
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame } from "remotion";
import { ReelScene } from "../types";
import { getAccent } from "./BroadcastChrome";

export const HeroPhotoStage: React.FC<{
  scene: ReelScene;
  category: string;
  reverseMotion?: boolean;
}> = ({ scene, category, reverseMotion = false }) => {
  const frame = useCurrentFrame();
  const dur = Math.max(1, scene.durationInFrames);
  const accent = getAccent(category);
  const isLandscape = (scene.aspectRatio || 1.77) > 1.15;
  const scale = reverseMotion
    ? interpolate(frame, [0, dur], [1.06, 1.0])
    : interpolate(frame, [0, dur], [1.0, 1.06]);
  const src = scene.imageSrc ? staticFile(scene.imageSrc) : "";

  return (
    <AbsoluteFill>
      {src ? (
        isLandscape ? (
          <>
            <AbsoluteFill style={{ overflow: "hidden" }}>
              <Img
                src={src}
                style={{
                  width: "100%",
                  height: "100%",
                  objectFit: "cover",
                  filter: "blur(28px) brightness(0.38)",
                  transform: "scale(1.15)",
                }}
              />
            </AbsoluteFill>
            <div
              style={{
                position: "absolute",
                top: 230,
                left: 52,
                right: 52,
                height: 610,
                borderRadius: 28,
                overflow: "hidden",
                border: `2px solid rgba(255,255,255,0.18)`,
                boxShadow: "0 28px 64px rgba(0,0,0,0.55)",
                background: "#0F172A",
              }}
            >
              <Img
                src={src}
                style={{
                  width: "100%",
                  height: "100%",
                  objectFit: "contain",
                  transform: `scale(${scale})`,
                }}
              />
            </div>
          </>
        ) : (
          <AbsoluteFill style={{ overflow: "hidden" }}>
            <Img
              src={src}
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
                  "linear-gradient(180deg, rgba(11,18,32,0.58) 0%, rgba(11,18,32,0.18) 38%, rgba(11,18,32,0.88) 78%, rgba(11,18,32,0.96) 100%)",
              }}
            />
          </AbsoluteFill>
        )
      ) : null}

      {/* Editorial headline overlay in safe zone */}
      <div
        style={{
          position: "absolute",
          top: isLandscape ? 880 : 860,
          left: 56,
          right: 108,
          background: "rgba(15, 23, 42, 0.86)",
          borderLeft: `8px solid ${accent}`,
          borderRadius: 20,
          padding: "30px 34px",
          boxShadow: "0 18px 40px rgba(0,0,0,0.45)",
        }}
      >
        <div
          style={{
            fontSize: 22,
            fontWeight: 800,
            letterSpacing: 1.8,
            color: accent,
            marginBottom: 12,
          }}
        >
          {scene.eyebrow}
        </div>
        <div
          style={{
            fontSize: scene.headline.length > 68 ? 42 : 48,
            fontWeight: 800,
            lineHeight: 1.18,
            color: "#FFFFFF",
          }}
        >
          {scene.headline}
        </div>
        {scene.credit ? (
          <div style={{ marginTop: 14, fontSize: 20, color: "#94A3B8", fontWeight: 500 }}>
            {scene.credit}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
