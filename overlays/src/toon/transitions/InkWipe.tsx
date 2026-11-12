import React from "react";
import { AbsoluteFill } from "remotion";
import { tokens } from "../theme.ts";
import { transitionSpan } from "../transitionsMath.ts";
import { aspectInfo, findShot, RefCanvas, refSize, ShotPicture } from "../ToonShot";
import type { TransitionProps } from "./index.ts";

const WAVES = 5;

const edgePath = (x: number, amp: number, w: number, h: number, inkLeft: boolean): string => {
  const steps = WAVES * 8;
  const pts = Array.from({ length: steps + 1 }, (_, k) => {
    const y = (h * k) / steps;
    return `${x + amp * Math.sin((k / steps) * WAVES * 2 * Math.PI)} ${y}`;
  });
  const outer = inkLeft ? -amp : w + amp;
  return `M ${outer} 0 L ${pts.join(" L ")} L ${outer} ${h} Z`;
};

export const InkWipe: React.FC<TransitionProps> = ({ timeline, tr, aspect, i }) => {
  const frame = transitionSpan(tr, timeline.shots)[i];
  const info = aspectInfo(timeline, aspect);
  const { width, height } = refSize(info);
  const amp = width * 0.04;
  const travel = width + 2 * amp;
  const edge = frame.side === "from" ? frame.cover * travel - amp : width - frame.cover * travel + amp;
  return (
    <AbsoluteFill>
      <ShotPicture timeline={timeline} shot={findShot(timeline, frame.shot)} aspect={aspect} f={frame.f} />
      <RefCanvas info={info}>
        <svg width={width} height={height} style={{ position: "absolute", left: 0, top: 0 }}>
          <path d={edgePath(edge, amp, width, height, frame.side === "from")} fill={tokens.color("ink")} />
        </svg>
      </RefCanvas>
    </AbsoluteFill>
  );
};
