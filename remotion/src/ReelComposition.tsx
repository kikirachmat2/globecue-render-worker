import React from "react";
import { AbsoluteFill, Audio, Sequence, interpolate, spring, staticFile, useCurrentFrame, useVideoConfig } from "remotion";
import { TransitionSeries, linearTiming } from "@remotion/transitions";
import { fade } from "@remotion/transitions/fade";
import { ReelStoryboardProps, StoryBeat, getRubricColor } from "./types";
import { PhotoStage } from "./components/PhotoStage";
import { VideoStage } from "./components/VideoStage";
import { DataCalloutCard, QuoteCard, EditorialKeyPointCard } from "./components/MotionGraphics";
import { BroadcastOverlays } from "./components/BroadcastOverlays";
import { DebateOutro } from "./components/DebateOutro";

const transitionFramesFor = (prevType?: string, nextType?: string): number => {
  if (prevType && nextType && prevType !== nextType) return 3;
  return 0;
};

export const GlobeCueReelComposition: React.FC<ReelStoryboardProps> = (props) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames } = useVideoConfig();
  const currentSec = frame / fps;
  const is4x5 = props.format === "4x5";
  const accent = getRubricColor(props.rubric);

  const openerFrames = 0;
  const outroFrames = Math.round(2.5 * fps);
  const outroStart = Math.max(60, durationInFrames - outroFrames);
  const beatsTotalFrames = Math.max(60, outroStart);

  const beats = props.beats || [];
  let currentBeat: StoryBeat | undefined = beats[0];
  if (beats.length > 0) {
    if (currentSec < beats[0].startSec) {
      currentBeat = beats[0];
    } else if (currentSec >= beats[beats.length - 1].startSec) {
      currentBeat = beats[beats.length - 1];
    } else {
      currentBeat = beats.find((b) => currentSec >= b.startSec && currentSec < b.endSec) || beats[beats.length - 1];
    }
  }

  const inOpener = frame < openerFrames;
  const inOutro = frame >= outroStart;

  return (
    <AbsoluteFill style={{ backgroundColor: "#0B0D12" }}>
      {props.audioUrl && (
        <Audio
          src={props.audioUrl.startsWith("http") || props.audioUrl.startsWith("/") ? props.audioUrl : staticFile(props.audioUrl)}
        />
      )}

      {/* 0.0s Cold Open: Beats start immediately at frame 0 */}
      <Sequence from={0} durationInFrames={beatsTotalFrames}>
        <TransitionSeries>
          {beats.map((beat, idx) => {
            const nextT = idx < beats.length - 1 ? transitionFramesFor(beat.visualType, beats[idx + 1].visualType) : 0;
            const rawFrames = Math.max(15, Math.round((beat.endSec - beat.startSec) * fps));
            const seqDur = rawFrames + nextT;
            const hasStat = Boolean(beat.overlayStat || beat.overlayQuote);

            const stage =
              beat.visualType === "graphic" ? (
                beat.overlayStat ? (
                  <DataCalloutCard
                    stat={beat.overlayStat}
                    label={beat.overlayStatLabel || beat.lowerThirdTitle || beat.graphicBody || ""}
                    accent={accent}
                    is4x5={is4x5}
                  />
                ) : beat.overlayQuote ? (
                  <QuoteCard
                    quote={beat.overlayQuote}
                    author={beat.overlayQuoteAuthor || beat.lowerThirdSub || "Verified Report"}
                    accent={accent}
                    is4x5={is4x5}
                  />
                ) : (
                  <EditorialKeyPointCard
                    tag={beat.graphicTag || props.rubric || "KEY FACT"}
                    headline={beat.graphicHeadline || beat.lowerThirdTitle || props.headline}
                    body={beat.graphicBody || beat.lowerThirdSub || ""}
                    accent={accent}
                    is4x5={is4x5}
                    durationFrames={seqDur}
                  />
                )
              ) : beat.visualType === "video" ? (
                <VideoStage
                  src={beat.mediaUrl}
                  durationFrames={seqDur}
                  orientation={beat.orientation}
                  aspectRatio={beat.aspectRatio}
                  backdropUrl={beat.backdropUrl}
                  hasOverlayStat={hasStat}
                  is4x5={is4x5}
                  courtesy={beat.courtesy}
                  focalPoint={beat.focalPoint || [50, 35]}
                />
              ) : (
                <PhotoStage
                  src={beat.mediaUrl || props.coverImage}
                  focalPoint={beat.focalPoint || [50, 35]}
                  motion={beat.motion || "zoom_in"}
                  durationFrames={seqDur}
                  orientation={beat.orientation}
                  aspectRatio={beat.aspectRatio}
                  backdropUrl={beat.backdropUrl}
                  hasOverlayStat={hasStat}
                  is4x5={is4x5}
                  isGraphic={Boolean(beat.isGraphic)}
                  courtesy={beat.courtesy}
                />
              );

            const transEl =
              nextT === 3 ? (
                <TransitionSeries.Transition
                  key={`tr-${beat.id}`}
                  presentation={fade()}
                  timing={linearTiming({ durationInFrames: 3 })}
                />
              ) : null;

            return (
              <React.Fragment key={beat.id}>
                <TransitionSeries.Sequence durationInFrames={seqDur}>{stage}</TransitionSeries.Sequence>
                {transEl}
              </React.Fragment>
            );
          })}
        </TransitionSeries>
      </Sequence>

      {/* Subtle editorial vignette / film-grain texture */}
      <AbsoluteFill
        style={{
          pointerEvents: "none",
          background: "radial-gradient(circle at center, transparent 62%, rgba(0,0,0,0.34) 100%)",
        }}
      />

      {/* 0.0 - 1.8s Editorial Cold-Open Hook Card cleanly below Header */}
      {frame < Math.round(1.8 * fps) && (
        <div
          style={{
            position: "absolute",
            top: is4x5 ? 104 : 330,
            backgroundColor: "rgba(11, 13, 18, 0.86)",
            borderLeft: "6px solid #FACC15",
            borderRadius: 10,
            padding: "14px 20px",
            boxShadow: "0 14px 36px rgba(0,0,0,0.55)",
            left: is4x5 ? 48 : 44,
            right: is4x5 ? 48 : 155,
            pointerEvents: "none",
            opacity: interpolate(
              frame,
              [0, 6, Math.round(1.4 * fps), Math.round(1.8 * fps)],
              [0, 1, 1, 0],
              { extrapolateLeft: "clamp", extrapolateRight: "clamp" }
            ),
            transform: `translateY(${interpolate(
              spring({ frame, fps, config: { damping: 18, stiffness: 160 } }),
              [0, 1],
              [14, 0]
            )}px)`,
          }}
        >
          <span
            style={{
              display: "inline-block",
              backgroundColor: "#F59E0B",
              color: "#0B0D12",
              fontSize: 18,
              fontWeight: 800,
              letterSpacing: 1.2,
              padding: "4px 10px",
              borderRadius: 4,
              textTransform: "uppercase",
            }}
          >
            {props.rubric || props.category || "GLOBECUE"}
          </span>
          <div
            style={{
              marginTop: 10,
              color: "#FFFFFF",
              fontSize: is4x5 ? 30 : 34,
              fontWeight: 800,
              lineHeight: 1.15,
              textShadow: "0 2px 14px rgba(0,0,0,0.75)",
            }}
          >
            {props.headline}
          </div>
        </div>
      )}

      {/* Broadcast Overlays */}
      {!inOpener && !inOutro && (
        <BroadcastOverlays
          rubric={props.rubric}
          currentBeat={currentBeat}
          subtitleChunks={props.subtitleChunks || []}
          is4x5={is4x5}
        />
      )}

      {/* Debate Outro */}
      <Sequence from={outroStart} durationInFrames={durationInFrames - outroStart}>
        <DebateOutro
          question={props.debateQuestion}
          rubric={props.rubric}
          bgImage={props.coverImage}
          is4x5={is4x5}
        />
      </Sequence>
    </AbsoluteFill>
  );
};
