import { planeTransform, shotCameraAt, type CameraState, type PlaneTransform } from "./camera.ts";
import { burstCenter, whipStreaks, type Streak } from "./fxMath.ts";
import { ambientPrims, itemPaint, itemTransform, motionFrame, type Prim } from "./motion.ts";
import { breath, isBlinking } from "./rig/idle.ts";
import { shotActorAt, type ActorState } from "./steps.ts";
import { PLANES, type Aspect, type PlaneName, type Shot, type ToonTimeline } from "./timeline.ts";
import type { Deadprint } from "./tokens.ts";
import { actorEnv, worldColor } from "./world.ts";

export type ItemState = { paint: { fill: string; opacity?: number }; transform: string | null };
export type PlaneState = { transform: PlaneTransform; items: ItemState[]; prims: Prim[] };
export type ActorFrame = { state: ActorState; breath: number; blink: boolean };
export type FrameState = {
  camera: CameraState;
  fm: number;
  planes: Partial<Record<PlaneName, PlaneState>>;
  actors: ActorFrame[];
  burst: [number, number] | null;
  streaks: Streak[];
};

export const frameState = (t: ToonTimeline, shot: Shot, aspect: Aspect, f: number, dp: Deadprint): FrameState => {
  const info = t.aspects[aspect];
  if (!info) throw new Error(`aspect ${aspect} is not in the timeline`);
  const size = { width: info.reference_width, height: (info.height * info.reference_width) / info.width };
  const cam = shotCameraAt(shot, aspect, info, f, dp);
  const fm = motionFrame(f, shot.dur_f, shot.deadpan_from_f);
  const step = dp.steps.character;
  const actors = shot.actors.map((a, i): ActorFrame => {
    const state = shotActorAt(shot, i, t.rigs[a.rig], f, dp);
    const env = actorEnv(shot, a, i, f, dp);
    return {
      state,
      breath: breath(env.seed, env.f, { inCycle: state.cycle !== null, deadpanFrom: env.deadpanFrom }, dp.timing_f, step),
      blink: isBlinking(env.seed, env.f, dp.timing_f, step),
    };
  });
  const whip = shot.camera[aspect]?.move?.kind === "whip";
  const streaks = whip ? whipStreaks(shotCameraAt(shot, aspect, info, f - 1, dp), cam, size, dp.whip, `${shot.id}|${f}`) : [];
  if (shot.register === "splash" || shot.location === null)
    return { camera: cam, fm, planes: {}, actors, burst: burstCenter(shot, t.rigs, cam, size, f, dp), streaks };
  const location = t.locations[shot.location];
  const haze = shot.key.haze;
  if (haze === undefined) throw new Error(`scene key ${shot.key.name} has no haze for plate ${shot.id}-${aspect}`);
  const center: [number, number] = [location.size[0] / 2, location.size[1] / 2];
  const planes: Partial<Record<PlaneName, PlaneState>> = {};
  for (const plane of PLANES) {
    const world = (hex: string) => worldColor(hex, plane, shot.key, dp);
    planes[plane] = {
      transform: planeTransform(cam, dp.planes[plane], size, center),
      items: (location.planes[plane] ?? []).map((item, i) => ({
        paint: itemPaint(shot.motion, plane, i, world(item.fill === "haze" ? haze : item.fill), fm, world, dp),
        transform: itemTransform(shot.motion, plane, i, fm, shot.id, dp),
      })),
      prims: ambientPrims(shot.motion, plane, fm, shot.id, dp),
    };
  }
  return { camera: cam, fm, planes, actors, burst: null, streaks };
};
