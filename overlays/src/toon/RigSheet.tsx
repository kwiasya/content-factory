import React from "react";
import { AbsoluteFill } from "remotion";
import { Actor, Prims } from "./layers/Actor";
import { applyM, partBox, worldMatrices, type Box } from "./rig.ts";
import { mouthPrims, roundRectPath } from "./rig/faceParts.ts";
import { handPrims } from "./rig/hands.ts";
import { facePalette } from "./rig/shading.ts";
import { actorAt, type ActorState } from "./steps.ts";
import { tokens } from "./theme.ts";
import type { Actor as TimelineActor, Face, Rig, RigView, ToonTimeline } from "./timeline.ts";
import { useFaces } from "./useFonts.ts";
import type { ActorEnv } from "./world.ts";

export type ToonRigSheetProps = { timeline: ToonTimeline; rigId: string };

const W = 1920;
const M = 60;
const GAP = 16;
const LABEL = 30;
const HEAD = 40;
const VIEW_H = 560;
const FACE_T = 170;
const MOUTH_T = 88;
const HAND_T = 150;
const POSE_W = 210;
const POSE_H = 300;

export const findRig = (t: ToonTimeline, id: string): Rig => {
  const r = t.rigs[id];
  if (!r) throw new Error(`unknown rig ${id}`);
  return r;
};

const SHEET_ENV: ActorEnv = { f: 0, seed: "sheet", tint: [tokens.dp.color.paper, 0], keyDeg: 315, register: "flat", rim: null, silhouette: null, deadpanFrom: 0, splashInk: tokens.dp.color.ink_soft };

const union = (bs: Box[]): Box => {
  const x = Math.min(...bs.map((b) => b.x));
  const y = Math.min(...bs.map((b) => b.y));
  return { x, y, w: Math.max(...bs.map((b) => b.x + b.w)) - x, h: Math.max(...bs.map((b) => b.y + b.h)) - y };
};

const partsBox = (view: RigView, ids?: Set<string>): Box => {
  const mats = worldMatrices(view, {});
  return union(
    view.parts
      .filter((p) => !ids || ids.has(p.id))
      .map((p) => {
        const b = partBox(p.shape, p.dir);
        const pts = [applyM(mats[p.id], [b.x, b.y]), applyM(mats[p.id], [b.x + b.w, b.y]), applyM(mats[p.id], [b.x, b.y + b.h]), applyM(mats[p.id], [b.x + b.w, b.y + b.h])];
        return union(pts.map(([x, y]) => ({ x, y, w: 0, h: 0 })));
      }),
  );
};

const headIds = (view: RigView): Set<string> => {
  const out = new Set<string>();
  if (!view.face) return out;
  const head = view.face.part;
  const byId = new Map(view.parts.map((p) => [p.id, p]));
  for (const p of view.parts) for (let q: typeof p | undefined = p; q; q = q.parent === null ? undefined : byId.get(q.parent)) if (q.id === head) out.add(p.id);
  return out;
};

const square = (b: Box, pad: number): string => {
  const s = Math.max(b.w, b.h) + 2 * pad;
  return `${b.x + b.w / 2 - s / 2} ${b.y + b.h / 2 - s / 2} ${s} ${s}`;
};

const fit = (b: Box, w: number, h: number, pad: number): string => {
  const bw = b.w + 2 * pad;
  const bh = b.h + 2 * pad;
  const s = Math.max(bw / w, bh / h);
  return `${b.x + b.w / 2 - (w * s) / 2} ${b.y + b.h / 2 - (h * s) / 2} ${w * s} ${h * s}`;
};

const baseFace = (rig: Rig): Face => ({
  eyes: rig.defaults.eyes ?? "open",
  brows: rig.defaults.brows ?? "neutral",
  mouth: rig.defaults.mouth ?? "X",
  gaze: rig.defaults.gaze ?? "center",
  hands: rig.defaults.hands ?? "open",
});

const restState = (view: string, face: Face): ActorState => ({ x: 0, y: 0, view, flip: false, face, pose: {}, poseName: "rest", cycle: null });

type Section = { title: string; tiles: { label: string; w: number; h: number; draw: React.ReactNode }[] };

const rowHeight = (s: Section) => Math.max(...s.tiles.map((t) => t.h)) + LABEL;

const layoutRows = (s: Section) => {
  const rows: Section["tiles"][] = [[]];
  let x = 0;
  for (const t of s.tiles) {
    if (x + t.w > W - 2 * M && rows[rows.length - 1].length) {
      rows.push([]);
      x = 0;
    }
    rows[rows.length - 1].push(t);
    x += t.w + GAP;
  }
  return rows;
};

export const rigSheetSections = (rig: Rig): Section[] => {
  const dp = tokens.dp;
  const ch = dp.character;
  const views = Object.keys(rig.views);
  const v0 = views.includes(rig.defaults.view) ? rig.defaults.view : views[0];
  const view = rig.views[v0];
  const face = baseFace(rig);
  const body = partsBox(view);
  const actorSvg = (state: ActorState, viewBox: string, w: number, h: number) => (
    <svg width={w} height={h} viewBox={viewBox}>
      <Actor rig={rig} state={state} scale={1} env={SHEET_ENV} />
    </svg>
  );
  const head = view.face ? partsBox(view, headIds(view)) : body;
  const headTile = (label: string, f: Partial<Face>) => ({ label, w: FACE_T, h: FACE_T, draw: actorSvg(restState(v0, { ...face, ...f }), square(head, 14), FACE_T, FACE_T) });
  const sections: Section[] = [
    {
      title: "views at rest",
      tiles: views.map((v) => {
        const b = partsBox(rig.views[v]);
        const w = Math.min(560, Math.max(260, (VIEW_H * (b.w + 80)) / (b.h + 80)));
        return { label: v, w, h: VIEW_H, draw: actorSvg(restState(v, face), fit(b, w, VIEW_H, 40), w, VIEW_H) };
      }),
    },
  ];
  if (view.face) {
    const vf = view.face;
    const pal = facePalette(vf.skin, SHEET_ENV, dp);
    sections.push({ title: "eyes", tiles: ch.sets.eyes.map((e) => headTile(e, { eyes: e })) });
    sections.push({ title: "brows", tiles: ch.sets.brows.map((b) => headTile(b, { brows: b })) });
    sections.push({ title: "gaze", tiles: ch.sets.gaze.map((g) => headTile(g, { gaze: g, eyes: "open" })) });
    sections.push({
      title: "mouths",
      tiles: [...ch.mouths.lip_sync, ...ch.mouths.acting].map((m) => ({
        label: m,
        w: MOUTH_T,
        h: MOUTH_T,
        draw: (
          <svg width={MOUTH_T} height={MOUTH_T} viewBox="-31 -31 62 62">
            <path d={roundRectPath(-29, -29, 58, 58, 12)} fill={vf.skin} stroke={dp.color.ink} strokeWidth={2} />
            <g transform="translate(0 -4)">
              <Prims prims={mouthPrims(m, pal)} id={`sheetm${m.replace(/[^A-Za-z0-9]/g, "")}`} />
            </g>
          </svg>
        ),
      })),
    });
  }
  const slot = Object.values(view.slots)[0];
  if (slot) {
    const s = slot.size_u;
    sections.push({
      title: `hands · ${slot.style}`,
      tiles: ch.sets.hands.map((h) => ({
        label: h,
        w: HAND_T,
        h: HAND_T,
        draw: (
          <svg width={HAND_T} height={HAND_T} viewBox={`${-2.3 * s} ${-2.3 * s} ${4.6 * s} ${4.6 * s}`}>
            <Prims prims={handPrims(h, slot.style, s, slot.fill, dp.color.ink, dp.character.line_u.inner)} id={`sheeth${h}`} />
          </svg>
        ),
      })),
    });
  }
  const box = fit(body, POSE_W, POSE_H, Math.max(body.w, body.h) * 0.3);
  const poseNames = Object.keys(rig.poses);
  if (poseNames.length)
    sections.push({
      title: "poses",
      tiles: poseNames.map((p) => ({ label: p, w: POSE_W, h: POSE_H, draw: actorSvg({ ...restState(v0, face), pose: rig.poses[p], poseName: p }, box, POSE_W, POSE_H) })),
    });
  for (const [name, c] of Object.entries(rig.cycles ?? {})) {
    const actor: TimelineActor = { cast: "sheet", rig: rig.id, plane: "stage", x: 0, y: 0, view: v0, pose: rig.defaults.pose, scale: 1, face, keys: [], cast_ink: null, flip: false, cycles: [{ name, at_f: 0, dur_f: c.period_f }], idle: null };
    const frames = Array.from({ length: c.period_f / dp.steps.character }, (_, i) => i * dp.steps.character);
    sections.push({
      title: `cycle ${name} · ${c.period_f} f`,
      tiles: frames.map((f) => ({ label: `f${f}`, w: POSE_W, h: POSE_H, draw: actorSvg(actorAt(actor, rig, f, c.period_f, dp.steps.character, dp.timing_f), box, POSE_W, POSE_H) })),
    });
  }
  return sections;
};

export const rigSheetHeight = (rig: Rig): number =>
  M + HEAD + rigSheetSections(rig).reduce((acc, s) => acc + LABEL + layoutRows(s).length * (rowHeight(s) + GAP), 0) + M;

export const ToonRigSheet: React.FC<ToonRigSheetProps> = ({ timeline, rigId }) => {
  const dp = tokens.dp;
  const rig = findRig(timeline, rigId);
  const { fonts } = useFaces([{ family: dp.type.card_header.family, weight: dp.type.card_header.weight }]);
  const font = { fontFamily: fonts[0].css, fontWeight: dp.type.card_header.weight, color: dp.color.ink, textTransform: "uppercase" as const };
  let y = M + HEAD;
  const blocks: React.ReactNode[] = [];
  rigSheetSections(rig).forEach((s, si) => {
    blocks.push(
      <div key={`t${si}`} style={{ ...font, position: "absolute", left: M, top: y, fontSize: 24 }}>
        {s.title}
      </div>,
    );
    y += LABEL;
    layoutRows(s).forEach((row) => {
      let x = M;
      for (const t of row) {
        blocks.push(
          <div key={`${si}-${t.label}-${x}-${y}`} style={{ position: "absolute", left: x, top: y, width: t.w }}>
            {t.draw}
            <div style={{ ...font, fontSize: 18, textAlign: "center", width: t.w }}>{t.label}</div>
          </div>,
        );
        x += t.w + GAP;
      }
      y += rowHeight(s) + GAP;
    });
  });
  return (
    <AbsoluteFill style={{ backgroundColor: dp.color.paper }}>
      <div style={{ ...font, position: "absolute", left: M, top: M - 20, fontSize: 40 }}>
        {rig.id} · {rig.kind}
        {rig.height_H ? ` · ${rig.height_H} H` : ""}
      </div>
      {blocks}
    </AbsoluteFill>
  );
};
