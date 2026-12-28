import React from "react";
import { Composition, Still } from "remotion";
import { GlobeCueReelComposition } from "./ReelComposition";
import { CoverUnifiedV3 } from "./components/CoverOpener";
import { ReelStoryboardProps } from "./types";

const defaultProps: ReelStoryboardProps = {
  format: "9x16",
  headline: "Global Markets React to Central Bank Policy Shift",
  subcopy: "Analysts weigh inflation data and liquidity signals across major economies.",
  rubric: "DAILY NEWS",
  category: "ECONOMY",
  credit: "Photo: GlobeCue",
  mood: "economy_tech",
  coverImage: "https://images.unsplash.com/photo-1611974789855-9c2a0a7236a3?w=1080",
  durationSec: 28,
  wordTimings: [],
  subtitleChunks: [],
  beats: [],
  debateQuestion: "Will central banks cut rates faster or hold steady?",
};

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <Composition
        id="GlobeCueReel9x16"
        component={GlobeCueReelComposition as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={900}
        fps={30}
        width={1080}
        height={1920}
        defaultProps={{ ...defaultProps, format: "9x16" } as unknown as Record<string, unknown>}
        calculateMetadata={({ props }) => {
          const p = props as unknown as ReelStoryboardProps;
          return {
            durationInFrames: Math.max(300, Math.round((p.durationSec || 28) * 30)),
          };
        }}
      />
      <Composition
        id="GlobeCueCarousel4x5"
        component={GlobeCueReelComposition as unknown as React.FC<Record<string, unknown>>}
        durationInFrames={900}
        fps={30}
        width={1080}
        height={1350}
        defaultProps={{ ...defaultProps, format: "4x5" } as unknown as Record<string, unknown>}
        calculateMetadata={({ props }) => {
          const p = props as unknown as ReelStoryboardProps;
          return {
            durationInFrames: Math.max(300, Math.round((p.durationSec || 28) * 30)),
          };
        }}
      />
      <Still
        id="GlobeCueCover9x16"
        component={CoverUnifiedV3 as unknown as React.FC<Record<string, unknown>>}
        width={1080}
        height={1920}
        defaultProps={{ ...defaultProps, is4x5: false } as unknown as Record<string, unknown>}
      />
      <Still
        id="GlobeCueCover4x5"
        component={CoverUnifiedV3 as unknown as React.FC<Record<string, unknown>>}
        width={1080}
        height={1350}
        defaultProps={{ ...defaultProps, is4x5: true } as unknown as Record<string, unknown>}
      />
    </>
  );
};
