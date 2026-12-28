import React from "react";
import { AbsoluteFill, Img, interpolate, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { loadFont as loadJakarta } from "@remotion/google-fonts/PlusJakartaSans";
import { getRubricColor } from "../types";

const { fontFamily: jakartaFamily } = loadJakarta("normal", { weights: ["400", "600", "700", "800"], subsets: ["latin"] });

interface CoverProps {
  headline: string;
  subcopy: string;
  rubric: string;
  category: string;
  credit: string;
  coverImage: string;
  is4x5: boolean;
  isAnimated?: boolean;
  coverFocalPoint?: [number, number];
}

export const CoverUnifiedV3: React.FC<CoverProps> = ({
  headline,
  subcopy,
  rubric,
  category,
  credit,
  coverImage,
  is4x5,
  isAnimated = false,
  coverFocalPoint = [50, 35],
}) => {
  const frame = useCurrentFrame();
  const { durationInFrames } = useVideoConfig();
  const accent = getRubricColor(rubric);
  const photoH = is4x5 ? 770 : 1020;
  const resolvedSrc = coverImage.startsWith("http") || coverImage.startsWith("/") ? coverImage : staticFile(coverImage);

  const scale = isAnimated ? interpolate(frame, [0, Math.max(1, durationInFrames)], [1.0, 1.05]) : 1.0;
  const fadeOut = isAnimated
    ? interpolate(frame, [Math.max(0, durationInFrames - 10), Math.max(1, durationInFrames)], [1, 0], { extrapolateLeft: "clamp", extrapolateRight: "clamp" })
    : 1;

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0D12", fontFamily: jakartaFamily, opacity: fadeOut }}>
      <div style={{ position: "relative", width: "100%", height: photoH, overflow: "hidden" }}>
        <Img
          src={resolvedSrc}
          style={{
            width: "100%",
            height: "100%",
            objectFit: "cover",
            objectPosition: `${Math.min(80, Math.max(20, coverFocalPoint?.[0] ?? 50))}% ${Math.min(48, Math.max(18, coverFocalPoint?.[1] ?? 35))}%`,
            transform: `scale(${scale})`,
          }}
        />
        <div
          style={{
            position: "absolute",
            inset: 0,
            background: "linear-gradient(180deg, rgba(11,13,18,0.55) 0%, rgba(11,13,18,0) 22%, rgba(11,13,18,0) 68%, #0B0D12 100%)",
          }}
        />
        <div
          style={{
            position: "absolute",
            top: is4x5 ? 44 : 180,
            left: 52,
            backgroundColor: accent,
            color: "#0B0D12",
            fontSize: 20,
            fontWeight: 900,
            padding: "10px 22px",
            borderRadius: 999,
          }}
        >
          {rubric.toUpperCase()}
        </div>
        <div
          style={{
            position: "absolute",
            bottom: 22,
            left: 52,
            color: "#BEC8D6",
            fontSize: 16,
            fontFamily: "monospace",
          }}
        >
          {category.toUpperCase()} · {credit}
        </div>
      </div>

      <div
        style={{
          flex: 1,
          padding: is4x5 ? "16px 52px 110px 52px" : "20px 56px 260px 56px",
          display: "flex",
          flexDirection: "column",
          justifyContent: "flex-start",
        }}
      >
        <div style={{ display: "flex", alignItems: "stretch" }}>
          <div style={{ width: 10, backgroundColor: accent, marginRight: 24, borderRadius: 2 }} />
          <div style={{ color: "#FFFFFF", fontSize: is4x5 ? 48 : 54, fontWeight: 900, lineHeight: 1.15 }}>
            {headline}
          </div>
        </div>
        <div style={{ color: "#CBD5E1", fontSize: is4x5 ? 26 : 29, lineHeight: 1.4, marginTop: 22, paddingLeft: 34 }}>
          {subcopy}
        </div>
      </div>

      <div
        style={{
          position: "absolute",
          bottom: is4x5 ? 32 : 160,
          left: 52,
          right: 52,
          borderTop: "2px solid #232C3E",
          paddingTop: 22,
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
        }}
      >
        <div style={{ color: "#FFFFFF", fontSize: 34, fontWeight: 900 }}>
          GLOBECUE<span style={{ color: "#FACC15" }}>.</span>
        </div>
        <div style={{ color: "#FACC15", fontSize: 24, fontWeight: 700 }}>globecue.tech</div>
      </div>
    </AbsoluteFill>
  );
};
