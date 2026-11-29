// Motion primitives for GameLong's abstract diagrams (bars that grow, counters, pulses, staggered path reveals) and
// the camera a diagram rides on. Pure functions of time or frame (node --test); the composition draws with them.
import { clamp01, easeInOut, moveAt, type Cam } from "./geom.ts";
import type { Diagram, Shot } from "./types.ts";

const easeOutCubic = (v: number): number => 1 - Math.pow(1 - clamp01(v), 3);

/** A whole number with thousands commas ("6,633"); the counters and bar values print with it. */
export const fmtNum = (v: number): string => {
  const s = String(Math.round(Math.abs(v)));
  return (v < 0 ? "-" : "") + s.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
};

/** A counter's whole value at t: eased out from `start` at `from` to `value` over `count_s`. */
export const countAt = (t: number, from: number, countS: number, value: number, start = 0): number =>
  Math.round(start + (value - start) * easeOutCubic((t - from) / Math.max(1e-6, countS)));

/** A bar's grown share (0..1) at t: eased in-out from `at` over `growS`. */
export const growAt = (t: number, at: number, growS: number): number => easeInOut((t - at) / Math.max(1e-6, growS));

/** The ring of the latest pulse key at or before t: scale 1 → 1.9 and alpha 1 → 0 over `periodS`; null between pulses. */
export const pulseAt = (t: number, keys: number[], periodS: number): { scale: number; alpha: number } | null => {
  let k = -Infinity;
  for (const a of keys) if (a <= t && a > k) k = a;
  if (!Number.isFinite(k)) return null;
  const u = (t - k) / periodS;
  if (u < 0 || u >= 1) return null;
  return { scale: 1 + 0.9 * easeOutCubic(u), alpha: 1 - u };
};

/** An SVG path's subpaths, split before each absolute moveto (a relative `m` stays with its subpath). */
export const subpaths = (d: string): string[] => d.split(/(?=M)/).map((s) => s.trim()).filter(Boolean);

/** How far each of `n` subpaths is drawn at t: subpath i starts `staggerS` × i after `from` and draws over `drawS`. */
export const staggerProg = (t: number, from: number, drawS: number, staggerS: number, n: number): number[] =>
  Array.from({ length: n }, (_, i) => easeInOut((t - from - i * staggerS) / Math.max(1e-6, drawS)));

/** The camera a diagram rides on frame f: its shot's move, or null (no move, a fixed diagram, or no shot). */
export const diagramCam = (shots: Shot[], d: Diagram, f: number): Cam | null => {
  if (d.fixed || !d.shot) return null;
  const sh = shots.find((s) => s.id === d.shot);
  return sh?.move?.length ? moveAt(sh.move, f) : null;
};

/** The CSS that puts layout px under camera c (the plate's own transform), so a diagram stays registered to it. */
export const camCss = (c: Cam, W = 1920, H = 1080): { transformOrigin: string; translate: string; scale: string } => ({
  transformOrigin: "0 0",
  translate: `${W / 2 - c.x * c.zoom}px ${H / 2 - c.y * c.zoom}px`,
  scale: String(c.zoom),
});

/** The plate's dim at frame f: `dim`, eased in-out to `dimRamp.to` over the ramp's frames and held after it. */
export const dimAt = (sh: Pick<Shot, "dim" | "dimRamp">, f: number): number => {
  const r = sh.dimRamp;
  if (!r) return sh.dim;
  return sh.dim + (r.to - sh.dim) * easeInOut((f - r.from_f) / Math.max(1, r.to_f - r.from_f));
};
