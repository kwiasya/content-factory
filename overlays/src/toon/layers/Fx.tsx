import React from "react";
import { AbsoluteFill } from "remotion";
import { tokens } from "../theme.ts";

export const Fx: React.FC<{ id: string; seed: number }> = ({ id, seed }) => {
  const fx = tokens.dp.fx;
  const ink = tokens.color("ink");
  return (
    <AbsoluteFill style={{ pointerEvents: "none" }}>
      <svg width="100%" height="100%" style={{ position: "absolute", opacity: fx.grain, mixBlendMode: "multiply" }}>
        <filter id={`grain-${id}`}>
          <feTurbulence type="fractalNoise" baseFrequency={fx.grain_freq} numOctaves={fx.grain_octaves} seed={seed} />
          <feColorMatrix type="saturate" values="0" />
        </filter>
        <rect width="100%" height="100%" filter={`url(#grain-${id})`} />
      </svg>
      <AbsoluteFill style={{ opacity: fx.vignette, background: `radial-gradient(ellipse at center, transparent ${(fx.vignette_inner * 100).toFixed(4)}%, ${ink} 100%)` }} />
    </AbsoluteFill>
  );
};
