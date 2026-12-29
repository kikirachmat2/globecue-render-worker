import React from "react";
import { ReelV3Props } from "./types";
import { NewspaperHookStage } from "./components/NewspaperHookStage";
import { Watermark } from "./components/Watermark";

export const CoverV3Composition: React.FC<ReelV3Props> = ({ category, beats }) => {
  const first = beats[0];
  return (
    <>
      {first ? <NewspaperHookStage beat={first} category={category} /> : null}
      <Watermark theme="dark" />
    </>
  );
};
