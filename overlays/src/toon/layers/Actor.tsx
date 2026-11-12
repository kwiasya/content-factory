import React from "react";
import { mul, partBox, translate, worldMatrices, type M } from "../rig.ts";
import type { ActorState } from "../steps.ts";
import type { PartDir, Rig, Shape } from "../timeline.ts";
import { tokens } from "../theme.ts";

export type ActorEnv = {
  tint: [string, number];
  keyDeg: number;
  register: "flat" | "splash";
  rim: string | null;
  silhouette: string | null;
  deadpanFrom: number | null;
};

const matrix = (m: M) => `matrix(${m.join(" ")})`;

const EYE_H: Record<string, number> = { open: 26, wide: 32, half: 14, closed: 2, "happy-squint": 6, pinpoint: 26 };
const MOUTH: Record<string, [number, number]> = {
  X: [24, 4], A: [16, 6], B: [22, 10], C: [24, 16], D: [30, 22], E: [20, 14], F: [18, 8], G: [22, 8], H: [26, 18],
  grin: [36, 12], frown: [28, 6], grit: [34, 10], smirk: [22, 6], "shock-o": [18, 20], flat: [28, 4],
};
const BROW_TILT: Record<string, [number, number]> = { neutral: [0, 0], up: [0, 0], angry: [14, -14], sad: [-12, 12], "one-up": [0, 0] };

const ShapeEl: React.FC<{ shape: Shape; dir: PartDir; fill: string; stroke: string; strokeW: number }> = ({ shape, dir, fill, stroke, strokeW }) => {
  const { w, h, y: top } = partBox(shape, dir);
  const common = { fill, stroke, strokeWidth: strokeW, strokeLinejoin: "round" as const };
  switch (shape.type) {
    case "ellipse":
      return <ellipse cx={0} cy={top + h / 2} rx={w / 2} ry={h / 2} {...common} />;
    case "capsule":
      return <rect x={-w / 2} y={top} width={w} height={h} rx={Math.min(w, h) / 2} {...common} />;
    case "bean":
      return <rect x={-w / 2} y={top} width={w} height={h} rx={w * 0.42} ry={h * 0.46} {...common} />;
    case "rect":
      return <rect x={-w / 2} y={top} width={w} height={h} rx={shape.r ?? Math.min(w, h) * 0.12} {...common} />;
    case "wedge": {
      const w2 = shape.w2 ?? w / 2;
      const pts = [[-w / 2, top], [w / 2, top], [w2 / 2, top + h], [-w2 / 2, top + h]];
      return <polygon points={pts.map((p) => p.join(",")).join(" ")} {...common} />;
    }
    case "poly":
      return <polygon points={(shape.pts ?? []).map((p) => p.join(",")).join(" ")} {...common} />;
    case "path":
      return <path d={shape.d} {...common} />;
  }
};

export const Actor: React.FC<{ rig: Rig; state: ActorState; scale: number; env: ActorEnv }> = ({ rig, state, scale }) => {
  const dp = tokens.dp;
  const ink = tokens.color("ink");
  const view = rig.views[state.view];
  if (!view) throw new Error(`rig ${rig.id}: unknown view ${state.view}`);
  const mats = worldMatrices(view, state.pose);
  const parts = [...view.parts].sort((a, b) => a.z - b.z);
  const lineW = (line: string) => (line === "none" ? 0 : (dp.character.line_u[line] ?? 0));
  const face = { ...rig.defaults, ...state.face };
  const inner = dp.character.line_u.inner;
  const vf = view.face;
  const faceEl = vf ? (
    <g transform={matrix(mats[vf.part])}>
      {vf.eyes.map((e, i) => {
        if (!e) return null;
        const eh = ((EYE_H[face.eyes] ?? EYE_H.open) * vf.eye_wh[1]) / EYE_H.open;
        const ew = vf.eye_wh[0];
        return (
          <g key={`e${i}`} transform={`translate(${e[0]} ${e[1]})`}>
            <rect x={-ew / 2} y={-eh / 2} width={ew} height={eh} rx={ew / 2} fill={tokens.color("eye_white")} stroke={ink} strokeWidth={inner} />
            {eh > 4 ? <circle cx={0} cy={eh / 4} r={face.eyes === "pinpoint" ? vf.pupil_r / 2 : vf.pupil_r} fill={ink} /> : null}
          </g>
        );
      })}
      {vf.eyes.map((e, i) => {
        if (!e) return null;
        const [tl, tr] = BROW_TILT[face.brows] ?? [0, 0];
        const lift = (face.brows === "up" ? -6 : 0) + (face.brows === "one-up" && i === 1 ? -6 : 0);
        const [bw, bh] = vf.brow_wh;
        return (
          <rect key={`b${i}`} x={e[0] - bw / 2} y={vf.brow_y - bh / 2 + lift} width={bw} height={bh} rx={bh / 2} fill={ink} transform={`rotate(${i === 0 ? tl : tr} ${e[0]} ${vf.brow_y})`} />
        );
      })}
      {(() => {
        const [mw, mh] = MOUTH[face.mouth] ?? MOUTH.X;
        const k = vf.mouth_scale;
        return <rect x={vf.mouth[0] - (mw * k) / 2} y={vf.mouth[1] - (mh * k) / 2} width={mw * k} height={mh * k} rx={(Math.min(mw, mh) * k) / 2} fill={ink} />;
      })()}
    </g>
  ) : null;
  const byId = new Map(view.parts.map((p) => [p.id, p]));
  const hands = Object.entries(view.slots).map(([name, slot]) => {
    const part = byId.get(slot.part);
    if (!part) return null;
    const r = ((part.shape.w ?? 14) / 2) * (face.hands === "fist" ? 1.6 : 1.3);
    return (
      <g key={name} transform={matrix(mul(mats[part.id], translate(slot.at[0], slot.at[1])))}>
        <circle cx={0} cy={0} r={r} fill={slot.fill} stroke={ink} strokeWidth={lineW(part.line)} />
      </g>
    );
  });
  const footW = Math.max(...view.parts.filter((p) => !p.parent).map((p) => p.shape.w ?? 0), 60);
  return (
    <g transform={`translate(${state.x} ${state.y}) scale(${scale * (state.flip ? -1 : 1)} ${scale})`}>
      <ellipse cx={0} cy={0} rx={footW * 0.75} ry={footW * 0.12} fill={ink} opacity={dp.character.shadow.contact_mult} />
      {parts.map((p) => (
        <g key={p.id} transform={matrix(mats[p.id])}>
          <ShapeEl shape={p.shape} dir={p.dir} fill={p.fill} stroke={ink} strokeW={lineW(p.line)} />
        </g>
      ))}
      {faceEl}
      {hands}
    </g>
  );
};
