import React from "react";
import { AbsoluteFill, OffthreadVideo, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { BeatItem } from "../types";
import { FONT_MONO, FONT_SERIF } from "../fonts";
import { getCategoryAccent } from "./Watermark";

export const PaperQuoteStage: React.FC<{ beat: BeatItem; category: string }> = ({ beat, category }) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const accent = getCategoryAccent(category);
  const cardIn = spring({ frame, fps, config: { damping: 16, stiffness: 120 } });
  const highlightSweep = interpolate(frame, [6, 26], [0, 100], {
    extrapolateLeft: "clamp",
    extrapolateRight: "clamp",
  });

  const quote = beat.headline || beat.narration || "";
  const keyPhrase = (beat.highlightPhrase || "").trim();
  const idx = keyPhrase ? quote.toLowerCase().indexOf(keyPhrase.toLowerCase()) : -1;

  return (
    <AbsoluteFill style={{ backgroundColor: "#111318" }}>
      {beat.videoSrc ? (
        <AbsoluteFill style={{ overflow: "hidden" }}>
          <OffthreadVideo
            src={staticFile(beat.videoSrc)}
            muted
            style={{
              width: "100%",
              height: "100%",
              objectFit: "cover",
              filter: "brightness(0.65) blur(3px)",
              transform: "scale(1.06)",
            }}
          />
        </AbsoluteFill>
      ) : null}

      <div
        style={{
          position: "absolute",
          top: 310,
          left: 52,
          right: 96,
          backgroundColor: "#F6F3EC",
          padding: "40px 38px",
          borderLeft: `8px solid ${accent}`,
          boxShadow: "0 24px 60px rgba(0,0,0,0.38)",
          transform: `translateY(${(1 - cardIn) * 26}px) rotate(0.4deg)`,
        }}
      >
        <div
          style={{
            fontFamily: FONT_MONO,
            fontSize: 19,
            fontWeight: 700,
            color: accent,
            letterSpacing: 2,
            marginBottom: 16,
          }}
        >
          {(beat.kicker || "THE EVIDENCE").toUpperCase()}
        </div>

        <div
          style={{
            fontFamily: FONT_SERIF,
            fontSize: quote.length > 90 ? 36 : 42,
            fontWeight: 700,
            lineHeight: 1.25,
            color: "#111318",
          }}
        >
          &ldquo;
          {idx >= 0 ? (
            <>
              <span>{quote.slice(0, idx)}</span>
              <span style={{ position: "relative", display: "inline" }}>
                <span
                  style={{
                    position: "absolute",
                    left: -3,
                    right: -3,
                    bottom: 3,
                    height: "75%",
                    backgroundColor: "#FFE047",
                    width: `${highlightSweep}%`,
                    zIndex: 0,
                  }}
                />
                <span style={{ position: "relative", zIndex: 1 }}>
                  {quote.slice(idx, idx + keyPhrase.length)}
                </span>
              </span>
              <span>{quote.slice(idx + keyPhrase.length)}</span>
            </>
          ) : (
            quote
          )}
          &rdquo;
        </div>

        {beat.sourceTag ? (
          <div style={{ marginTop: 18, fontFamily: FONT_MONO, fontSize: 19, color: "#4B5563" }}>
            {beat.sourceTag}
          </div>
        ) : null}
      </div>
    </AbsoluteFill>
  );
};
