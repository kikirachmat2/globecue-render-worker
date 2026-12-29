export type VisualType =
  | "hero_photo"
  | "inline_photo"
  | "data_card"
  | "quote_card"
  | "editorial_card"
  | "impact_card"
  | "outro_photo";

export interface ReelScene {
  id: string;
  visualType: VisualType;
  eyebrow: string;
  headline: string;
  displayText: string;
  narration: string;
  credit?: string;
  imageSrc?: string;
  aspectRatio?: number;
  startFrame: number;
  durationInFrames: number;
}

export interface CaptionChunk {
  text: string;
  startFrame: number;
  endFrame: number;
}

export interface ReelV2Props {
  title: string;
  category: string;
  sourceName: string;
  totalFrames: number;
  fps: number;
  audioSrc: string;
  scenes: ReelScene[];
  captions: CaptionChunk[];
}
