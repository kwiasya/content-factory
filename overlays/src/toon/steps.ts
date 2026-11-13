import { rand } from "./camera.ts";
import { easeBy, inOut } from "./ease.ts";
import type { Actor, ActorKey, Face, PartPose, Rig, Shot } from "./timeline.ts";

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
    return va + ((b[field] as number) - va) * easeBy(b.ease ?? "linear", (f - a.at_f) / (b.at_f - a.at_f));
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

const overlay = (pose: Pose, add: Pose): Pose => {
  const out: Pose = { ...pose };
  for (const [part, o] of Object.entries(add)) {
    const p = pose[part] ?? {};
    out[part] = {
      ...p,
      rot: (p.rot ?? 0) + (o.rot ?? 0),
      dx: (p.dx ?? 0) + (o.dx ?? 0),
      dy: (p.dy ?? 0) + (o.dy ?? 0),
      scale: (p.scale ?? 1) * (o.scale ?? 1),
    };
  }
  return out;
};

export type IdleEnv = { seed: string; deadpanFrom: number | null };

const ROOT = "root";

const idleAt = (actor: Actor, rig: Rig, fa: number, step: number, env: IdleEnv): { add: Pose; dx: number; dy: number } => {
  const idle = actor.idle === null ? undefined : rig.idles?.[actor.idle];
  if (!idle) {
    if (actor.idle !== null) throw new Error(`actor ${actor.cast}: unknown idle ${actor.idle} in rig ${rig.id}`);
    return { add: {}, dx: 0, dy: 0 };
  }
  const fi = env.deadpanFrom === null ? fa : Math.min(fa, stepFrame(env.deadpanFrom, step));
  const add: Pose = {};
  let dx = 0;
  let dy = 0;
  const seeded = (rand(`${env.seed}|idle`, 0, 0) + 1) / 2;
  for (const [part, p] of Object.entries(idle.parts)) {
    const phase = p.phase + seeded;
    const w = Math.sin(2 * Math.PI * (fi / p.period_f + phase));
    if (part === ROOT) {
      dx = (p.dx ?? 0) * w * actor.scale;
      dy = (p.dy ?? 0) * w * actor.scale;
      continue;
    }
    add[part] = { rot: (p.rot ?? 0) * w, dx: (p.dx ?? 0) * w, dy: (p.dy ?? 0) * w };
  }
  return { add, dx, dy };
};

export const actorAt = (
  actor: Actor,
  rig: Rig,
  f: number,
  durF: number,
  step: number,
  timing: PoseTiming,
  env?: IdleEnv,
): ActorState => {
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
  let add: Pose = {};
  for (const k of keys) {
    if (k.at_f > fa) break;
    if (k.view) view = k.view;
    if (typeof k.flip === "boolean") flip = k.flip;
    if (k.face) face = { ...face, ...k.face };
    if (k.add) {
      const next = keys.find((n) => n.add && n.at_f > k.at_f && n.at_f <= fa);
      const until = next ? next.at_f : fa;
      const w = k.snap ? 1 : poseWeight(until - k.at_f, k.move_f ?? timing.pose_move, timing);
      add = lerpPose(add, k.add, w);
    }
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
  pose = overlay(pose, add);
  const idle = env ? idleAt(actor, rig, fa, step, env) : { add: {}, dx: 0, dy: 0 };
  pose = overlay(pose, idle.add);
  return { x: track(keys, "x", actor.x, fa) + idle.dx, y: track(keys, "y", actor.y, fa) + idle.dy, view, flip, face, pose, poseName, cycle };
};

export type ActorTokens = { steps: { character: number }; timing_f: PoseTiming };

export const shotActorAt = (shot: Pick<Shot, "id" | "actors" | "dur_f" | "deadpan_from_f">, index: number, rig: Rig, f: number, dp: ActorTokens): ActorState => {
  const actor = shot.actors[index];
  return actorAt(actor, rig, f, shot.dur_f, dp.steps.character, dp.timing_f, { seed: `${shot.id}|${actor.cast}|${index}`, deadpanFrom: shot.deadpan_from_f });
};
