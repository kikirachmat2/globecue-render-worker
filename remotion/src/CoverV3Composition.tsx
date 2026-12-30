import React from "react";
import { AbsoluteFill, Img, staticFile } from "remotion";
import { ReelV3Props } from "./types";
import { GlobeCueLogo } from "./components/GlobeCueLogo";
import { YellowStampLowerThird } from "./components/YellowStampLowerThird";

export const CoverV3Composition: React.FC<ReelV3Props> = ({
  title,
  sourceLine,
  beats,
}) => {
  const first = beats[0];
  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0D12" }}>
      {first && first.src ? (
        <Img
          src={staticFile(first.src)}
          style={{ width: "100%", height: "100%", objectFit: "cover" }}
        />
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
