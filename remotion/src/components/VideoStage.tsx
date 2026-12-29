import React from "react";
import { AbsoluteFill, Img, OffthreadVideo, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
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
  orientation,
  aspectRatio,
  backdropUrl,
  is4x5 = false,
}) => {
  const frame = useCurrentFrame();
  const { width, height } = useVideoConfig();
  const progress = Math.min(1, Math.max(0, frame / Math.max(1, durationFrames)));
  const resolvedSrc = resolveAsset(src);
  const scale = interpolate(progress, [0, 1], [1.0, 1.04]);
  const fx = Math.min(100, Math.max(0, focalPoint?.[0] ?? 50));
  const fy = Math.min(80, Math.max(0, focalPoint?.[1] ?? 35));

  const isLandscapeFrame =
    orientation === "landscape" ||
    (typeof aspectRatio === "number" && aspectRatio > 1.25);

  if (isLandscapeFrame) {
    return (
      <AbsoluteFill style={{ backgroundColor: "#0B0D12", overflow: "hidden" }}>
        {backdropUrl ? (
          <Img
            src={resolveAsset(backdropUrl)}
            style={{
              width,
              height,
              objectFit: "cover",
              transform: "scale(1.15)",
              filter: "blur(26px) brightness(0.42) saturate(1.15)",
            }}
          />
        ) : (
          <OffthreadVideo
            src={resolvedSrc}
            muted
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              transform: "scale(1.15)",
              filter: "blur(26px) brightness(0.42) saturate(1.15)",
            }}
          />
        )}
        <AbsoluteFill
          style={{
            background:
              "linear-gradient(180deg, rgba(11,13,18,0.52) 0%, rgba(11,13,18,0.12) 28%, rgba(11,13,18,0.28) 60%, rgba(11,13,18,0.90) 100%)",
          }}
        />
        <div
          style={{
            position: "absolute",
            top: is4x5 ? 160 : 460,
            left: 32,
            width: width - 64,
            height: is4x5 ? 600 : 580,
            borderRadius: 20,
            overflow: "hidden",
            boxShadow: "0 24px 60px rgba(0,0,0,0.65)",
            border: "1px solid rgba(255,255,255,0.14)",
            backgroundColor: "#0B0D12",
          }}
        >
          <OffthreadVideo
            src={resolvedSrc}
            muted
            style={{
              width: "100%",
              height: "100%",
              objectFit: "contain",
              transform: `scale(${scale})`,
              filter: "contrast(1.04) saturate(1.04)",
            }}
          />
        </div>
      </AbsoluteFill>
    );
  }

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
