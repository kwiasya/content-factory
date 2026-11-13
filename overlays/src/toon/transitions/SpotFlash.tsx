import React from "react";
import { AbsoluteFill } from "remotion";
import { flashAlpha, flashInk } from "../fxMath.ts";
import { transitionSpan } from "../transitionsMath.ts";
import { tokens } from "../theme.ts";
import { findShot, ShotPicture } from "../ToonShot";
import type { TransitionProps } from "./index.ts";

export const SpotFlash: React.FC<TransitionProps> = ({ timeline, tr, aspect, i }) => {
  const ink = flashInk(tr);
  const frame = transitionSpan(tr, timeline.shots)[i];
  const alpha = flashAlpha(frame.side, tokens.dp.flash);
  return (
    <AbsoluteFill>
      {alpha < 1 ? <ShotPicture timeline={timeline} shot={findShot(timeline, frame.shot)} aspect={aspect} f={frame.f} /> : null}
      <AbsoluteFill style={{ backgroundColor: ink, opacity: alpha, mixBlendMode: alpha < 1 ? "multiply" : "normal" }} />
    </AbsoluteFill>
  );
};
