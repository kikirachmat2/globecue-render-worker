import React from "react";
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { MotionType, OrientationType } from "../types";

interface PhotoStageProps {
  src: string;
  focalPoint?: [number, number];
  motion?: MotionType;
  durationFrames: number;
  orientation?: OrientationType;
  aspectRatio?: number;
  backdropUrl?: string;
  hasOverlayStat?: boolean;
  is4x5?: boolean;
  isGraphic?: boolean;
  courtesy?: string;
}

const resolveAsset = (u: string) =>
  u.startsWith("http") || u.startsWith("/") ? u : staticFile(u);

export const PhotoStage: React.FC<PhotoStageProps> = ({
  src,
  focalPoint = [50, 35],
  motion = "zoom_in",
  durationFrames,
}) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationFrames)));
  const resolvedSrc = resolveAsset(src);

  const fx = Math.min(100, Math.max(0, focalPoint?.[0] ?? 50));
  const fy = Math.min(80, Math.max(0, focalPoint?.[1] ?? 35));

  let scale = 1.02;
  let tx = 0;
  if (motion === "zoom_in") scale = interpolate(progress, [0, 1], [1.0, 1.05]);
  else if (motion === "zoom_out") scale = interpolate(progress, [0, 1], [1.05, 1.0]);
  else if (motion === "pan_left") {
    scale = 1.04;
    tx = interpolate(progress, [0, 1], [8, -8]);
  } else if (motion === "pan_right") {
    scale = 1.04;
    tx = interpolate(progress, [0, 1], [-8, 8]);
  }

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0D12", overflow: "hidden" }}>
      <Img
        src={resolvedSrc}
        style={{
          width,
          height,
          objectFit: "cover",
          objectPosition: `${fx}% ${fy}%`,
          transform: `scale(${scale}) translateX(${tx}px)`,
          filter: "contrast(1.04) saturate(1.04)",
        }}
      />
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(11,13,18,0.50) 0%, rgba(11,13,18,0.06) 28%, rgba(11,13,18,0.24) 60%, rgba(11,13,18,0.88) 100%)",
        }}
      />
    </AbsoluteFill>
  );
};
