import React from "react";
import { AbsoluteFill } from "remotion";
import { Caption } from "./Caption";
import { faceBoxes } from "./faceBoxes.ts";
import { tokens } from "./theme.ts";
import { aspectInfo, RefCanvas, refSize } from "./ToonShot";
import type { Aspect, ToonTimeline } from "./timeline.ts";

export type ToonCaptionProps = { timeline: ToonTimeline; captionId: string; aspect: Aspect };

export const findCaption = (t: ToonTimeline, id: string) => {
  const c = t.captions.find((x) => x.id === id);
  if (!c) throw new Error(`unknown caption ${id}`);
  return c;
};

export const ToonCaption: React.FC<ToonCaptionProps> = ({ timeline, captionId, aspect }) => {
  const info = aspectInfo(timeline, aspect);
  const caption = findCaption(timeline, captionId);
  const faces = faceBoxes(timeline, aspect, caption.record_f, caption.dur_f, tokens.dp);
  return (
    <AbsoluteFill>
      <RefCanvas info={info}>
        <Caption caption={caption} aspect={aspect} width={refSize(info).width} faces={faces} />
      </RefCanvas>
    </AbsoluteFill>
  );
};
