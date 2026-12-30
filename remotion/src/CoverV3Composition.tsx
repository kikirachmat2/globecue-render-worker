import React from "react";
import { AbsoluteFill, Img, OffthreadVideo, staticFile } from "remotion";
import { ReelV3Props } from "./types";
import { GlobeCueLogo } from "./components/GlobeCueLogo";
import { YellowStampLowerThird } from "./components/YellowStampLowerThird";

export const CoverV3Composition: React.FC<ReelV3Props> = ({
  title,
  stampTitle,
  sourceLine,
  beats,
}) => {
  const photoBeat = beats.find((b) => b.kind === "photo" && b.src) || beats[0];
  const framing = photoBeat?.framing || "full_bleed";
  const focusPct = Math.round(Math.max(0.05, Math.min(0.95, photoBeat?.focusX ?? 0.5)) * 100);
  const mediaStyle: React.CSSProperties =
    framing === "cinematic_fit"
      ? { width: "100%", height: "100%", objectFit: "contain" }
      : { width: "100%", height: "100%", objectFit: "cover", objectPosition: `${focusPct}% 50%` };

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0D12" }}>
      {framing === "cinematic_fit" && photoBeat?.backdropSrc ? (
        <Img
          src={staticFile(photoBeat.backdropSrc)}
          style={{ position: "absolute", inset: 0, width: "100%", height: "100%", objectFit: "cover" }}
        />
      ) : null}
      {photoBeat && photoBeat.src ? (
        photoBeat.kind === "photo" ? (
          <Img src={staticFile(photoBeat.src)} style={mediaStyle} />
        ) : (
          <OffthreadVideo src={staticFile(photoBeat.src)} muted style={mediaStyle} />
        )
      ) : null}
      <AbsoluteFill
        style={{
          background:
            "linear-gradient(180deg, rgba(11,13,18,0.42) 0%, rgba(11,13,18,0.0) 30%, rgba(11,13,18,0.75) 100%)",
        }}
      />
      <GlobeCueLogo />
      <YellowStampLowerThird
        title={stampTitle || title}
        sourceLine={sourceLine}
        stampStartFrame={0}
        stampEndFrame={999}
      />
    </AbsoluteFill>
  );
};
