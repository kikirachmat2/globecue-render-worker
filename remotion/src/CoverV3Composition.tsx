import React from "react";
import { AbsoluteFill, Img, OffthreadVideo, staticFile } from "remotion";
import { ReelV3Props } from "./types";
import { GlobeCueLogo } from "./components/GlobeCueLogo";
import { YellowStampLowerThird } from "./components/YellowStampLowerThird";

export const CoverV3Composition: React.FC<ReelV3Props> = ({
  title,
  sourceLine,
  beats,
}) => {
  const photoBeat = beats.find((b) => b.kind === "photo" && b.src) || beats[0];
  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0D12" }}>
      {photoBeat && photoBeat.src ? (
        photoBeat.kind === "photo" ? (
          <Img
            src={staticFile(photoBeat.src)}
            style={{ width: "100%", height: "100%", objectFit: "cover" }}
          />
        ) : (
          <OffthreadVideo
            src={staticFile(photoBeat.src)}
            muted
            style={{ width: "100%", height: "100%", objectFit: "cover" }}
          />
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
        title={title}
        sourceLine={sourceLine}
        stampStartFrame={0}
        stampEndFrame={999}
      />
    </AbsoluteFill>
  );
};
