export type VisualType =
  | "newspaper_hook"
  | "broll_full"
  | "split_editorial"
  | "map_zoom"
  | "data_overlay"
  | "paper_quote"
  | "closing_broll";

export type BeatItem = {
  id: string;
  visualType: VisualType;
  theme: "light" | "dark";
  narration: string;
  headline?: string;
  highlightPhrase?: string;
  kicker?: string;
  statValue?: string;
  statLabel?: string;
  sourceTag?: string;
  imageSrc?: string;
  videoSrc?: string;
  lat?: number;
  lon?: number;
  placeLabel?: string;
  startFrame: number;
  durationInFrames: number;
};

export type WordTiming = {
  word: string;
  startFrame: number;
  endFrame: number;
};

export type CaptionPhrase = {
  words: WordTiming[];
  startFrame: number;
  endFrame: number;
  theme: "light" | "dark";
};

export type ReelV3Props = {
  title: string;
  category: string;
  sourceName: string;
  totalFrames: number;
  fps: number;
  audioSrc: string;
  beats: BeatItem[];
  captions: CaptionPhrase[];
};
