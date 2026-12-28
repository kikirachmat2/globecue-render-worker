import React from "react";
import { AbsoluteFill, spring, useCurrentFrame, useVideoConfig } from "remotion";
import { loadFont as loadJakarta } from "@remotion/google-fonts/PlusJakartaSans";
import { loadFont as loadMono } from "@remotion/google-fonts/JetBrainsMono";
import { StoryBeat, SubtitleChunk, getRubricColor } from "../types";

const { fontFamily: jakartaFamily } = loadJakarta("normal", { weights: ["400", "600", "700", "800"], subsets: ["latin"] });
const { fontFamily: monoFamily } = loadMono("normal", { weights: ["500", "700"], subsets: ["latin"] });

interface BroadcastOverlaysProps {
  rubric: string;
  currentBeat: StoryBeat | undefined;
  subtitleChunks: SubtitleChunk[];
  is4x5: boolean;
}

export const BroadcastOverlays: React.FC<BroadcastOverlaysProps> = ({
  rubric,
  currentBeat,
  subtitleChunks,
  is4x5,
}) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const currentSec = frame / fps;
  const accent = getRubricColor(rubric);

  const activeChunk = subtitleChunks.find(
    (ch) =>
      ch.words.length > 0 &&
      currentSec >= ch.words[0].startSec - 0.06 &&
      currentSec <= ch.words[ch.words.length - 1].endSec + 0.16
  );

  const leftPad = is4x5 ? 48 : 44;
  const rightPad = is4x5 ? 48 : 155;
  const isFullBleedPortrait =
    !currentBeat?.isGraphic &&
    currentBeat?.orientation === "portrait" &&
    (currentBeat?.aspectRatio ?? 1.5) < 0.65;

  return (
    <AbsoluteFill style={{ pointerEvents: "none", fontFamily: jakartaFamily }}>
      {/* Top Broadcast Header + Courtesy Bug (Full-bleed Portrait only) */}
      <div
        style={{
          position: "absolute",
          top: is4x5 ? 36 : 292,
          left: leftPad,
          right: is4x5 ? 48 : 44,
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          gap: 12,
        }}
      >
        <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <div
            style={{
              backgroundColor: accent,
              color: "#0B0D12",
              fontSize: 18,
              fontWeight: 900,
              padding: "6px 16px",
              borderRadius: 4,
              letterSpacing: 1,
            }}
          >
            {(rubric || "DAILY NEWS").toUpperCase()}
          </div>
          <div style={{ color: "#FFFFFF", fontSize: 18, fontWeight: 900, textShadow: "0 2px 6px rgba(0,0,0,0.8)" }}>
            GLOBECUE<span style={{ color: "#FACC15" }}>.</span>
          </div>
        </div>
      </div>

      {/* Optional Translucent Stat / Quote Overlay ON TOP OF Moving Real Media */}
      {frame >= Math.round(1.9 * fps) && (currentBeat?.overlayStat || currentBeat?.overlayQuote) && (
        <div
          style={{
            position: "absolute",
            top: is4x5 ? 96 : 325,
            left: leftPad,
            right: rightPad,
            display: "flex",
            justifyContent: "flex-start",
          }}
        >
          <div
            style={{
              backgroundColor: "rgba(11, 13, 18, 0.80)",
              borderLeft: `6px solid ${accent}`,
              borderRadius: 6,
              padding: "12px 22px",
              maxHeight: 132,
              maxWidth: is4x5 ? 780 : 720,
              boxShadow: "0 12px 32px rgba(0,0,0,0.45)",
              transform: `scale(${0.94 + 0.06 * spring({ frame: Math.max(0, frame - Math.round((currentBeat?.startSec || 0) * fps)), fps, config: { damping: 16, stiffness: 150 } })})`,
            }}
          >
            {currentBeat.overlayStat ? (
              <>
                <div style={{ color: accent, fontSize: 44, fontWeight: 900, lineHeight: 1.05 }}>
                  {currentBeat.overlayStat}
                </div>
                {currentBeat.overlayStatLabel && (
                  <div style={{ color: "#E2E8F0", fontSize: 20, fontWeight: 600, marginTop: 6 }}>
                    {currentBeat.overlayStatLabel}
                  </div>
                )}
              </>
            ) : (
              <>
                <div style={{ color: "#FFFFFF", fontSize: 24, fontWeight: 700, lineHeight: 1.3 }}>
                  “{currentBeat.overlayQuote}”
                </div>
                {currentBeat.overlayQuoteAuthor && (
                  <div style={{ color: accent, fontSize: 17, fontWeight: 700, marginTop: 6 }}>
                    — {currentBeat.overlayQuoteAuthor}
                  </div>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {/* Speaker Lower-Third (ONLY for SOT / sound-on-tape clips or explicit showLowerThird) */}
      {(currentBeat?.isSot || currentBeat?.showLowerThird) && currentBeat?.lowerThirdTitle && (
        <div
          style={{
            position: "absolute",
            top: is4x5 ? 810 : 1135,
            left: is4x5 ? 48 : 64,
            right: is4x5 ? 48 : 64,
            display: "flex",
            justifyContent: "center",
          }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: 14,
              backgroundColor: "rgba(10, 12, 18, 0.84)",
              borderLeft: `5px solid ${accent}`,
              borderRadius: 8,
              padding: "10px 20px",
              boxShadow: "0 8px 24px rgba(0,0,0,0.45)",
            }}
          >
            {currentBeat?.isSot && (
              <div
                style={{
                  backgroundColor: "#EF4444",
                  color: "#FFFFFF",
                  fontSize: 16,
                  fontWeight: 900,
                  letterSpacing: "0.08em",
                  padding: "4px 10px",
                  borderRadius: 4,
                  textTransform: "uppercase",
                }}
              >
                SOUND ON
              </div>
            )}
            <div style={{ display: "flex", flexDirection: "column" }}>
              <span style={{ color: "#FFFFFF", fontSize: is4x5 ? 24 : 26, fontWeight: 800, lineHeight: 1.15 }}>
                {currentBeat.lowerThirdTitle}
              </span>
              {currentBeat.lowerThirdSub && (
                <span style={{ color: "#CBD5E1", fontSize: is4x5 ? 18 : 20, fontWeight: 600, lineHeight: 1.2 }}>
                  {currentBeat.lowerThirdSub}
                </span>
              )}
            </div>
          </div>
        </div>
      )}

      
      {/* Bottom-Right Source Credit Badge */}
      {currentBeat?.courtesy && (
        <div
          style={{
            position: "absolute",
            right: is4x5 ? 36 : 220,
            bottom: is4x5 ? 120 : 565,
            zIndex: 35,
            backgroundColor: "rgba(11,13,18,0.78)",
            border: "1px solid rgba(255,255,255,0.18)",
            color: "#E2E8F0",
            fontSize: 14,
            fontFamily: monoFamily,
            padding: "5px 12px",
            borderRadius: 6,
            maxWidth: is4x5 ? 420 : 380,
            overflow: "hidden",
            textOverflow: "ellipsis",
            whiteSpace: "nowrap",
            pointerEvents: "none",
          }}
        >
          {currentBeat.courtesy}
        </div>
      )}

      {/* Punctuation-Aware Karaoke VO Subtitles (dead-center symmetric) */}
      {activeChunk && activeChunk.words.length > 0 && (
        <div
          style={{
            position: "absolute",
            bottom: is4x5 ? 165 : 610,
            height: is4x5 ? 155 : 165,
            left: is4x5 ? 48 : 64,
            right: is4x5 ? 48 : 64,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
          }}
        >
          <div
            style={{
              backgroundColor: "rgba(8, 10, 16, 0.72)",
              maxWidth: is4x5 ? 880 : 780,
              borderRadius: 10,
              padding: "10px 20px",
              textAlign: "center",
              lineHeight: 1.32,
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "center",
              columnGap: 10,
              rowGap: 4,
              boxShadow: "0 8px 24px rgba(0,0,0,0.45)",
            }}
          >
            {activeChunk.words.map((wt, idx) => {
              const isSpoken = currentSec >= wt.startSec && currentSec <= wt.endSec + 0.06;
              return (
                <span
                  key={`${wt.word}-${idx}`}
                  style={{
                    color: isSpoken ? accent : "#FFFFFF",
                    fontSize: is4x5 ? 33 : 36,
                    fontWeight: isSpoken ? 900 : 700,
                    display: "inline-block",
                    transform: isSpoken ? "scale(1.08)" : "scale(1)",
                    textShadow: "0 2px 6px rgba(0,0,0,0.85)",
                  }}
                >
                  {wt.word}
                </span>
              );
            })}
          </div>
        </div>
      )}

      {/* 4:5 Carousel Brand Footer */}
      {is4x5 && (
        <div
          style={{
            position: "absolute",
            top: 1246,
            left: 48,
            right: 48,
            borderTop: "2px solid #232C3E",
            paddingTop: 18,
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
          }}
        >
          <div style={{ color: "#FFFFFF", fontSize: 30, fontWeight: 900 }}>
            GLOBECUE<span style={{ color: "#FACC15" }}>.</span>
          </div>
          <div style={{ color: "#FACC15", fontSize: 22, fontWeight: 700 }}>globecue.tech</div>
        </div>
      )}
    </AbsoluteFill>
  );
};
