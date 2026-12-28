import React from "react";
import { AbsoluteFill, OffthreadVideo, interpolate, staticFile, useCurrentFrame } from "remotion";
import { OrientationType } from "../types";

interface VideoStageProps {
  src: string;
  durationFrames: number;
  orientation?: OrientationType;
  aspectRatio?: number;
  backdropUrl?: string;
  hasOverlayStat?: boolean;
  is4x5?: boolean;
  courtesy?: string;
  focalPoint?: [number, number];
}

const resolveAsset = (u: string) =>
  u.startsWith("http") || u.startsWith("/") ? u : staticFile(u);

export const VideoStage: React.FC<VideoStageProps> = ({
  src,
  durationFrames,
  focalPoint = [50, 35],
}) => {
  const frame = useCurrentFrame();
  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationFrames)));
  const resolvedSrc = resolveAsset(src);
  const scale = interpolate(progress, [0, 1], [1.0, 1.03]);
  const fx = Math.min(100, Math.max(0, focalPoint?.[0] ?? 50));
  const fy = Math.min(80, Math.max(0, focalPoint?.[1] ?? 35));

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0D12", overflow: "hidden" }}>
      <OffthreadVideo
        src={resolvedSrc}
        muted
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          objectPosition: `${fx}% ${fy}%`,
          transform: `scale(${scale})`,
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
