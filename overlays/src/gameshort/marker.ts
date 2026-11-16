// Pure geometry of the marker notes: a hand-drawn loop, an arrow with a head, a
// wavy underline, and label placement inside the safe zone. Seeded, no Math.random.

export type Pt = { x: number; y: number };

export const rng = (seed: number): (() => number) => {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};

const f1 = (v: number): string => (Math.round(v * 10) / 10).toString();

/** Catmull-Rom through points as cubic Beziers. */
export const smoothPath = (pts: Pt[]): string => {
  if (pts.length < 2) return "";
  let d = `M${f1(pts[0].x)} ${f1(pts[0].y)}`;
  for (let i = 0; i < pts.length - 1; i++) {
    const p0 = pts[Math.max(0, i - 1)];
    const p1 = pts[i];
    const p2 = pts[i + 1];
    const p3 = pts[Math.min(pts.length - 1, i + 2)];
    const c1 = { x: p1.x + (p2.x - p0.x) / 6, y: p1.y + (p2.y - p0.y) / 6 };
    const c2 = { x: p2.x - (p3.x - p1.x) / 6, y: p2.y - (p3.y - p1.y) / 6 };
    d += ` C${f1(c1.x)} ${f1(c1.y)} ${f1(c2.x)} ${f1(c2.y)} ${f1(p2.x)} ${f1(p2.y)}`;
  }
  return d;
};

/** A hand-drawn loop around (cx, cy): starts upper left, runs clockwise a bit more
 * than one turn, with a slow radius drift so the overlap does not close on itself. */
export const loopPoints = (c: Pt, rx: number, ry: number, rotDeg: number, seed: number): Pt[] => {
  const r = rng(seed);
  const wob = [r() * Math.PI * 2, r() * Math.PI * 2];
  const a0 = Math.PI * (1.1 + 0.08 * r());
  const sweep = Math.PI * 2 * 1.1;
  const rot = (rotDeg * Math.PI) / 180;
  const n = 72;
  const pts: Pt[] = [];
  for (let i = 0; i <= n; i++) {
    const u = i / n;
    const a = a0 + sweep * u;
    const k = 1 + 0.03 * Math.sin(2 * a + wob[0]) + 0.015 * Math.sin(3 * a + wob[1]) + 0.06 * u - 0.03;
    const x = Math.cos(a) * rx * k;
    const y = Math.sin(a) * ry * k;
    pts.push({ x: c.x + x * Math.cos(rot) - y * Math.sin(rot), y: c.y + x * Math.sin(rot) + y * Math.cos(rot) });
  }
  return pts;
};

export const nearest = (pts: Pt[], p: Pt): Pt =>
  pts.reduce((b, q) => ((q.x - p.x) ** 2 + (q.y - p.y) ** 2 < (b.x - p.x) ** 2 + (b.y - p.y) ** 2 ? q : b), pts[0]);

/** Arrow from `from` to `to`, slightly bowed; returns the shaft path and the head path. */
export const arrowPaths = (from: Pt, to: Pt, head: number, bow = 0.12): { shaft: string; head: string } => {
  const dx = to.x - from.x;
  const dy = to.y - from.y;
  const len = Math.hypot(dx, dy) || 1;
  const nx = -dy / len;
  const ny = dx / len;
  const ctrl = { x: (from.x + to.x) / 2 + nx * len * bow, y: (from.y + to.y) / 2 + ny * len * bow };
  const shaft = `M${f1(from.x)} ${f1(from.y)} Q${f1(ctrl.x)} ${f1(ctrl.y)} ${f1(to.x)} ${f1(to.y)}`;
  const tx = to.x - ctrl.x;
  const ty = to.y - ctrl.y;
  const tl = Math.hypot(tx, ty) || 1;
  const bx = -tx / tl;
  const by = -ty / tl;
  const wing = (deg: number): Pt => {
    const a = (deg * Math.PI) / 180;
    return { x: to.x + head * (bx * Math.cos(a) - by * Math.sin(a)), y: to.y + head * (bx * Math.sin(a) + by * Math.cos(a)) };
  };
  const w1 = wing(32);
  const w2 = wing(-32);
  return { shaft, head: `M${f1(w1.x)} ${f1(w1.y)} L${f1(to.x)} ${f1(to.y)} L${f1(w2.x)} ${f1(w2.y)}` };
};

/** A slightly wavy underline of half-length rx centred on c. */
export const underlinePath = (c: Pt, rx: number, seed: number): string => {
  const r = rng(seed);
  const ph = r() * Math.PI * 2;
  const pts: Pt[] = [];
  for (let i = 0; i <= 16; i++) {
    const u = i / 16;
    pts.push({ x: c.x - rx + 2 * rx * u, y: c.y + 5 * Math.sin(u * Math.PI * 2.2 + ph) - 6 * u });
  }
  return smoothPath(pts);
};

/** Keep a label box of w × h centred at p inside [x0, x1] × [y0, y1]. */
export const clampBox = (p: Pt, w: number, h: number, x: [number, number], y: [number, number]): Pt => ({
  x: Math.min(Math.max(p.x, x[0] + w / 2), x[1] - w / 2),
  y: Math.min(Math.max(p.y, y[0] + h / 2), y[1] - h / 2),
});

/** Point where the arrow leaves a label box (centre c, w × h) towards target t. */
export const boxExit = (c: Pt, w: number, h: number, t: Pt, gap: number): Pt => {
  const dx = t.x - c.x;
  const dy = t.y - c.y;
  const sx = dx === 0 ? Infinity : w / 2 / Math.abs(dx);
  const sy = dy === 0 ? Infinity : h / 2 / Math.abs(dy);
  const s = Math.min(sx, sy);
  const len = Math.hypot(dx, dy) || 1;
  return { x: c.x + dx * s + (dx / len) * gap, y: c.y + dy * s + (dy / len) * gap };
};

export type Box = { x0: number; y0: number; x1: number; y1: number };

/** The drawn label of a note: its centre (offset from the anchor, kept inside the safe zone)
 * and its box, padded for glyph overhang (`pad` each side) and tilted by `tiltDeg`. */
export const labelBox = (
  a: Pt, dx: number, dy: number, w: number, h: number, tiltDeg: number,
  safeX: [number, number], safeY: [number, number], pad = 24,
): { c: Pt; w: number; h: number; box: Box } => {
  const tilt = (Math.abs(tiltDeg) * Math.PI) / 180;
  const bw = (w + 2 * pad) * Math.cos(tilt) + h * Math.sin(tilt);
  const bh = (w + 2 * pad) * Math.sin(tilt) + h * Math.cos(tilt);
  const c = clampBox({ x: a.x + dx, y: a.y + dy }, bw, bh, safeX, safeY);
  return { c, w: bw, h: bh, box: { x0: c.x - bw / 2, y0: c.y - bh / 2, x1: c.x + bw / 2, y1: c.y + bh / 2 } };
};

export const boxesOverlap = (a: Box, b: Box): boolean => a.x0 < b.x1 && b.x0 < a.x1 && a.y0 < b.y1 && b.y0 < a.y1;
