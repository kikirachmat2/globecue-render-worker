export type BeatItem = {
  id: string;
  kind: "photo" | "video";
  src: string;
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
  sourceLine: string;
  totalFrames: number;
  fps: number;
  audioSrc: string;
  stampStartFrame: number;
  stampEndFrame: number;
  beats: BeatItem[];
  captions: CaptionPhrase[];
};
