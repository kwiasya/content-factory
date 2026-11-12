import { cameraAt, planeTransform } from "./camera.ts";
import { applyM, mul, scaleM, translate, worldMatrices } from "./rig.ts";
import { actorAt } from "./steps.ts";
import type { Deadprint } from "./tokens.ts";
import type { Aspect, Shot, ToonTimeline } from "./timeline.ts";

export type Box4 = [number, number, number, number];
export type FaceBox = { shot: string; cast: string; box: Box4 };

const shotAt = (shots: Shot[], r: number): Shot | null => {
  let hit: Shot | null = null;
  for (const s of shots) if (s.record_f <= r && (!hit || s.record_f >= hit.record_f)) hit = s;
  return hit && r < hit.record_f + hit.dur_f ? hit : null;
};

export const faceBoxes = (t: ToonTimeline, aspect: Aspect, record_f: number, dur_f: number, dp: Deadprint): FaceBox[] => {
  const info = t.aspects[aspect];
  if (!info) throw new Error(`aspect ${aspect} is not in the timeline`);
  const size = { width: info.reference_width, height: (info.height * info.reference_width) / info.width };
  const margin = dp.character.face_margin_u;
  const unions = new Map<string, FaceBox>();
  for (let r = record_f; r < record_f + dur_f; r++) {
    const shot = shotAt(t.shots, r);
    if (!shot) continue;
    const cam = shot.camera[aspect];
    if (!cam) throw new Error(`shot ${shot.id} has no camera for ${aspect}`);
    const f = r - shot.record_f;
    const cs = cameraAt(cam, Math.min(Math.max(f, 0), shot.dur_f), { timing: dp.timing_f, seed: shot.id, width: info.reference_width });
    const loc = shot.location === null ? null : t.locations[shot.location];
    const center: [number, number] = loc ? [loc.size[0] / 2, loc.size[1] / 2] : [0, 0];
    shot.actors.forEach((a, i) => {
      const rig = t.rigs[a.rig];
      if (!rig) throw new Error(`shot ${shot.id}: unknown rig ${a.rig}`);
      const st = actorAt(a, rig, f, shot.dur_f, dp.steps.character, dp.timing_f);
      const view = rig.views[st.view];
      if (!view) throw new Error(`actor ${a.cast}: unknown view ${st.view} in rig ${rig.id}`);
      if (!view.face || !view.face_box) return;
      const head = worldMatrices(view, st.pose)[view.face.part];
      if (!head) throw new Error(`rig ${rig.id} view ${st.view}: unknown face part ${view.face.part}`);
      const plane = shot.register === "splash" ? dp.planes.stage : dp.planes[a.plane];
      const pt = planeTransform(cs, plane, size, center);
      const m = [translate(pt.tx, pt.ty), scaleM(pt.scale), translate(st.x, st.y), scaleM(a.scale * (st.flip ? -1 : 1), a.scale), head].reduce(mul);
      const [u, v, w, h] = view.face_box;
      const pts = [
        [u - margin, v - margin],
        [u + w + margin, v - margin],
        [u - margin, v + h + margin],
        [u + w + margin, v + h + margin],
      ].map((p) => applyM(m, p as [number, number]));
      const x0 = Math.floor(Math.min(...pts.map((p) => p[0])));
      const y0 = Math.floor(Math.min(...pts.map((p) => p[1])));
      const x1 = Math.ceil(Math.max(...pts.map((p) => p[0])));
      const y1 = Math.ceil(Math.max(...pts.map((p) => p[1])));
      if (x1 <= 0 || y1 <= 0 || x0 >= size.width || y0 >= size.height) return;
      const id = `${shot.id}|${i}`;
      const prev = unions.get(id)?.box;
      const nx = prev ? Math.min(prev[0], x0) : x0;
      const ny = prev ? Math.min(prev[1], y0) : y0;
      const box: Box4 = [nx, ny, (prev ? Math.max(prev[0] + prev[2], x1) : x1) - nx, (prev ? Math.max(prev[1] + prev[3], y1) : y1) - ny];
      unions.set(id, { shot: shot.id, cast: a.cast, box });
    });
  }
  return [...unions.values()];
};
