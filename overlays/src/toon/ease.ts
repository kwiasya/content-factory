import type { Ease } from "./timeline.ts";

export const clamp01 = (t: number): number => Math.min(1, Math.max(0, t));

export const outBack = (t: number, s = 1.70158): number => {
  if (t <= 0) return 0;
  const u = t - 1;
  return 1 + (s + 1) * u * u * u + s * u * u;
};

export const inOut = (t: number): number => {
  const u = clamp01(t);
  return u < 0.5 ? 4 * u * u * u : 1 - Math.pow(-2 * u + 2, 3) / 2;
};

export type StampTiming = { stamp_in: number; stamp_from_scale: number };

export const stampScale = (f: number, timing: StampTiming): number => {
  if (f <= 0) return timing.stamp_from_scale;
  if (f >= timing.stamp_in) return 1;
  const from = timing.stamp_from_scale;
  return from + (1 - from) * outBack(f / timing.stamp_in);
};

export const easeBy = (name: Ease, t: number): number => {
  const u = clamp01(t);
  if (name === "in") return u * u * u;
  if (name === "out") return 1 - Math.pow(1 - u, 3);
  if (name === "inOut") return inOut(u);
  return u;
};
