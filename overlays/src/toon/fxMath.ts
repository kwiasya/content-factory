import { planeTransform, type CameraState } from "./camera.ts";
import { clamp01, inOut } from "./ease.ts";
import { applyM, mul, scaleM, translate, worldMatrices } from "./rig.ts";
import { rand } from "./seed.ts";
import { shotActorAt } from "./steps.ts";
import type { Rig, Shot } from "./timeline.ts";
import type { Deadprint } from "./tokens.ts";

export type Size = { width: number; height: number };
export type Ring = { r0: number; r1: number; dot: number };
export type BurstGeometry = { unit: number; rays: [number, number][]; rings: Ring[]; reach: number };

const A1_SHORT_SIDE = 1080;

export const burstGeometry = (burst: Deadprint["burst"], size: Size): BurstGeometry => {
  const unit = Math.min(size.width, size.height);
  const n = burst.rays;
  const rays = Array.from({ length: n }, (_, i): [number, number] => [(i / n) * 2 * Math.PI, (i / n) * 2 * Math.PI + Math.PI / n]);
  const rings = burst.rings.map(([r0, r1, dot]) => ({ r0: r0 * unit, r1: r1 * unit, dot: (dot * unit) / A1_SHORT_SIDE }));
  const reach = Math.max(...rings.map((r) => r.r1), 2 * Math.hypot(size.width, size.height));
  return { unit, rays, rings, reach };
};

export const ditherRadius = (p: number, cell: number): number => (clamp01(p) * cell) / Math.SQRT2;

export const panelOffsets = (p: number, width: number, gutter: number): { from: number; to: number } => {
  const travel = width + gutter;
  const e = inOut(p);
  return { from: travel * (0 - e), to: travel * (1 - e) };
};

export const flashAlpha = (side: "from" | "to", flash: Deadprint["flash"]): number => (side === "from" ? 1 : flash.multiply);

export const flashInk = (tr: { id: string; ink: string | null }): string => {
  if (tr.ink === null) throw new Error(`transition ${tr.id}: spot_flash needs an ink`);
  return tr.ink;
};

export const burstCenter = (shot: Pick<Shot, "id" | "actors" | "dur_f" | "deadpan_from_f">, rigs: Record<string, Rig>, cam: CameraState, size: Size, f: number, dp: Deadprint): [number, number] => {
  const a = shot.actors[0];
  if (!a) return [size.width / 2, size.height / 2];
  const rig = rigs[a.rig];
  if (!rig) throw new Error(`actor ${a.cast}: unknown rig ${a.rig}`);
  const st = shotActorAt(shot, 0, rig, f, dp);
  const view = rig.views[st.view];
  if (!view) throw new Error(`actor ${a.cast}: unknown view ${st.view} in rig ${rig.id}`);
  const headId = view.face?.part ?? view.parts.find((p) => p.role === "head")?.id;
  const head = headId ? worldMatrices(view, st.pose)[headId] : translate(0, 0);
  const box = view.face_box;
  const local: [number, number] = box ? [box[0] + box[2] / 2, box[1] + box[3] / 2] : [0, 0];
  const pt = planeTransform(cam, dp.planes.stage, size, [0, 0]);
  const m = [translate(pt.tx, pt.ty), scaleM(pt.scale), translate(st.x, st.y), scaleM(a.scale * (st.flip ? -1 : 1), a.scale), head].reduce(mul);
  return applyM(m, local);
};

export type Streak = { x: number; y: number; len: number; h: number };

export const whipStreaks = (prev: CameraState, cur: CameraState, size: Size, whip: Deadprint["whip"], seed: string): Streak[] => {
  const len = Math.abs(cur.x - prev.x) * cur.zoom;
  if (len === 0) return [];
  const u = (i: number, axis: number) => (rand(seed, i, axis) + 1) / 2;
  return Array.from({ length: whip.streaks }, (_, i) => ({
    x: -len + u(i, 0) * (size.width + len),
    y: u(i, 1) * size.height,
    len,
    h: whip.streak_h_px[0] + u(i, 2) * (whip.streak_h_px[1] - whip.streak_h_px[0]),
  }));
};
