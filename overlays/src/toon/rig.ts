import type { PartDir, PartPose, RigPart, RigView, Shape } from "./timeline.ts";

export type M = [number, number, number, number, number, number];
export type Box = { x: number; y: number; w: number; h: number };

export const mul = (a: M, b: M): M => [
  a[0] * b[0] + a[2] * b[1],
  a[1] * b[0] + a[3] * b[1],
  a[0] * b[2] + a[2] * b[3],
  a[1] * b[2] + a[3] * b[3],
  a[0] * b[4] + a[2] * b[5] + a[4],
  a[1] * b[4] + a[3] * b[5] + a[5],
];

export const translate = (x: number, y: number): M => [1, 0, 0, 1, x, y];
export const rotate = (deg: number): M => {
  const r = (deg * Math.PI) / 180;
  return [Math.cos(r), Math.sin(r), -Math.sin(r), Math.cos(r), 0, 0];
};
export const scaleM = (sx: number, sy = sx): M => [sx, 0, 0, sy, 0, 0];
export const applyM = (m: M, p: [number, number]): [number, number] => [m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5]];

const pathPoints = (d: string): [number, number][] => {
  const tokens = d.match(/[A-Za-z]|-?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?/g) ?? [];
  const pts: [number, number][] = [];
  let cmd = "";
  let x = 0;
  let y = 0;
  for (let i = 0; i < tokens.length; ) {
    if (/^[A-Za-z]$/.test(tokens[i])) {
      cmd = tokens[i++];
      if (cmd === "Z") continue;
    }
    if (!/^[MLHVCQ]$/.test(cmd)) throw new Error(`path ${JSON.stringify(d)}: only absolute M L H V C Q Z are allowed`);
    if (cmd === "H") x = Number(tokens[i++]);
    else if (cmd === "V") y = Number(tokens[i++]);
    else {
      x = Number(tokens[i++]);
      y = Number(tokens[i++]);
    }
    pts.push([x, y]);
  }
  return pts;
};

const hull = (pts: [number, number][]): Box => {
  const xs = pts.map((p) => p[0]);
  const ys = pts.map((p) => p[1]);
  const x = Math.min(...xs);
  const y = Math.min(...ys);
  return { x, y, w: Math.max(...xs) - x, h: Math.max(...ys) - y };
};

export const partBox = (shape: Shape, dir: PartDir): Box => {
  if (shape.type === "poly") return hull(shape.pts ?? []);
  if (shape.type === "path") return hull(pathPoints(shape.d ?? ""));
  const w = shape.w ?? 0;
  const h = shape.h ?? 0;
  return { x: -w / 2, y: dir === "up" ? -h : dir === "down" ? 0 : -h / 2, w, h };
};

export const worldMatrices = (view: RigView, pose: Record<string, PartPose>): Record<string, M> => {
  const byId = new Map(view.parts.map((p) => [p.id, p]));
  const out: Record<string, M> = {};
  const world = (p: RigPart): M => {
    if (out[p.id]) return out[p.id];
    const pp = pose[p.id] ?? {};
    const local = [translate(p.pivot[0] + (pp.dx ?? 0), p.pivot[1] + (pp.dy ?? 0)), rotate((p.rot ?? 0) + (pp.rot ?? 0)), scaleM(pp.scale ?? 1)].reduce(mul);
    let m = local;
    if (p.parent !== null) {
      const parent = byId.get(p.parent);
      if (!parent) throw new Error(`part ${p.id}: unknown parent ${p.parent}`);
      m = mul(world(parent), local);
    }
    out[p.id] = m;
    return m;
  };
  view.parts.forEach(world);
  return out;
};
