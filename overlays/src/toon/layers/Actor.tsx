import React from "react";
import { partBox, partDirections, type Dir } from "../rig.ts";
import type { ActorState } from "../steps.ts";
import type { Rig, RigPart, Shape } from "../timeline.ts";
import { tokens } from "../theme.ts";

type M = [number, number, number, number, number, number];

const mul = (a: M, b: M): M => [
  a[0] * b[0] + a[2] * b[1],
  a[1] * b[0] + a[3] * b[1],
  a[0] * b[2] + a[2] * b[3],
  a[1] * b[2] + a[3] * b[3],
  a[0] * b[4] + a[2] * b[5] + a[4],
  a[1] * b[4] + a[3] * b[5] + a[5],
];

const translate = (x: number, y: number): M => [1, 0, 0, 1, x, y];
const rotate = (deg: number): M => {
  const r = (deg * Math.PI) / 180;
  return [Math.cos(r), Math.sin(r), -Math.sin(r), Math.cos(r), 0, 0];
};
const scaleM = (s: number): M => [s, 0, 0, s, 0, 0];
const matrix = (m: M) => `matrix(${m.join(" ")})`;

const EYE_H: Record<string, number> = { open: 26, wide: 32, half: 14, closed: 2, "happy-squint": 6, pinpoint: 26 };
const MOUTH: Record<string, [number, number]> = {
  X: [24, 4], A: [16, 6], B: [22, 10], C: [24, 16], D: [30, 22], E: [20, 14], F: [18, 8], G: [22, 8], H: [26, 18],
  grin: [36, 12], frown: [28, 6], grit: [34, 10], smirk: [22, 6], "shock-o": [18, 20], flat: [28, 4],
};
const BROW_TILT: Record<string, [number, number]> = { neutral: [0, 0], up: [0, 0], angry: [14, -14], sad: [-12, 12], "one-up": [0, 0] };

const ShapeEl: React.FC<{ shape: Shape; dir: Dir; fill: string; stroke: string; strokeW: number }> = ({ shape, dir, fill, stroke, strokeW }) => {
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
      return <rect x={-w / 2} y={top} width={w} height={h} rx={Math.min(w, h) * 0.12} {...common} />;
    case "wedge": {
      const w2 = shape.w2 ?? w / 2;
      const pts = [[-w / 2, top], [w / 2, top], [w2 / 2, top + h], [-w2 / 2, top + h]];
      return <polygon points={pts.map((p) => p.join(",")).join(" ")} {...common} />;
    }
    case "path":
      return <path d={shape.d} {...common} />;
  }
};

export const Actor: React.FC<{ rig: Rig; state: ActorState; scale: number }> = ({ rig, state, scale }) => {
  const dp = tokens.dp;
  const ink = tokens.color("ink");
  const view = rig.views[state.view] ?? rig.views[rig.defaults.view] ?? Object.values(rig.views)[0];
  const pose = rig.poses[state.pose] ?? {};
  const byId = new Map(view.parts.map((p) => [p.id, p]));
  const mats = new Map<string, M>();
  const world = (p: RigPart): M => {
    const hit = mats.get(p.id);
    if (hit) return hit;
    const parent = p.parent ? byId.get(p.parent) : undefined;
    const pp = pose[p.id] ?? {};
    const local = [translate(p.pivot[0] + (pp.dx ?? 0), p.pivot[1] + (pp.dy ?? 0)), rotate(pp.rot ?? 0), scaleM(pp.scale ?? 1)].reduce(mul);
    const m = parent ? mul(world(parent), local) : local;
    mats.set(p.id, m);
    return m;
  };
  const parts = [...view.parts].sort((a, b) => a.z - b.z);
  const dirs = partDirections(view.parts);
  const lineW = (line: string) => (line === "none" ? 0 : (dp.character.line_u[line] ?? 0));
  const face = { ...rig.defaults, ...state.face };
  const slots = Object.entries(view.slots).map(([name, slot]) => {
    const part = byId.get(slot.part);
    if (!part) return null;
    const m = mul(world(part), translate(slot.at[0], slot.at[1]));
    const inner = dp.character.line_u.inner;
    if (slot.set === "eyes") {
      const eh = EYE_H[face.eyes] ?? EYE_H.open;
      return (
        <g key={name} transform={matrix(m)}>
          {[-18, 18].map((dx) => (
            <g key={dx}>
              <rect x={dx - 7} y={-eh / 2} width={14} height={eh} rx={7} fill={tokens.color("eye_white")} stroke={ink} strokeWidth={inner} />
              {eh > 4 ? <circle cx={dx} cy={eh / 4} r={face.eyes === "pinpoint" ? 2 : 4} fill={ink} /> : null}
            </g>
          ))}
        </g>
      );
    }
    if (slot.set === "brows") {
      const [tl, tr] = BROW_TILT[face.brows] ?? [0, 0];
      const lift = face.brows === "up" ? -6 : 0;
      return (
        <g key={name} transform={matrix(m)}>
          <rect x={-31} y={-3 + lift} width={26} height={6} rx={3} fill={ink} transform={`rotate(${tl} -18 0)`} />
          <rect x={5} y={-3 + lift + (face.brows === "one-up" ? -6 : 0)} width={26} height={6} rx={3} fill={ink} transform={`rotate(${tr} 18 0)`} />
        </g>
      );
    }
    if (slot.set === "mouths") {
      const [mw, mh] = MOUTH[face.mouth] ?? MOUTH.X;
      return (
        <g key={name} transform={matrix(m)}>
          <rect x={-mw / 2} y={-mh / 2} width={mw} height={mh} rx={Math.min(mw, mh) / 2} fill={ink} />
        </g>
      );
    }
    if (slot.set === "hands") {
      const r = ((part.shape.w ?? 14) / 2) * (face.hands === "fist" ? 1.6 : 1.3);
      return (
        <g key={name} transform={matrix(m)}>
          <circle cx={0} cy={0} r={r} fill={part.fill} stroke={ink} strokeWidth={lineW(part.line)} />
        </g>
      );
    }
    return null;
  });
  const footW = Math.max(...view.parts.filter((p) => !p.parent).map((p) => p.shape.w ?? 0), 60);
  return (
    <g transform={`translate(${state.x} ${state.y}) scale(${scale})`}>
      <ellipse cx={0} cy={0} rx={footW * 0.75} ry={footW * 0.12} fill={ink} opacity={dp.character.shadow.contact_mult} />
      {parts.map((p) => (
        <g key={p.id} transform={matrix(world(p))}>
          <ShapeEl shape={p.shape} dir={dirs[p.id]} fill={p.fill} stroke={ink} strokeW={lineW(p.line)} />
        </g>
      ))}
      {slots}
    </g>
  );
};
