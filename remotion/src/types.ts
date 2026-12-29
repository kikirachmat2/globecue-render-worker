export type VisualType = "photo" | "video" | "graphic";
export type MotionType = "zoom_in" | "zoom_out" | "pan_left" | "pan_right";
export type MoodType = "breaking_urgent" | "economy_tech" | "science_climate" | "sports_culture" | "tragedy_sensitive";
export type FormatType = "9x16" | "4x5";
export type OrientationType = "landscape" | "square" | "portrait";
export type TransitionType = "cut" | "fade" | "slide_left" | "wipe_right";

export interface WordTiming {
  word: string;
  startSec: number;
  endSec: number;
}

export interface SubtitleChunk {
  words: WordTiming[];
}

export interface StoryBeat {
  id: string;
  startSec: number;
  endSec: number;
  visualType: VisualType;
  mediaUrl: string;
  courtesy: string;
  focalPoint?: [number, number];
  motion?: MotionType;
  showLowerThird?: boolean;
  lowerThirdDurationSec?: number;
  lowerThirdTitle: string;
  lowerThirdSub: string;
  overlayStat?: string;
  overlayStatLabel?: string;
  overlayQuote?: string;
  overlayQuoteAuthor?: string;
  naturalWidth?: number;
  naturalHeight?: number;
  aspectRatio?: number;
  orientation?: OrientationType;
  backdropUrl?: string;
  transitionIn?: TransitionType;
  act?: number;
  hasFace?: boolean;
  isGraphic?: boolean;
  isSot?: boolean;
  ttsRate?: string;
  graphicKind?: "data" | "quote" | "map" | "editorial";
  graphicHeadline?: string;
  graphicBody?: string;
  graphicTag?: string;
}

export interface ReelStoryboardProps {
  format: FormatType;
  headline: string;
  subcopy: string;
  rubric: string;
  category: string;
  credit: string;
  mood: MoodType;
  coverImage: string;
  audioUrl?: string;
  durationSec: number;
  wordTimings: WordTiming[];
  subtitleChunks: SubtitleChunk[];
  beats: StoryBeat[];
  debateQuestion: string;
  coverFocalPoint?: [number, number];
}

export const RUBRIC_COLORS: Record<string, string> = {
  "DAILY NEWS": "#FACC15",
  "DID U KNOW?": "#22D3EE",
  "EXPLAIN LIKE I'M 5": "#34D399",
  "MYTH OR FACT?": "#FB7185",
  "HISTORY": "#C27803",
  "TECH & SCIENCE": "#2563EB",
  "WEEKLY RECAP": "#FACC15",
};

export function getRubricColor(rubric: string): string {
  const key = (rubric || "DAILY NEWS").toUpperCase().trim();
  for (const [prefix, col] of Object.entries(RUBRIC_COLORS)) {
    if (key.startsWith(prefix)) return col;
  }
  return "#FACC15";
}
