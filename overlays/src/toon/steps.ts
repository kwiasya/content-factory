import type { Actor, ActorKey, Face } from "./timeline.ts";

export const stepFrame = (f: number, n: number): number => f - (((f % n) + n) % n);

export type ActorState = { x: number; y: number; pose: string; view: string; face: Face };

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

export const actorAt = (actor: Actor, f: number, durF: number, step: number): ActorState => {
  const fa = Math.min(Math.max(stepFrame(f, step), 0), Math.max(durF - 1, 0));
  const keys = [...actor.keys].sort((a, b) => a.at_f - b.at_f);
  let pose = actor.pose;
  let view = actor.view;
  let face = { ...actor.face };
  for (const k of keys) {
    if (k.at_f > fa) break;
    if (k.pose) pose = k.pose;
    if (k.view) view = k.view;
    if (k.face) face = { ...face, ...k.face };
  }
  return { x: track(keys, "x", actor.x, fa), y: track(keys, "y", actor.y, fa), pose, view, face };
};
