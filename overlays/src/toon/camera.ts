import { clamp01, easeBy, inOut } from "./ease.ts";
import type { Aspect, AspectCamera, AspectInfo, Shot } from "./timeline.ts";
import type { PlaneTokens } from "./tokens.ts";

export type CameraState = { x: number; y: number; zoom: number };
export type CameraTiming = { whip: number; snap_zoom: number; snap_zoom_scale: number; shake: number; shake_px: number };
export type CameraContext = { timing: CameraTiming; seed: string; width: number; travelW: number };
export type CameraTokens = { timing_f: CameraTiming; whip: { travel_w: number } };
export type PlaneTransform = { tx: number; ty: number; scale: number };

const hashSeed = (s: string): number => {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return h >>> 0;
};

export const rand = (seed: string, f: number, axis: number): number => {
  let x = hashSeed(`${seed}|${f}|${axis}`);
  x = Math.imul(x ^ (x >>> 15), x | 1);
  x ^= x + Math.imul(x ^ (x >>> 7), x | 61);
  return (((x ^ (x >>> 14)) >>> 0) / 4294967296) * 2 - 1;
};

const progress = (f: number, at: number, dur: number): number => (dur <= 0 ? (f >= at ? 1 : 0) : clamp01((f - at) / dur));

export const cameraPath = (cam: AspectCamera, f: number): CameraState => {
  let from: CameraState = { x: cam.x, y: cam.y, zoom: cam.zoom };
  let fromF = 0;
  for (const k of cam.keys) {
    if (f >= k.at_f) {
      from = { x: k.x, y: k.y, zoom: k.zoom };
      fromF = k.at_f;
      continue;
    }
    if (f <= fromF) return from;
    const p = easeBy(k.ease, (f - fromF) / (k.at_f - fromF));
    return { x: from.x + (k.x - from.x) * p, y: from.y + (k.y - from.y) * p, zoom: from.zoom + (k.zoom - from.zoom) * p };
  }
  return from;
};

export const cameraAt = (cam: AspectCamera, f: number, ctx: CameraContext): CameraState => {
  const base = cameraPath(cam, f);
  const m = cam.move;
  if (!m) return base;
  const t = ctx.timing;
  switch (m.kind) {
    case "push": {
      const p = inOut(progress(f, m.at_f, m.dur_f));
      return { ...base, zoom: base.zoom + (m.to_zoom - base.zoom) * p };
    }
    case "pan": {
      const p = inOut(progress(f, m.at_f, m.dur_f));
      return { ...base, x: base.x + (m.to_x - base.x) * p, y: base.y + (m.to_y - base.y) * p };
    }
    case "whip": {
      const p = inOut(progress(f, m.at_f, t.whip));
      return { ...base, x: base.x + ((ctx.travelW * ctx.width) / base.zoom) * p };
    }
    case "snap_zoom": {
      const p = inOut(progress(f, m.at_f, t.snap_zoom));
      return { ...base, zoom: base.zoom * (1 + (t.snap_zoom_scale - 1) * p) };
    }
    case "shake": {
      if (f < m.at_f || f >= m.at_f + t.shake) return base;
      const amp = (t.shake_px * (1 - (f - m.at_f) / t.shake)) / base.zoom;
      return { ...base, x: base.x + amp * rand(ctx.seed, f, 0), y: base.y + amp * rand(ctx.seed, f, 1) };
    }
  }
};

export const cameraContext = (shot: Pick<Shot, "id">, info: Pick<AspectInfo, "reference_width">, dp: CameraTokens): CameraContext => ({
  timing: dp.timing_f,
  seed: shot.id,
  width: info.reference_width,
  travelW: dp.whip.travel_w,
});

export const shotCameraAt = (shot: Shot, aspect: Aspect, info: AspectInfo, f: number, dp: CameraTokens): CameraState => {
  const cam = shot.camera[aspect];
  if (!cam) throw new Error(`shot ${shot.id} has no camera for ${aspect}`);
  return cameraAt(cam, Math.min(Math.max(f, 0), shot.dur_f), cameraContext(shot, info, dp));
};

export const planeTransform = (
  cam: CameraState,
  plane: PlaneTokens,
  canvas: { width: number; height: number },
  center: [number, number],
): PlaneTransform => {
  const k = plane.parallax;
  const cx = center[0] + k * (cam.x - center[0]);
  const cy = center[1] + k * (cam.y - center[1]);
  const scale = 1 + k * (cam.zoom - 1);
  return { tx: canvas.width / 2 - cx * scale, ty: canvas.height / 2 - cy * scale, scale };
};

export const screenToPlane = (t: PlaneTransform, p: [number, number]): [number, number] => [
  (p[0] - t.tx) / t.scale,
  (p[1] - t.ty) / t.scale,
];
