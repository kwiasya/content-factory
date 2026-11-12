import React from "react";
import { AbsoluteFill } from "remotion";
import { ditherRadius } from "../fxMath.ts";
import { tokens } from "../theme.ts";
import { blendSpan } from "../transitionsMath.ts";
import { aspectInfo, findShot, refSize, ShotPicture } from "../ToonShot";
import type { TransitionProps } from "./index.ts";

export const HalftoneDither: React.FC<TransitionProps> = ({ timeline, tr, aspect, i }) => {
  const { halftone_dot, halftone_angle } = tokens.dp.splash;
  const frame = blendSpan(tr, timeline.shots)[i];
  const info = aspectInfo(timeline, aspect);
  const cell = halftone_dot * refSize(info).scale;
  const r = ditherRadius(frame.p, cell);
  const diag = Math.hypot(info.width, info.height);
  const mask = `radial-gradient(circle, black ${r}px, transparent ${r + 0.5}px)`;
  return (
    <AbsoluteFill>
      <ShotPicture timeline={timeline} shot={findShot(timeline, frame.from.shot)} aspect={aspect} f={frame.from.f} />
      <div
        style={{
          position: "absolute",
          left: (info.width - diag) / 2,
          top: (info.height - diag) / 2,
          width: diag,
          height: diag,
          overflow: "hidden",
          transform: `rotate(${halftone_angle}deg)`,
          maskImage: mask,
          WebkitMaskImage: mask,
          maskSize: `${cell}px ${cell}px`,
          WebkitMaskSize: `${cell}px ${cell}px`,
        }}
      >
        <div
          style={{
            position: "absolute",
            left: (diag - info.width) / 2,
            top: (diag - info.height) / 2,
            width: info.width,
            height: info.height,
            transform: `rotate(${-halftone_angle}deg)`,
          }}
        >
          <ShotPicture timeline={timeline} shot={findShot(timeline, frame.to.shot)} aspect={aspect} f={frame.to.f} />
        </div>
      </div>
    </AbsoluteFill>
  );
};
