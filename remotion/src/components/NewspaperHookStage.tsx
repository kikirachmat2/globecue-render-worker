import React from "react";
import { AbsoluteFill, Img, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { BeatItem } from "../types";
import { FONT_MONO, FONT_SERIF } from "../fonts";
import { getCategoryAccent } from "./Watermark";

export const NewspaperHookStage: React.FC<{ beat: BeatItem; category: string }> = ({ beat, category }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const dur = Math.max(1, beat.durationInFrames);
  const accent = getCategoryAccent(category);

  const imgScale = interpolate(frame, [0, dur], [1.02, 1.1]);
  const cardIn = spring({ frame, fps, config: { damping: 14, stiffness: 140 } });
  const highlightSweep = interpolate(frame, [6, 26], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });
  const headline = beat.headline || "";
  const keyPhrase = (beat.highlightPhrase || "").trim();
  const idx = keyPhrase ? headline.toLowerCase().indexOf(keyPhrase.toLowerCase()) : -1;

  return (
    <AbsoluteFill style={{ backgroundColor: "#F6F3EC" }}>
      {beat.imageSrc ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          <Img
            src={staticFile(beat.imageSrc)}
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              filter: "brightness(0.95) contrast(1.06)",
              transform: `scale(${imgScale})`,
            }}
          />
          <AbsoluteFill
            style={{
              background:
                "linear-gradient(180deg, rgba(17,19,24,0.38) 0%, rgba(17,19,24,0.12) 36%, rgba(17,19,24,0.72) 100%)",
            }}
          />
        </AbsoluteFill>
      ) : null}

      {/* Crisp Magazine Paper Cutout */}
      <div
        style={{
          position: "absolute",
          top: 320,
          left: 52,
          right: 96,
          backgroundColor: "#F6F3EC",
          padding: "36px 38px 34px 38px",
          borderTop: `8px solid ${accent}`,
          boxShadow: "0 24px 60px rgba(0, 0, 0, 0.35)",
          transform: `translateY(${(1 - cardIn) * 32}px) rotate(${interpolate(cardIn, [0, 1], [-1.8, -0.5])}deg)`,
        }}
      >
        <div
          style={{
            fontFamily: FONT_MONO,
            fontSize: 20,
            fontWeight: 700,
            letterSpacing: 2.2,
            color: accent,
            marginBottom: 14,
          }}
        >
          {(beat.kicker || category || "BRIEFING").toUpperCase()}
        </div>

        <div
          style={{
            fontFamily: FONT_SERIF,
            fontSize: headline.length > 62 ? 44 : 50,
            fontWeight: 800,
            lineHeight: 1.15,
            color: "#111318",
          }}
        >
          {idx >= 0 ? (
            <>
              <span>{headline.slice(0, idx)}</span>
              <span style={{ position: "relative", display: "inline" }}>
                <span
                  style={{
                    position: "absolute",
                    left: -4,
                    right: -4,
                    bottom: 4,
                    height: "78%",
                    backgroundColor: "#FFE047",
                    width: `${highlightSweep}%`,
                    zIndex: 0,
                  }}
                />
                <span style={{ position: "relative", zIndex: 1 }}>
                  {headline.slice(idx, idx + keyPhrase.length)}
                </span>
              </span>
              <span>{headline.slice(idx + keyPhrase.length)}</span>
            </>
          ) : (
            headline
          )}
        </div>

        {beat.sourceTag ? (
          <div
            style={{
              marginTop: 18,
              fontFamily: FONT_MONO,
              fontSize: 19,
              color: "#4B5563",
              fontWeight: 500,
            }}
          >
            {beat.sourceTag}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
