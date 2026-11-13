import { mul, scaleM, translate, worldMatrices, type M } from "../rig.ts";
import type { RigView } from "../timeline.ts";
import { ellipsePath, roundRectPath, type Prim } from "./faceParts.ts";

export type HandStyle = "round" | "block";

type Draw = (s: number, fill: string, ink: string, e: number) => Prim[];

const shape = (d: string, fill: string, ink: string, e: number): Prim => ({ el: "path", d, fill, stroke: ink, sw: e });
const line = (d: string, ink: string, e: number): Prim => ({ el: "path", d, fill: "none", stroke: ink, sw: e });
const r1 = (v: number) => Math.round(v * 100) / 100;

const ROUND: Record<string, Draw> = {
  open: (s, f, k, e) => [shape(ellipsePath(-0.95 * s, -0.1 * s, 0.38 * s, 0.6 * s), f, k, e), shape(ellipsePath(0, 0.15 * s, s, 1.15 * s), f, k, e)],
  fist: (s, f, k, e) => [shape(ellipsePath(0, 0.1 * s, 1.1 * s, 1.1 * s), f, k, e), line(`M ${r1(-0.6 * s)} ${r1(0.5 * s)} Q 0 ${r1(0.8 * s)} ${r1(0.6 * s)} ${r1(0.5 * s)}`, k, e)],
  point: (s, f, k, e) => [shape(roundRectPath(-0.275 * s, 0.4 * s, 0.55 * s, 1.5 * s, 0.275 * s), f, k, e), shape(ellipsePath(0, 0, s, s), f, k, e)],
  grip: (s, f, k, e) => [shape(ellipsePath(0, 0, s, s), f, k, e), { el: "path", d: ellipsePath(0.25 * s, 0.1 * s, 0.35 * s, 0.45 * s), fill: k }],
  thumb: (s, f, k, e) => [shape(roundRectPath(-1.85 * s, -0.25 * s, 1.5 * s, 0.5 * s, 0.25 * s), f, k, e), shape(ellipsePath(0, 0, s, s), f, k, e)],
};

const BLOCK: Record<string, Draw> = {
  open: (s, f, k, e) => [shape(roundRectPath(-1.25 * s, -0.4 * s, 0.6 * s, 1.1 * s, 0.25 * s), f, k, e), shape(roundRectPath(-0.8 * s, -0.6 * s, 1.6 * s, 2 * s, 0.3 * s), f, k, e)],
  fist: (s, f, k, e) => [shape(roundRectPath(-0.9 * s, -0.8 * s, 1.8 * s, 1.8 * s, 0.35 * s), f, k, e), line(`M ${r1(-0.9 * s)} ${r1(0.3 * s)} L ${r1(0.9 * s)} ${r1(0.3 * s)}`, k, e)],
  point: (s, f, k, e) => [shape(roundRectPath(-0.25 * s, 0.3 * s, 0.5 * s, 1.6 * s, 0.2 * s), f, k, e), shape(roundRectPath(-0.8 * s, -0.7 * s, 1.6 * s, 1.4 * s, 0.3 * s), f, k, e)],
  grip: (s, f, k, e) => [shape(roundRectPath(-0.9 * s, -0.8 * s, 1.8 * s, 1.8 * s, 0.35 * s), f, k, e), { el: "path", d: roundRectPath(-0.2 * s, -0.4 * s, 0.6 * s, 1 * s, 0.2 * s), fill: k }],
  thumb: (s, f, k, e) => [shape(roundRectPath(-1.9 * s, -0.25 * s, 1.5 * s, 0.5 * s, 0.25 * s), f, k, e), shape(roundRectPath(-0.8 * s, -0.8 * s, 1.6 * s, 1.6 * s, 0.3 * s), f, k, e)],
};

const STYLES: Record<HandStyle, Record<string, Draw>> = { round: ROUND, block: BLOCK };

export const handPrims = (set: string, style: HandStyle, size: number, fill: string, ink: string, edge: number): Prim[] => {
  const st = STYLES[style];
  if (!st) throw new Error(`unknown hand style ${style}`);
  const d = st[set];
  if (!d) throw new Error(`unknown hand set ${set}`);
  return d(size, fill, ink, edge);
};

export const handMirrored = (view: RigView, slotName: string): boolean => {
  const slot = view.slots[slotName];
  if (!slot) throw new Error(`unknown hand slot ${slotName}`);
  return mul(worldMatrices(view, {})[slot.part], translate(slot.at[0], slot.at[1]))[4] < 0;
};

export const handMatrix = (view: RigView, slotName: string, mats: Record<string, M>): M => {
  const slot = view.slots[slotName];
  if (!slot) throw new Error(`unknown hand slot ${slotName}`);
  const at = mul(mats[slot.part], translate(slot.at[0], slot.at[1]));
  return handMirrored(view, slotName) ? mul(at, scaleM(-1, 1)) : at;
};
