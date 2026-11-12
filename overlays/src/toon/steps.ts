import { inOut } from "./ease.ts";
import type { Actor, ActorKey, Face, PartPose, Rig } from "./timeline.ts";

export const stepFrame = (f: number, n: number): number => f - (((f % n) + n) % n);

export type PoseTiming = { pose_move: number; anticipation: number; overshoot: number; anticipation_amt: number; overshoot_amt: number };

export type Pose = Record<string, PartPose>;

export type ActorState = {
  x: number;
  y: number;
  view: string;
  flip: boolean;
  face: Face;
  pose: Pose;
  poseName: string;
  cycle: string | null;
};

const track = (keys: ActorKey[], field: "x" | "y", base: number, f: number): number => {
  const pts = keys.filter((k) => typeof k[field] === "number");
  if (pts.length === 0 || f < pts[0].at_f) return base;
  for (let i = pts.length - 1; i >= 0; i--) {
    if (f < pts[i].at_f) continue;
    const a = pts[i];
    const b = pts[i + 1];
    const va = a[field] as number;
    if (!b) return va;
    return va + (((b[field] as number) - va) * (f - a.at_f)) / (b.at_f - a.at_f);
  }
  return base;
};

const segment = (t: number, len: number, from: number, to: number): number => from + (to - from) * (len <= 0 ? 1 : inOut(t / len));

export const poseWeight = (t: number, moveF: number, timing: PoseTiming): number => {
  const a = timing.anticipation;
  const o = timing.overshoot;
  const low = -timing.anticipation_amt;
  const high = 1 + timing.overshoot_amt;
  if (t <= 0) return 0;
  if (t < a) return segment(t, a, 0, low);
  if (t < a + moveF) return segment(t - a, moveF, low, high);
  if (t < a + moveF + o) return segment(t - a - moveF, o, high, 1);
  return 1;
};

const FIELDS = [
  ["rot", 0],
  ["dx", 0],
  ["dy", 0],
  ["scale", 1],
] as const;

const lerpPose = (a: Pose, b: Pose, w: number): Pose => {
  const out: Pose = {};
  for (const part of new Set([...Object.keys(a), ...Object.keys(b)])) {
    const p: PartPose = {};
    for (const [k, d] of FIELDS) {
      const va = a[part]?.[k] ?? d;
      p[k] = va + ((b[part]?.[k] ?? d) - va) * w;
    }
    out[part] = p;
  }
  return out;
};

export const actorAt = (actor: Actor, rig: Rig, f: number, durF: number, step: number, timing: PoseTiming): ActorState => {
  const fa = Math.min(Math.max(stepFrame(f, step), 0), Math.max(durF - 1, 0));
  const named = (name: string): Pose => {
    const p = rig.poses[name];
    if (!p) throw new Error(`actor ${actor.cast}: unknown pose ${name} in rig ${rig.id}`);
    return p;
  };
  const keys = [...actor.keys].sort((a, b) => a.at_f - b.at_f);
  let view = actor.view;
  let flip = actor.flip;
  let face = { ...actor.face };
  let poseName = actor.pose;
  let pose = named(actor.pose);
  for (const k of keys) {
    if (k.at_f > fa) break;
    if (k.view) view = k.view;
    if (typeof k.flip === "boolean") flip = k.flip;
    if (k.face) face = { ...face, ...k.face };
    if (!k.pose) continue;
    const next = keys.find((n) => n.pose && n.at_f > k.at_f && n.at_f <= fa);
    const until = next ? next.at_f : fa;
    const w = k.snap ? 1 : poseWeight(until - k.at_f, k.move_f ?? timing.pose_move, timing);
    pose = lerpPose(pose, named(k.pose), w);
    poseName = k.pose;
  }
  let cycle: string | null = null;
  const c = actor.cycles.find((x) => fa >= x.at_f && fa < x.at_f + x.dur_f);
  if (c) {
    const rc = rig.cycles?.[c.name];
    if (!rc) throw new Error(`actor ${actor.cast}: unknown cycle ${c.name} in rig ${rig.id}`);
    const n = rc.poses.length;
    const phase = ((((fa - c.at_f) % rc.period_f) + rc.period_f) % rc.period_f) / rc.period_f * n;
    const i = Math.floor(phase);
    pose = { ...pose, ...lerpPose(named(rc.poses[i]), named(rc.poses[(i + 1) % n]), phase - i) };
    cycle = c.name;
  }
  return { x: track(keys, "x", actor.x, fa), y: track(keys, "y", actor.y, fa), view, flip, face, pose, poseName, cycle };
};
