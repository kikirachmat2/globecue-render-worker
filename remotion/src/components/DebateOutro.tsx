import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { loadFont as loadJakarta } from "@remotion/google-fonts/PlusJakartaSans";
import { getRubricColor } from "../types";

const { fontFamily: jakartaFamily } = loadJakarta("normal", { weights: ["400", "600", "700", "800"], subsets: ["latin"] });

interface DebateOutroProps {
  question: string;
  rubric: string;
  bgImage: string;
  is4x5: boolean;
}

export const DebateOutro: React.FC<DebateOutroProps> = ({ question, rubric, bgImage, is4x5 }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const pop = spring({ frame, fps, config: { damping: 15, stiffness: 120 } });
  const accent = getRubricColor(rubric);
  const resolvedSrc = bgImage.startsWith("http") || bgImage.startsWith("/") ? bgImage : staticFile(bgImage);

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0D12", fontFamily: jakartaFamily }}>
      <Img
        src={resolvedSrc}
        style={{
          width: "100%",
          height: "100%",
          objectFit: "cover",
          filter: "blur(10px) brightness(0.28)",
        }}
      />
      <AbsoluteFill
        style={{
          justifyContent: "center",
          alignItems: "center",
          padding: is4x5 ? "64px" : "240px 96px 440px 96px",
        }}
      >
        <div
          style={{
            opacity: pop,
            transform: `translateY(${interpolate(pop, [0, 1], [24, 0])}px)`,
            textAlign: "center",
            width: "100%",
            maxWidth: 840,
            margin: "0 auto",
          }}
        >
          <div style={{ color: accent, fontSize: 22, fontWeight: 900, letterSpacing: 2, marginBottom: 18 }}>
            YOUR TAKE? COMMENT BELOW
          </div>
          <div style={{ color: "#FFFFFF", fontSize: is4x5 ? 42 : 48, fontWeight: 900, lineHeight: 1.25, marginBottom: 28 }}>
            {question}
          </div>
          <div style={{ color: "#CBD5E1", fontSize: 22, fontWeight: 600, marginBottom: 38 }}>
            Follow @globecue • Full brief & data at globecue.tech
          </div>
          <div style={{ color: "#FFFFFF", fontSize: 38, fontWeight: 900 }}>
            GLOBECUE<span style={{ color: "#FACC15" }}>.</span>
          </div>
          <div style={{ color: "#FACC15", fontSize: 22, fontWeight: 700, marginTop: 8 }}>globecue.tech</div>
        </div>
      </AbsoluteFill>
    </AbsoluteFill>
  );
};
