import React from "react";
import type { Size, Streak } from "../fxMath.ts";
import { tokens } from "../theme.ts";

export const WhipStreaks: React.FC<{ streaks: Streak[]; size: Size }> = ({ streaks, size }) => {
  if (streaks.length === 0) return null;
  const whip = tokens.dp.whip;
  return (
    <svg width={size.width} height={size.height} style={{ position: "absolute", left: 0, top: 0, pointerEvents: "none" }}>
      <g fill={tokens.color(whip.streak_ink)} opacity={whip.streak_opacity}>
        {streaks.map((s, i) => (
          <rect key={i} x={s.x} y={s.y - s.h / 2} width={s.len} height={s.h} rx={s.h / 2} />
        ))}
      </g>
    </svg>
  );
};
