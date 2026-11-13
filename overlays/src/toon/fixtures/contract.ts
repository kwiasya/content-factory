import type { Actor, Rig, RigFace, RigView, Shot, ToonTimeline } from "../timeline.ts";

const view = (headX: number, bodyH: number, eyes: RigFace["eyes"]): RigView => ({
  parts: [
    { id: "body", parent: null, pivot: [0, -60], z: 0, dir: "up", role: "torso", shape: { type: "capsule", w: 110, h: bodyH }, fill: "#8E9C6C", line: "outer" },
    { id: "leg_l", parent: "body", pivot: [-24, 0], z: -1, dir: "down", shape: { type: "capsule", w: 14, h: 60 }, fill: "#5B7398", line: "outer" },
    { id: "arm_l", parent: "body", pivot: [-50, -96], z: 1, dir: "down", rot: 6, shade: 0.5, shape: { type: "capsule", w: 14, h: 84 }, fill: "#EDC1A0", line: "outer" },
    { id: "head", parent: "body", pivot: [headX, -bodyH], z: 2, dir: "up", role: "head", shape: { type: "bean", w: 100, h: 92 }, fill: "#EDC1A0", line: "outer" },
    { id: "hair", parent: "head", pivot: [0, -70], z: 4, dir: "center", shape: { type: "poly", pts: [[-50, 0], [50, 0], [0, -30]], r: 4 }, fill: "#6B4A35", line: "inner" },
    { id: "nose", parent: "head", pivot: [0, -36], z: 3, dir: "down", shape: { type: "path", d: "M -7 0 L 7 0 L 0 10 Z" }, fill: "#E5A98A", line: "none" },
  ],
  face: {
    part: "head",
    eyes,
    eye_wh: [14, 26],
    pupil_r: 4,
    brow_y: -66,
    brow_wh: [26, 6],
    mouth: [0, -20],
    mouth_scale: 1,
    skin: "#EDC1A0",
    skin_shade: "#E5A98A",
  },
  slots: { hand_l: { part: "arm_l", at: [0, 84], set: "hands", style: "round", size_u: 9, fill: "#EDC1A0" } },
  face_box: [-40, -92, 100, 92],
});

const rig = (id: string, kind: Rig["kind"], height: number, bodyH: number): Rig => ({
  schema: "cf-rig/1",
  id,
  kind,
  height_H: height,
  views: {
    front: view(0, bodyH, [[-18, -50], [18, -50]]),
    profile: view(10, bodyH, [null, [20, -50]]),
  },
  poses: {
    idle: { arm_l: { rot: 6 } },
    nod: { head: { rot: 10, dy: 6 } },
    walk_a: { leg_l: { rot: 20 }, head: { dx: 4 } },
    walk_b: { leg_l: { rot: -20 }, head: { dx: -4 } },
  },
  defaults: { view: "front", pose: "idle", eyes: "half", brows: "neutral", mouth: "X", hands: "open", gaze: "center" },
  contact: [60, 9],
  cycles: { walk: { period_f: 8, poses: ["walk_a", "walk_b"], stride_u: 40 } },
  idles: { sway: { parts: { head: { rot: 3, period_f: 24, phase: 0.25 }, root: { dy: 4, period_f: 30, phase: 0 } } } },
});

const face = { eyes: "half", brows: "neutral", mouth: "X", gaze: "center", hands: "open" };

const actor = (over: Partial<Actor>): Actor => ({
  cast: "milo",
  rig: "civ",
  plane: "stage",
  x: 1500,
  y: 1900,
  view: "front",
  pose: "idle",
  scale: 1,
  face: { ...face },
  keys: [],
  cast_ink: null,
  flip: false,
  cycles: [],
  idle: null,
  ...over,
});

const dayKey = { name: "day_calm", sky: ["#BFD9DD", "#F0E6CF"] as [string, string], haze: "#DCE6E0", tint: ["#F4ECDD", 0] as [string, number], key_deg: 315 };

const shot = (over: Partial<Shot> & Pick<Shot, "id" | "record_f" | "dur_f">): Shot => ({
  scene: "sc01",
  index: 0,
  in_slice: true,
  render_f: [-15, over.dur_f + 15],
  location: "kitchen",
  key: dayKey,
  register: "flat",
  camera: {
    "9x16": { x: 1600, y: 1500, zoom: 2, move: null, keys: [] },
    "16x9": { x: 1600, y: 1400, zoom: 1.4, move: { kind: "push", at_f: 0, dur_f: 24, to_zoom: 1.5 }, keys: [] },
  },
  actors: [],
  cards: [],
  has_cards: false,
  beat: null,
  deadpan_from_f: null,
  motion: [],
  notes: "",
  ...over,
});

export const contractTimeline = (): ToonTimeline => ({
  schema: "cf-toon-timeline/1",
  episode: "contract",
  title: "Contract fixture",
  fps: 30,
  handles_f: 15,
  duration_f: 132,
  style: { version: "deadprint-0.1", path: "formats/cartoon/style.json", sha256: "0".repeat(64) },
  source_hash: "sha256:contract",
  aspects: {
    "9x16": { width: 1080, height: 1920, reference_width: 1080, preset: "portrait" },
    "16x9": { width: 1920, height: 1080, reference_width: 1920, preset: "landscape" },
  },
  rigs: { civ: rig("civ", "civilian", 2.6, 108), hero: rig("hero", "hero", 3.4, 200) },
  locations: {
    kitchen: {
      size: [3200, 2400],
      planes: {
        sky: [{ type: "rect", x: 0, y: 0, w: 3200, h: 900, fill: "sky" }],
        far: [{ type: "rect", x: 0, y: 700, w: 3200, h: 800, r: 12, opacity: 0.8, blur: 2, fill: "#E2D6C3" }],
        stage: [{ type: "rect", x: 0, y: 1500, w: 3200, h: 900, fill: "#E2D6C3" }],
      },
    },
    barn: { size: [2800, 2000], planes: { stage: [{ type: "ellipse", x: 0, y: 1400, w: 2800, h: 600, fill: "haze" }] } },
  },
  shots: [
    shot({
      id: "s01",
      record_f: 0,
      dur_f: 48,
      actors: [
        actor({
          keys: [
            { at_f: 0, x: 1400 },
            { at_f: 24, x: 1700, pose: "nod", move_f: 4, face: { mouth: "A", gaze: "left", hands: "fist" } },
            { at_f: 40, pose: "idle", flip: true, snap: true, view: "front" },
          ],
          cycles: [{ name: "walk", at_f: 2, dur_f: 16 }],
          idle: "sway",
        }),
        actor({ cast: "vex", rig: "hero", plane: "mid", x: 1800, y: 1800, scale: 0.8, cast_ink: "#2F5BFF" }),
      ],
      cards: [
        { id: "s01.k1", kind: "rule", header: "MUG NOTICE", body: "Do not touch the toaster.", number: null, ink: "#FF4B33", at_f: 3, dur_f: 40, out: "peel", anchor: "screen", x: null, y: null, words: 7, icon: "alert", chip: "11:05", foot: "LOG 3" },
        { id: "s01.k2", kind: "label", header: "PIER", body: null, number: null, ink: "#19C9A3", at_f: 6, dur_f: 30, out: "cut", anchor: "world", x: 1200, y: 1300, words: 1, icon: null, chip: null, foot: null },
      ],
      has_cards: true,
      motion: [{ kind: "sway", items: [{ plane: "far", i: 0, pivot: [1600, 1500] }], deg: 3, period_f: 36 }],
      notes: "Milo walks to the toaster.",
    }),
    shot({
      id: "s02",
      index: 1,
      record_f: 48,
      dur_f: 30,
      location: "barn",
      key: { name: "golden", sky: ["#F2B880", "#F6E3BE"], haze: "#F0D9B8", tint: ["#FF8A3D", 0.12], key_deg: 290 },
      camera: {
        "9x16": { x: 1400, y: 1400, zoom: 1.8, move: null, keys: [{ at_f: 20, x: 1460, y: 1380, zoom: 2.1, ease: "out" }] },
        "16x9": { x: 1400, y: 1300, zoom: 1.2, move: null, keys: [] },
      },
      actors: [actor({ y: 1800, keys: [{ at_f: 0, x: 1100 }, { at_f: 10, x: 1500 }] })],
    }),
    shot({
      id: "s03",
      scene: "sc02",
      index: 2,
      record_f: 78,
      dur_f: 30,
      location: null,
      register: "splash",
      key: { name: "power", tint_ink: "#2F5BFF", tint: ["#2F5BFF", 0.55], halftone: true, key_deg: 315, rim: "#FFD60A" },
      camera: { "9x16": { x: 1600, y: 1500, zoom: 2, move: null, keys: [] }, "16x9": { x: 1600, y: 1400, zoom: 1.4, move: { kind: "whip", at_f: 10 }, keys: [] } },
      actors: [actor({ cast: "vex", rig: "hero", cast_ink: "#2F5BFF" })],
    }),
    shot({
      id: "s04",
      scene: "sc03",
      index: 3,
      record_f: 108,
      dur_f: 24,
      key: { name: "night", sky: ["#232B4A", "#3A3554"], haze: "#39406A", tint: ["#232B4A", 0.45], key_deg: 45 },
      actors: [actor({ x: 1600, face: { ...face, mouth: "flat" } })],
      beat: "punchline",
      deadpan_from_f: 6,
    }),
  ],
  transitions: [
    { id: "t-s02", kind: "ink_wipe", from: "s01", to: "s02", cut_f: 48, record_f: 45, dur_f: 6, from_f: [45, 48], to_f: [48, 51], ink: null },
    { id: "t-s03", kind: "spot_flash", from: "s02", to: "s03", cut_f: 78, record_f: 77, dur_f: 2, from_f: [77, 78], to_f: [78, 79], ink: "#FF4FA3", chip: "LOG 3" },
  ],
  captions: [
    { id: "s01.c1", shot: "s01", text: "I FIXED THE TOASTER", lines: ["I FIXED THE", "TOASTER"], words: 4, key: "TOASTER", key_span: [12, 19], ink: "#FFD60A", record_f: 4, dur_f: 20, aspects: ["9x16", "16x9"] },
    { id: "s02.c1", shot: "s02", text: "SOUP TIME", lines: ["SOUP TIME"], words: 2, key: "SOUP", key_span: [0, 4], ink: "#19C9A3", record_f: 48, dur_f: 8, aspects: ["9x16", "16x9"] },
    { id: "s04.c1", shot: "s04", text: "IT WORKS", lines: ["IT WORKS"], words: 2, key: "WORKS", key_span: [3, 8], ink: "#FF4FA3", record_f: 110, dur_f: 12, aspects: ["9x16"] },
  ],
  lines: [],
  sfx: [],
  music: [],
  markers: [],
});
