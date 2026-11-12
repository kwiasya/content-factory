import { partBox, type Box } from "../rig.ts";

export type FacePalette = { ink: string; eye: string; skin: string; teeth: string; tongue: string };

export type Prim =
  | { el: "path"; d: string; fill: string; stroke?: string; sw?: number }
  | { el: "rect"; x: number; y: number; w: number; h: number; rx: number; fill: string; stroke?: string; sw?: number; rot?: [number, number, number] }
  | { el: "circle"; cx: number; cy: number; r: number; fill: string }
  | { el: "clip"; d: string; children: Prim[] };

const K = 0.5523;
const n = (v: number) => Math.round(v * 100) / 100;

export const ellipsePath = (cx: number, cy: number, rx: number, ry: number): string => {
  const kx = rx * K;
  const ky = ry * K;
  return [
    `M ${n(cx - rx)} ${n(cy)}`,
    `C ${n(cx - rx)} ${n(cy - ky)} ${n(cx - kx)} ${n(cy - ry)} ${n(cx)} ${n(cy - ry)}`,
    `C ${n(cx + kx)} ${n(cy - ry)} ${n(cx + rx)} ${n(cy - ky)} ${n(cx + rx)} ${n(cy)}`,
    `C ${n(cx + rx)} ${n(cy + ky)} ${n(cx + kx)} ${n(cy + ry)} ${n(cx)} ${n(cy + ry)}`,
    `C ${n(cx - kx)} ${n(cy + ry)} ${n(cx - rx)} ${n(cy + ky)} ${n(cx - rx)} ${n(cy)} Z`,
  ].join(" ");
};

export const roundRectPath = (x: number, y: number, w: number, h: number, r0: number, ry0 = r0): string => {
  const r = Math.max(0, Math.min(r0, w / 2));
  const q = Math.max(0, Math.min(ry0, h / 2));
  const k = r * (1 - K);
  const kq = q * (1 - K);
  const R = x + w;
  const B = y + h;
  return [
    `M ${n(x + r)} ${n(y)} L ${n(R - r)} ${n(y)}`,
    `C ${n(R - k)} ${n(y)} ${n(R)} ${n(y + kq)} ${n(R)} ${n(y + q)} L ${n(R)} ${n(B - q)}`,
    `C ${n(R)} ${n(B - kq)} ${n(R - k)} ${n(B)} ${n(R - r)} ${n(B)} L ${n(x + r)} ${n(B)}`,
    `C ${n(x + k)} ${n(B)} ${n(x)} ${n(B - kq)} ${n(x)} ${n(B - q)} L ${n(x)} ${n(y + q)}`,
    `C ${n(x)} ${n(y + kq)} ${n(x + k)} ${n(y)} ${n(x + r)} ${n(y)} Z`,
  ].join(" ");
};

const stroke = (d: string, ink: string, sw: number): Prim => ({ el: "path", d, fill: "none", stroke: ink, sw });

const openMouth = (d: string, pal: FacePalette, teeth: [number, number, number?] | null, tongue: [number, number, number, number] | null): Prim[] => {
  const inside: Prim[] = [];
  if (tongue) inside.push({ el: "path", d: ellipsePath(tongue[0], tongue[1], tongue[2], tongue[3]), fill: pal.tongue });
  if (teeth) inside.push({ el: "rect", x: -40, y: teeth[0] - 10, w: 80, h: teeth[1] - teeth[0] + 10, rx: 0, fill: pal.teeth, stroke: pal.ink, sw: 2 });
  if (teeth && teeth[2] !== undefined) inside.push({ el: "rect", x: -40, y: teeth[2], w: 80, h: 40, rx: 0, fill: pal.teeth, stroke: pal.ink, sw: 2 });
  return [{ el: "path", d, fill: pal.ink }, { el: "clip", d, children: inside }, stroke(d, pal.ink, 2.6)];
};

const CUP_C = "M -17 -8 L 17 -8 Q 19 15 0 16 Q -19 15 -17 -8 Z";

const MOUTHS: Record<string, (p: FacePalette) => Prim[]> = {
  X: (p) => [stroke("M -11 -1 Q 0 3 11 -1", p.ink, 4.5)],
  A: (p) => [stroke("M -15 -3 Q -13 1 -9 1 L 9 1 Q 13 1 15 -3", p.ink, 4.5)],
  B: (p) => openMouth("M -19 -7 L 19 -7 Q 20 9 0 10 Q -20 9 -19 -7 Z", p, [-7, 0, 4], null),
  C: (p) => openMouth(CUP_C, p, [-8, -2], [2, 14, 11, 7]),
  D: (p) => openMouth("M -22 -10 L 22 -10 Q 23 23 0 24 Q -23 23 -22 -10 Z", p, [-10, -2], [3, 21, 14, 8]),
  E: (p) => openMouth(ellipsePath(0, 2, 13, 14), p, [-12, -6], [2, 14, 9, 6]),
  F: (p) => [...openMouth(ellipsePath(0, 1, 7, 8), p, null, [0, 8, 5, 4]), stroke("M -11 -7 Q -14 1 -11 9", p.ink, 2.4), stroke("M 11 -7 Q 14 1 11 9", p.ink, 2.4)],
  G: (p) => [stroke("M -17 5 Q 0 13 17 5", p.ink, 4), { el: "rect", x: -13, y: -6, w: 26, h: 10, rx: 3, fill: p.teeth, stroke: p.ink, sw: 2.4 }],
  H: (p) => openMouth(CUP_C, p, [-8, -3], [1, 4, 8, 8]),
  grin: (p) => openMouth("M -21 -8 Q 0 -3 21 -8 Q 19 14 0 15 Q -19 14 -21 -8 Z", p, [-8, -1], [0, 12, 9, 5]),
  frown: (p) => [stroke("M -14 7 Q 0 -6 14 7", p.ink, 5)],
  grit: (p) => openMouth(roundRectPath(-23, -10, 46, 20, 8), p, [-10, 8], null),
  smirk: (p) => [stroke("M -14 3 Q 4 5 16 -8", p.ink, 5), stroke("M 13 -11 L 19 -5", p.ink, 3)],
  "shock-o": (p) => openMouth(ellipsePath(0, 4, 13, 20), p, [-16, -10], [2, 20, 10, 7]),
  flat: (p) => [{ el: "rect", x: -13, y: -2.8, w: 26, h: 5.6, rx: 2.8, fill: p.ink }],
};

export const mouthPrims = (name: string, pal: FacePalette): Prim[] => {
  const m = MOUTHS[name];
  if (!m) throw new Error(`unknown mouth ${name}`);
  return m(pal);
};

type EyeState = { lid: number; low: number; dh: number; pupil: [number, number] | null; r: (pupilR: number) => number };

const EYES: Record<string, EyeState> = {
  open: { lid: 0.22, low: 0, dh: 0, pupil: [0, 3], r: (r) => r },
  half: { lid: 0.5, low: 0, dh: 0, pupil: [1, 6], r: (r) => r },
  closed: { lid: 1, low: 0, dh: 0, pupil: null, r: () => 0 },
  wide: { lid: 0, low: 0, dh: 7, pupil: [0, 0], r: (r) => r * 0.75 },
  "happy-squint": { lid: 0.46, low: 0.3, dh: 0, pupil: [0, 3], r: (r) => r },
  pinpoint: { lid: 0, low: 0, dh: 4, pupil: [0, 0], r: () => 2.4 },
};

const GAZE: Record<string, [number, number]> = { center: [0, 0], left: [-1, 0], right: [1, 0], up: [0, -1], down: [0, 1] };

export const eyePrims = (state: string, gaze: string, at: [number, number], wh: [number, number], pupilR: number, pal: FacePalette): Prim[] => {
  const s = EYES[state];
  if (!s) throw new Error(`unknown eye state ${state}`);
  const g = GAZE[gaze];
  if (!g) throw new Error(`unknown gaze ${gaze}`);
  const w = wh[0];
  const h = wh[1] + s.dh;
  const x = at[0] - w / 2;
  const y = at[1] - h / 2;
  const pill = roundRectPath(x, y, w, h, w / 2);
  const inside: Prim[] = [{ el: "rect", x, y, w, h, rx: 0, fill: pal.eye }];
  if (s.pupil) {
    const r = s.r(pupilR);
    const k = h / 30;
    const cx = at[0] + s.pupil[0] * k + g[0] * Math.max(0, w / 2 - r) * 0.7;
    const cy = at[1] + s.pupil[1] * k + g[1] * Math.max(0, h / 2 - r) * 0.45;
    inside.push({ el: "circle", cx: n(cx), cy: n(cy), r, fill: pal.ink });
  }
  if (s.lid > 0) {
    const yl = s.lid >= 1 ? y + h + 3 : y + h * s.lid;
    inside.push({ el: "path", d: `M ${n(x - 3)} ${n(y - 3)} L ${n(x + w + 3)} ${n(y - 3)} L ${n(x + w + 3)} ${n(yl)} L ${n(x - 3)} ${n(yl)} Z`, fill: pal.skin });
    const yline = s.lid >= 1 ? y + h * 0.62 : yl;
    inside.push(stroke(`M ${n(x - 3)} ${n(yline)} L ${n(x + w + 3)} ${n(yline)}`, pal.ink, 2.4));
  }
  if (s.low > 0) {
    const yb = y + h * (1 - s.low);
    inside.push({ el: "path", d: `M ${n(x - 3)} ${n(yb)} L ${n(x + w + 3)} ${n(yb)} L ${n(x + w + 3)} ${n(y + h + 3)} L ${n(x - 3)} ${n(y + h + 3)} Z`, fill: pal.skin });
    inside.push(stroke(`M ${n(x - 3)} ${n(yb)} L ${n(x + w + 3)} ${n(yb)}`, pal.ink, 2.4));
  }
  return [{ el: "clip", d: pill, children: inside }, { el: "path", d: pill, fill: "none", stroke: pal.ink, sw: 2.6 }];
};

const BROWS: Record<string, [[number, number], [number, number]]> = {
  neutral: [[0, 0], [0, 0]],
  up: [[-9, -6], [-9, 6]],
  angry: [[5, 18], [5, -18]],
  sad: [[-2, -16], [-2, 16]],
  "one-up": [[2, 2], [-9, -10]],
};

export const browPrim = (state: string, side: 0 | 1, at: [number, number], wh: [number, number], ink: string): Prim => {
  const b = BROWS[state];
  if (!b) throw new Error(`unknown brow ${state}`);
  const [dy, a] = b[side];
  const cx = at[0] + (side ? 2 : -2);
  const cy = at[1] + dy;
  return { el: "rect", x: n(cx - wh[0] / 2), y: n(cy - wh[1] / 2), w: wh[0], h: wh[1], rx: wh[1] / 2, fill: ink, rot: [a, n(cx), n(cy)] };
};

const box = (p: Prim): Box => {
  if (p.el === "rect") return { x: p.x, y: p.y, w: p.w, h: p.h };
  if (p.el === "circle") return { x: p.cx - p.r, y: p.cy - p.r, w: 2 * p.r, h: 2 * p.r };
  return partBox({ type: "path", d: p.d }, "center");
};

export const primBox = (ps: Prim[]): Box => {
  const bs = ps.map(box);
  const x = Math.min(...bs.map((b) => b.x));
  const y = Math.min(...bs.map((b) => b.y));
  return { x, y, w: Math.max(...bs.map((b) => b.x + b.w)) - x, h: Math.max(...bs.map((b) => b.y + b.h)) - y };
};
