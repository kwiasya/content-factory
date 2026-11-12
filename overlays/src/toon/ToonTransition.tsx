import React from "react";
import { useCurrentFrame } from "remotion";
import type { Aspect, ToonTimeline } from "./timeline.ts";
import { TRANSITIONS } from "./transitions/index.ts";

export type ToonTransitionProps = { timeline: ToonTimeline; transitionId: string; aspect: Aspect };

export const findTransition = (t: ToonTimeline, id: string) => {
  const tr = t.transitions.find((x) => x.id === id);
  if (!tr) throw new Error(`unknown transition ${id}`);
  return tr;
};

export const ToonTransition: React.FC<ToonTransitionProps> = ({ timeline, transitionId, aspect }) => {
  const i = useCurrentFrame();
  const tr = findTransition(timeline, transitionId);
  const Kind = TRANSITIONS[tr.kind];
  return <Kind timeline={timeline} tr={tr} aspect={aspect} i={i} />;
};
