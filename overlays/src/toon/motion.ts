import { clamp01, inOut } from "./ease.ts";
import { stepFrame } from "./steps.ts";
import type { Ease, PlaneName } from "./timeline.ts";
import { mixHex, type Deadprint } from "./tokens.ts";

export type MotionItem = { plane: PlaneName; i: number; pivot: [number, number] };
export type MotionKey = { at_f: number; opacity?: number; dx?: number; dy?: number; rot?: number; scale?: [number, number]; fill?: string; ease: Ease };
export type Motion =
  | { kind: "sway"; items: MotionItem[]; deg: number; period_f: number }
  | { kind: "key"; items: MotionItem[]; keys: MotionKey[]; loop_f: number | null; stagger_f: number }
  | { kind: "smoke"; plane: PlaneName; at: [number, number]; fill: string; n: number; rise: number; drift: number; r: [number, number]; period_f: number; opacity: number }
  | { kind: "flock"; plane: PlaneName; from: [number, number]; to: [number, number]; at_f: number; dur_f: number; n: number; size: number; spread: number; flap_f: number; fill: string }
  | { kind: "drift"; plane: PlaneName; box: [number, number, number, number]; n: number; r: [number, number]; vel: [number, number]; wobble: number; fill: string; opacity: number; twinkle: boolean }
  | { kind: "flow"; plane: PlaneName; path: [number, number][]; n: number; speed: number; r: number; fill: string; opacity: number };

export type MotionTokens = { steps: Pick<Deadprint["steps"], "bg_idle">; ambient: Pick<Deadprint["ambient"], "drift" | "flock"> };

const TAU = 2 * Math.PI;

const hash = (s: string): number => {
  let h = 2166136261;
  for (const c of s) h = Math.imul(h ^ c.codePointAt(0)!, 16777619);
  return h >>> 0;
};

const rng = (seed: string) => {
  let a = hash(seed);
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};

const n3 = (v: number): string => String(Math.round(v * 1000) / 1000);

const entrySeed = (seed: string, entry: number, i: number | string): string => `${seed}|m${entry}|${i}`;

const EASES: Record<Ease, (u: number) => number> = {
  linear: (u) => u,
  in: (u) => u * u * u,
  out: (u) => 1 - Math.pow(1 - u, 3),
  inOut,
};

type KeyState = { opacity: number; dx: number; dy: number; rot: number; sx: number; sy: number; fill: string | null };

const REST: KeyState = { opacity: 1, dx: 0, dy: 0, rot: 0, sx: 1, sy: 1, fill: null };

const keyStates = (keys: MotionKey[]): KeyState[] => {
  const out: KeyState[] = [];
  let prev = REST;
  for (const k of keys) {
    prev = {
      opacity: k.opacity ?? prev.opacity,
      dx: k.dx ?? prev.dx,
      dy: k.dy ?? prev.dy,
      rot: k.rot ?? prev.rot,
      sx: k.scale?.[0] ?? prev.sx,
      sy: k.scale?.[1] ?? prev.sy,
      fill: k.fill ?? prev.fill,
    };
    out.push(prev);
  }
  return out;
};

type KeyMotion = Extract<Motion, { kind: "key" }>;

const keyTime = (m: KeyMotion, j: number, fm: number, dp: MotionTokens): number => {
  if (m.loop_f === null) return fm - m.stagger_f * j;
  const t = stepFrame(fm, dp.steps.bg_idle) - m.stagger_f * j;
  return ((t % m.loop_f) + m.loop_f) % m.loop_f;
};

const keySegment = (m: KeyMotion, t: number): { a: KeyState; b: KeyState; p: number } | null => {
  const states = keyStates(m.keys);
  let k = -1;
  while (k + 1 < m.keys.length && m.keys[k + 1].at_f <= t) k++;
  if (k < 0) return null;
  if (k === m.keys.length - 1) return { a: states[k], b: states[k], p: 0 };
  const next = m.keys[k + 1];
  return { a: states[k], b: states[k + 1], p: EASES[next.ease](clamp01((t - m.keys[k].at_f) / (next.at_f - m.keys[k].at_f))) };
};

const lerp = (a: number, b: number, p: number): number => a + (b - a) * p;

const moves = (m: KeyMotion): boolean => m.keys.some((k) => k.dx !== undefined || k.dy !== undefined || k.rot !== undefined || k.scale !== undefined);

export const itemTransform = (motion: Motion[], plane: PlaneName, i: number, fm: number, seed: string, dp: MotionTokens): string | null => {
  const fs = stepFrame(fm, dp.steps.bg_idle);
  const parts: string[] = [];
  motion.forEach((m, k) => {
    if (m.kind !== "sway" && m.kind !== "key") return;
    const j = m.items.findIndex((it) => it.plane === plane && it.i === i);
    if (j < 0) return;
    const [px, py] = m.items[j].pivot;
    if (m.kind === "key") {
      if (!moves(m)) return;
      const seg = keySegment(m, keyTime(m, j, fm, dp));
      if (!seg) return;
      const { a, b, p } = seg;
      const v = (f: "dx" | "dy" | "rot" | "sx" | "sy") => lerp(a[f], b[f], p);
      parts.push(`translate(${n3(px + v("dx"))} ${n3(py + v("dy"))}) rotate(${n3(v("rot"))}) scale(${n3(v("sx"))} ${n3(v("sy"))}) translate(${n3(-px)} ${n3(-py)})`);
      return;
    }
    const phase = rng(entrySeed(seed, k, j))();
    parts.push(`rotate(${n3(m.deg * Math.sin(TAU * (fs / m.period_f + phase)))} ${px} ${py})`);
  });
  return parts.length ? parts.join(" ") : null;
};

export const itemPaint = (motion: Motion[], plane: PlaneName, i: number, base: string, fm: number, world: (hex: string) => string, dp: MotionTokens): { fill: string; opacity?: number } => {
  let fill = base;
  let opacity: number | undefined;
  for (const m of motion) {
    if (m.kind !== "key") continue;
    const j = m.items.findIndex((it) => it.plane === plane && it.i === i);
    if (j < 0) continue;
    const seg = keySegment(m, keyTime(m, j, fm, dp));
    if (!seg) continue;
    const { a, b, p } = seg;
    if (a.fill !== null || b.fill !== null) fill = mixHex(a.fill === null ? fill : world(a.fill), b.fill === null ? fill : world(b.fill), p);
    if (m.keys.some((k) => k.opacity !== undefined)) opacity = Math.round((opacity ?? 1) * lerp(a.opacity, b.opacity, p) * 1000) / 1000;
  }
  return opacity === undefined ? { fill } : { fill, opacity };
};

export type Prim = { el: "ellipse"; cx: number; cy: number; rx: number; ry: number; fill: string; opacity?: number } | { el: "path"; d: string; fill: string; opacity?: number };

const SMOKE = { sway_r0: 0.5, ry: 0.85 };
const FLOCK = { spread_y: 0.5, size: [0.75, 0.5], bob: 0.2, perch: [0.35, 0.3], wing_lift: 0.55, wing_mid: 0.45, wing_arch: 0.2, wing_dip: 0.12, wing_back: 0.08, belly: 0.3 };
const DRIFT_SPEED = [0.5, 1];

const n2 = (v: number): number => Math.round(v * 100) / 100;
const wrap = (v: number, len: number): number => ((v % len) + len) % len;
const dot = (cx: number, cy: number, rx: number, ry: number, fill: string, opacity?: number): Prim =>
  opacity === undefined ? { el: "ellipse", cx: n2(cx), cy: n2(cy), rx: n2(rx), ry: n2(ry), fill } : { el: "ellipse", cx: n2(cx), cy: n2(cy), rx: n2(rx), ry: n2(ry), fill, opacity: n2(opacity) };

const gull = (x: number, y: number, s: number, flap: number): string => {
  const h = s * FLOCK.wing_lift * flap;
  const mid = s * FLOCK.wing_mid;
  const top = -h * FLOCK.wing_arch;
  const p = (dx: number, dy: number) => `${n2(x + dx)} ${n2(y + dy)}`;
  return [
    `M ${p(-s, -h)}`,
    `Q ${p(-mid, top - s * FLOCK.wing_dip)} ${p(0, s * FLOCK.wing_dip)}`,
    `Q ${p(mid, top - s * FLOCK.wing_dip)} ${p(s, -h)}`,
    `Q ${p(mid, top + s * FLOCK.wing_back)} ${p(0, s * FLOCK.belly)}`,
    `Q ${p(-mid, top + s * FLOCK.wing_back)} ${p(-s, -h)} Z`,
  ].join(" ");
};

const pathPoint = (pts: [number, number][], s: number): [number, number] => {
  let left = s;
  for (let i = 0; i + 1 < pts.length; i++) {
    const [ax, ay] = pts[i];
    const [bx, by] = pts[i + 1];
    const len = Math.hypot(bx - ax, by - ay);
    if (left <= len && len > 0) return [ax + ((bx - ax) * left) / len, ay + ((by - ay) * left) / len];
    left -= len;
  }
  return pts[pts.length - 1];
};

const pathLength = (pts: [number, number][]): number => pts.slice(1).reduce((a, p, i) => a + Math.hypot(p[0] - pts[i][0], p[1] - pts[i][1]), 0);

const emit = (m: Motion, k: number, fm: number, seed: string, dp: MotionTokens): Prim[] => {
  const fs = stepFrame(fm, dp.steps.bg_idle);
  const each = (n: number, draw: (r: () => number, b: number) => Prim | null): Prim[] =>
    Array.from({ length: n }, (_, b) => draw(rng(entrySeed(seed, k, b)), b)).filter((p): p is Prim => p !== null);
  switch (m.kind) {
    case "smoke":
      return each(m.n, (r, b) => {
        const t = wrap(fs + (b * m.period_f) / m.n, m.period_f) / m.period_f;
        const rad = lerp(m.r[0], m.r[1], t);
        const x = m.at[0] + m.drift * t * t + m.r[0] * SMOKE.sway_r0 * Math.sin(TAU * (t + r()));
        return dot(x, m.at[1] - m.rise * t, rad, rad * SMOKE.ry, m.fill, m.opacity * 4 * t * (1 - t));
      });
    case "drift": {
      const [bx, by, bw, bh] = m.box;
      const [w0, w1] = dp.ambient.drift.wobble_period_f;
      return each(m.n, (r) => {
        const x0 = r() * bw;
        const y0 = r() * bh;
        const ph = r();
        const rad = lerp(m.r[0], m.r[1], r());
        const sp = DRIFT_SPEED[0] + DRIFT_SPEED[1] * r();
        const w = TAU * (fs / lerp(w0, w1, r()) + ph);
        const x = bx + wrap(x0 + m.vel[0] * sp * fs + m.wobble * Math.sin(w), bw);
        const y = by + wrap(y0 + m.vel[1] * sp * fs + m.wobble * Math.cos(w), bh);
        const op = m.twinkle ? (m.opacity * (1 + Math.sin(TAU * (fs / dp.ambient.drift.twinkle_period_f + ph)))) / 2 : m.opacity;
        return dot(x, y, rad, rad, m.fill, op);
      });
    }
    case "flow": {
      const len = pathLength(m.path);
      if (len <= 0) return [];
      const s0 = rng(entrySeed(seed, k, "flow"))() * (len / m.n);
      return each(m.n, (_, b) => {
        const [x, y] = pathPoint(m.path, wrap(s0 + (b * len) / m.n + m.speed * fm, len));
        return dot(x, y, m.r, m.r, m.fill, m.opacity);
      });
    }
    case "flock": {
      const { stagger_f, bob_period_f } = dp.ambient.flock;
      return each(m.n, (r, b) => {
        const ox = (r() - 0.5) * m.spread;
        const oy = (r() - 0.5) * m.spread * FLOCK.spread_y;
        const delay = b * stagger_f;
        const ph = r();
        const sz = m.size * (FLOCK.size[0] + FLOCK.size[1] * r());
        const t = (fm - m.at_f - delay) / m.dur_f;
        if (t < 0) return dot(m.from[0] + ox, m.from[1], sz * FLOCK.perch[0], sz * FLOCK.perch[1], m.fill);
        if (t >= 1) return null;
        const e = (t * (1 + t)) / 2;
        const x = m.from[0] + ox + (m.to[0] - m.from[0]) * e;
        const y = m.from[1] + (m.to[1] - m.from[1] + oy) * e + Math.sin(TAU * (fm / bob_period_f + ph)) * sz * FLOCK.bob;
        return { el: "path", d: gull(x, y, sz, Math.sin(TAU * (fs / m.flap_f + ph))), fill: m.fill };
      });
    }
    default:
      return [];
  }
};

export const ambientPrims = (motion: Motion[], plane: PlaneName, fm: number, seed: string, dp: MotionTokens): Prim[] =>
  motion.flatMap((m, k) => ("plane" in m && m.plane === plane ? emit(m, k, fm, seed, dp) : []));

export const motionFrame = (f: number, durF: number, deadpanFrom: number | null): number => Math.min(Math.max(f, 0), Math.min(durF, deadpanFrom ?? durF));

type Obj = Record<string, unknown>;
type Check = (v: unknown, path: string) => void;

const fail = (path: string, msg: string): never => {
  throw new Error(`${path}: ${msg}`);
};

const PLANES = ["sky", "far", "mid", "stage", "fg"] as const;
const KINDS = ["sway", "key", "smoke", "flock", "drift", "flow"] as const;
const EASE_NAMES = Object.keys(EASES);

const obj = (v: unknown, path: string): Obj => (typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Obj) : fail(path, "must be an object"));
const list = (v: unknown, path: string): unknown[] => (Array.isArray(v) ? v : fail(path, "must be a list"));
const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
const numC: Check = (v, p) => void (isNum(v) || fail(p, "must be a number"));
const intC: Check = (v, p) => void (Number.isInteger(v) || fail(p, "must be an integer"));
const posInt: Check = (v, p) => {
  intC(v, p);
  if ((v as number) <= 0) fail(p, "must be > 0");
};
const nonNeg: Check = (v, p) => {
  intC(v, p);
  if ((v as number) < 0) fail(p, "must be >= 0");
};
const nums = (n: number, shape: string): Check => (v, p) => void ((Array.isArray(v) && v.length === n && v.every(isNum)) || fail(p, `must be ${shape}`));
const pairC = nums(2, "[number, number]");
const boxC = nums(4, "[x, y, w, h]");
const hexC: Check = (v, p) => void ((typeof v === "string" && /^#[0-9A-Fa-f]{6}$/.test(v)) || fail(p, "must be a hex colour"));
const boolC: Check = (v, p) => void (typeof v === "boolean" || fail(p, "must be a boolean"));
const enumC = (allowed: readonly string[]): Check => (v, p) => void (allowed.includes(v as string) || fail(p, `must be one of ${allowed.join("|")}`));
const nullOr = (c: Check): Check => (v, p) => (v === null ? undefined : c(v, p));

const fields = (o: Obj, path: string, required: Record<string, Check>, optional: Record<string, Check> = {}): void => {
  for (const k of Object.keys(o)) if (!(k in required) && !(k in optional)) fail(`${path}.${k}`, "unknown field");
  for (const [k, c] of Object.entries(required)) {
    if (o[k] === undefined) fail(`${path}.${k}`, "is missing");
    c(o[k], `${path}.${k}`);
  }
  for (const [k, c] of Object.entries(optional)) if (o[k] !== undefined) c(o[k], `${path}.${k}`);
};

const itemsC: Check = (v, p) =>
  list(v, p).forEach((it, j) => fields(obj(it, `${p}[${j}]`), `${p}[${j}]`, { plane: enumC(PLANES), i: nonNeg, pivot: pairC }));

const keysC: Check = (v, p) => {
  const ks = list(v, p);
  if (ks.length === 0) fail(p, "must have at least 1 key");
  ks.forEach((kv, j) => {
    const kp = `${p}[${j}]`;
    const k = obj(kv, kp);
    fields(k, kp, { at_f: intC, ease: enumC(EASE_NAMES) }, { opacity: numC, dx: numC, dy: numC, rot: numC, scale: pairC, fill: hexC });
    if (j > 0 && (k.at_f as number) <= ((ks[j - 1] as Obj).at_f as number)) fail(`${kp}.at_f`, "must be after the previous key");
  });
};

const pathC: Check = (v, p) => {
  const pts = list(v, p);
  if (pts.length < 2) fail(p, "must have at least 2 points");
  pts.forEach((pt, j) => pairC(pt, `${p}[${j}]`));
};

const SPECS: Record<(typeof KINDS)[number], Record<string, Check>> = {
  sway: { items: itemsC, deg: numC, period_f: posInt },
  key: { items: itemsC, keys: keysC, loop_f: nullOr(posInt), stagger_f: nonNeg },
  smoke: { plane: enumC(PLANES), at: pairC, fill: hexC, n: posInt, rise: numC, drift: numC, r: pairC, period_f: posInt, opacity: numC },
  flock: { plane: enumC(PLANES), from: pairC, to: pairC, at_f: intC, dur_f: posInt, n: posInt, size: numC, spread: numC, flap_f: posInt, fill: hexC },
  drift: { plane: enumC(PLANES), box: boxC, n: posInt, r: pairC, vel: pairC, wobble: numC, fill: hexC, opacity: numC, twinkle: boolC },
  flow: { plane: enumC(PLANES), path: pathC, n: posInt, speed: numC, r: numC, fill: hexC, opacity: numC },
};

export const checkMotion = (v: unknown, path: string): void =>
  list(v, path).forEach((mv, k) => {
    const mp = `${path}[${k}]`;
    const m = obj(mv, mp);
    const kind = m.kind as (typeof KINDS)[number];
    enumC(KINDS)(kind, `${mp}.kind`);
    fields(m, mp, { kind: enumC(KINDS), ...SPECS[kind] });
  });
