// Scene anchors of the game-mechanics short. The plate renderer writes one JSON row per
// plate frame (anchors-<lang>.jsonl: {frame, points: {NAME: {x, y, ok}}}); a note follows
// its anchor through the moving camera by reading that point on every frame it is on.
// Pure (node --test): no DOM, no Remotion.

import type { Anchor } from "./types.ts";

export type Pt = { x: number; y: number };

export type AnchorRow = {
  frame: number;
  points: Record<string, { x: number; y: number; ok?: boolean }>;
  /** Screen boxes drawn in the plate on this frame (counters), labels must avoid them. */
  boxes?: { cls: string; r: [number, number, number, number] }[];
};

/** Parse anchors-<lang>.jsonl; rows must be frames 0..n-1 in order. */
export const parseAnchorRows = (text: string): AnchorRow[] => {
  const rows = text.split("\n").filter((l) => l.trim()).map((l) => JSON.parse(l) as AnchorRow);
  rows.forEach((r, i) => {
    if (r.frame !== i) throw new Error(`gameshort anchors: row ${i} is frame ${r.frame}, rows must be frames 0..n-1`);
  });
  return rows;
};

/** One use of an anchor: the frames [from, to] during which a note is drawn on it. */
export type AnchorUse = { anchor: string; from: number; to: number; what: string };

const r2 = (v: number): number => Math.round(v * 100) / 100;

/** Keyed anchors (one key per frame) for every use, merged per name. A point that is
 * missing or behind the camera (`ok: false`) on a frame of a use is an error naming it. */
export const keyAnchors = (rows: AnchorRow[], uses: AnchorUse[]): Record<string, Anchor> => {
  const frames = new Map<string, Map<number, [number, number, number]>>();
  for (const u of uses) {
    if (u.from > u.to) throw new Error(`gameshort anchors: ${u.what} runs backwards (${u.from} > ${u.to})`);
    const from = Math.max(0, u.from);
    const to = Math.min(rows.length - 1, u.to);
    if (from > u.from || to < u.to) throw new Error(`gameshort anchors: ${u.what} frames ${u.from}–${u.to} run outside the plate's 0–${rows.length - 1}`);
    const m = frames.get(u.anchor) ?? new Map<number, [number, number, number]>();
    frames.set(u.anchor, m);
    for (let f = from; f <= to; f++) {
      const p = rows[f].points[u.anchor];
      if (!p) throw new Error(`gameshort anchors: no point "${u.anchor}" on frame ${f} (${u.what})`);
      if (p.ok === false) throw new Error(`gameshort anchors: point "${u.anchor}" is behind the camera on frame ${f} (${u.what})`);
      m.set(f, [f, r2(p.x), r2(p.y)]);
    }
  }
  const out: Record<string, Anchor> = {};
  for (const [name, m] of frames) out[name] = { keys: [...m.values()].sort((a, b) => a[0] - b[0]) };
  return out;
};

/** The anchor's position on frame f: static, or linear between keys, held past the ends. */
export const anchorAt = (a: Anchor | undefined, name: string, f: number): Pt => {
  if (!a) throw new Error(`gameshort: no anchor "${name}"`);
  if ("x" in a) return { x: a.x, y: a.y };
  const k = a.keys;
  if (!k.length) throw new Error(`gameshort: anchor "${name}" has no keys`);
  if (f <= k[0][0]) return { x: k[0][1], y: k[0][2] };
  // Binary search: keys are sorted by frame.
  let lo = 0;
  let hi = k.length - 1;
  if (f >= k[hi][0]) return { x: k[hi][1], y: k[hi][2] };
  while (hi - lo > 1) {
    const mid = (lo + hi) >> 1;
    if (k[mid][0] <= f) lo = mid;
    else hi = mid;
  }
  const u = (f - k[lo][0]) / (k[hi][0] - k[lo][0]);
  return { x: k[lo][1] + (k[hi][1] - k[lo][1]) * u, y: k[lo][2] + (k[hi][2] - k[lo][2]) * u };
};
