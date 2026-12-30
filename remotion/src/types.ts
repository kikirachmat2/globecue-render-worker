export type MotionStyle = "punch_in" | "pan_left" | "pan_right" | "zoom_out";
export type FramingMode = "full_bleed" | "cinematic_fit";

export type BeatItem = {
  id: string;
  kind: "photo" | "video";
  src: string;
  backdropSrc?: string;
  motionStyle?: MotionStyle;
  framing?: FramingMode;
  focusX?: number;
  narration: string;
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
};

export type ReelV3Props = {
  title: string;
  stampTitle?: string;
  sourceLine: string;
  totalFrames: number;
  fps: number;
  audioSrc: string;
  stampStartFrame: number;
  stampEndFrame: number;
  beats: BeatItem[];
  captions: CaptionPhrase[];
};
