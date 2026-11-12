import React from "react";
import { burstGeometry, type Size } from "../fxMath.ts";
import { tokens } from "../theme.ts";
import type { SceneKey } from "../timeline.ts";
import { mixHex } from "../tokens.ts";
import { splashInk } from "../world.ts";

const A1 = 1080;
const RAY_TINT = 0.3 / 0.55;
const CORE_TINT = 0.14 / 0.55;
const CORE_R = 300 / A1;
const RING_CELL = 22 / A1;
const RING_OPACITY = 0.9;
const SPEED_FROM = 640 / A1;
const SPEED_JITTER = 220 / A1;
const SPEED_TO = 2000 / A1;
const SPARKLES: [number, number, number][] = [
  [178 / A1, -328 / A1, 1],
  [-180 / A1, -323 / A1, 0.64],
  [260 / A1, -167 / A1, 0.55],
];
const STAR: [number, number][] = [[0, -42], [14, -8], [50, 0], [14, 8], [0, 42], [-14, 8], [-50, 0], [-14, -8]];

const f2 = (v: number) => Math.round(v * 100) / 100;
const circle = (cx: number, cy: number, r: number) => `M${f2(cx - r)},${f2(cy)}A${f2(r)},${f2(r)} 0 1 0 ${f2(cx + r)},${f2(cy)}A${f2(r)},${f2(r)} 0 1 0 ${f2(cx - r)},${f2(cy)}Z`;
const polar = (cx: number, cy: number, a: number, r: number) => `${f2(cx + Math.cos(a) * r)},${f2(cy + Math.sin(a) * r)}`;

export const SplashBurst: React.FC<{ id: string; sceneKey: SceneKey; center: [number, number]; size: Size }> = ({ id, sceneKey, center, size }) => {
  const dp = tokens.dp;
  const paper = tokens.color("paper");
  const ink = tokens.color("ink");
  const [tintInk, tintAmt] = sceneKey.tint;
  const g = burstGeometry(dp.burst, size);
  const [cx, cy] = center;
  const u = g.unit;
  const reach = Math.max(g.reach, SPEED_TO * u);
  const dotInk = splashInk(sceneKey, dp);
  const rim = sceneKey.rim ?? tokens.color(dp.splash.rim_ink);
  const mis = dp.splash.misregister_px;
  const rays = g.rays.map(([a0, a1]) => `M${f2(cx)},${f2(cy)}L${polar(cx, cy, a0, reach)}L${polar(cx, cy, a1, reach)}Z`).join("");
  const n = dp.burst.speed_lines;
  const speed = Array.from({ length: n }, (_, i) => {
    const a = (i / n) * 2 * Math.PI + 0.07;
    const r0 = (SPEED_FROM + (((i * 53) % 220) / 220) * SPEED_JITTER) * u;
    const w = 0.012 + ((i * 7) % 5) * 0.004;
    return `M${polar(cx, cy, a, r0)}L${polar(cx, cy, a - w, reach)}L${polar(cx, cy, a + w, reach)}Z`;
  }).join("");
  const sparkles = Array.from({ length: dp.burst.sparkles }, (_, i) => {
    const [dx, dy, k] = SPARKLES[i % SPARKLES.length];
    const sx = cx + dx * u;
    const sy = cy + dy * u;
    return `M${STAR.map(([x, y]) => `${f2(sx + (x * k * u) / A1)},${f2(sy + (y * k * u) / A1)}`).join("L")}Z`;
  }).join("");
  const cell = RING_CELL * u;
  const halftone = sceneKey.halftone !== false;
  return (
    <svg width={size.width} height={size.height} style={{ position: "absolute", left: 0, top: 0 }}>
      <defs>
        {g.rings.map((r, i) => (
          <pattern key={i} id={`burst-${id}-${i}`} width={cell} height={cell} patternUnits="userSpaceOnUse" patternTransform={`rotate(${dp.splash.halftone_angle})`}>
            <circle cx={cell / 2} cy={cell / 2} r={r.dot} fill={dotInk} />
          </pattern>
        ))}
      </defs>
      <rect width={size.width} height={size.height} fill={mixHex(paper, tintInk, tintAmt)} />
      <g transform={`translate(${mis} ${mis * 0.75})`}>
        <path d={rays} fill={mixHex(paper, tintInk, tintAmt * RAY_TINT)} />
        <circle cx={cx} cy={cy} r={CORE_R * u} fill={mixHex(paper, tintInk, tintAmt * CORE_TINT)} />
        {halftone
          ? g.rings.map((r, i) => (
              <path key={i} d={`${circle(cx, cy, r.r1)}${circle(cx, cy, r.r0)}`} fillRule="evenodd" fill={`url(#burst-${id}-${i})`} fillOpacity={RING_OPACITY} />
            ))
          : null}
      </g>
      <path d={speed} fill={ink} fillOpacity={dp.burst.speed_opacity} />
      <path d={sparkles} fill={rim} stroke={ink} strokeWidth={4} strokeLinejoin="round" />
    </svg>
  );
};
