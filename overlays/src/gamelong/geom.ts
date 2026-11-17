// Frame geometry shared by the props builder and the composition. Pure (node --test).
import type { Chapter, Shot } from "./types.ts";

export const clamp01 = (v: number): number => (v < 0 ? 0 : v > 1 ? 1 : v);
export const easeInOut = (v: number): number => (1 - Math.cos(Math.PI * clamp01(v))) / 2;

export type Cam = { x: number; y: number; zoom: number };

/** A still's camera on frame f: eased in-out between keys [frame, x, y, zoom], held past the ends. */
export const moveAt = (move: [number, number, number, number][] | null, f: number, W = 1920, H = 1080): Cam => {
  if (!move || !move.length) return { x: W / 2, y: H / 2, zoom: 1 };
  if (f <= move[0][0]) return { x: move[0][1], y: move[0][2], zoom: move[0][3] };
  const last = move[move.length - 1];
  if (f >= last[0]) return { x: last[1], y: last[2], zoom: last[3] };
  let i = 0;
  while (move[i + 1][0] <= f) i++;
  const a = move[i];
  const b = move[i + 1];
  const u = easeInOut((f - a[0]) / Math.max(1, b[0] - a[0]));
  return { x: a[1] + (b[1] - a[1]) * u, y: a[2] + (b[2] - a[2]) * u, zoom: a[3] + (b[3] - a[3]) * u };
};

/** A point of the still (layout px of the 1920×1080 image) on screen under camera c. */
export const onScreen = (p: { x: number; y: number }, c: Cam, W = 1920, H = 1080): { x: number; y: number } => ({
  x: (p.x - c.x) * c.zoom + W / 2,
  y: (p.y - c.y) * c.zoom + H / 2,
});

/** Opacity of the black over the picture on frame f: the dips (a triangle of `dipF` frames centred on each
 * chapter cut) and the tail. */
export const blackAt = (f: number, dips: number[], dipF: number, blackFrom: number): number => {
  if (f >= blackFrom) return 1;
  let v = 0;
  const half = dipF / 2;
  // Full black on the two frames either side of the cut, linear ramps out to ±dipF/2.
  for (const d of dips) v = Math.max(v, (half - Math.abs(f + 0.5 - d)) / Math.max(1, half - 1));
  return clamp01(v);
};

/** The shot on frame f (null in the tail). */
export const shotAt = (shots: Shot[], f: number): Shot | null => shots.find((s) => f >= s.from_f && f < s.to_f) ?? null;

/** Frame ranges of the chapters as `a-b` (inclusive) for `section --frames`. */
export const chapterRanges = (chapters: Chapter[], total: number): { n: number; frames: string }[] =>
  chapters.map((c, i) => ({ n: c.n, frames: `${c.from_f}-${(i === chapters.length - 1 ? total : c.to_f) - 1}` }));

/** The plate frame a video shot shows on video frame f: floor((f − from) × rate), and under a part card (`slow`)
 * the plate goes on from where it was at the card's start at `k` × that rate. Clamped to the plate. The composition
 * and the anchor keying both use this, so notes stay on their points through the slowed frames. */
export const plateFrameAt = (sh: Pick<Shot, "from_f" | "plate" | "slow">, f: number): number => {
  const p = sh.plate;
  const n = p?.frames ?? 1;
  const r = p?.rate ?? 1;
  const s = sh.slow;
  const v = s && f >= s.from_f ? (s.from_f - sh.from_f) * r + (f - s.from_f) * r * s.k : (f - sh.from_f) * r;
  return Math.min(n - 1, Math.max(0, Math.floor(v + 1e-9)));
};
