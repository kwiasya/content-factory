import React from "react";
import { transitionSpan } from "../transitionsMath.ts";
import { findShot, ShotPicture } from "../ToonShot";
import type { TransitionProps } from "./index.ts";

export const HardCut: React.FC<TransitionProps> = ({ timeline, tr, aspect, i }) => {
  const frame = transitionSpan(tr, timeline.shots)[i];
  return <ShotPicture timeline={timeline} shot={findShot(timeline, frame.shot)} aspect={aspect} f={frame.f} />;
};
