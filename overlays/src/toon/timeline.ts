import { checkMotion, type Motion } from "./motion.ts";

export type Aspect = "9x16" | "16x9";
export const ASPECTS: readonly Aspect[] = ["9x16", "16x9"];

export type AspectInfo = { width: number; height: number; reference_width: number; preset: "portrait" | "landscape" };

export type ShapeType = "capsule" | "bean" | "rect" | "ellipse" | "wedge" | "path" | "poly";
export type Shape = { type: ShapeType; w?: number; h?: number; w2?: number; r?: number; d?: string; pts?: [number, number][] };

export type PartDir = "up" | "down" | "center";
export type PartRole = "head" | "torso";
export type RigPart = {
  id: string;
  parent: string | null;
  pivot: [number, number];
  z: number;
  shape: Shape;
  fill: string;
  line: "outer" | "inner" | "prop" | "none";
  dir: PartDir;
  rot?: number;
  shade?: number;
  role?: PartRole;
};
export type RigFace = {
  part: string;
  eyes: ([number, number] | null)[];
  eye_wh: [number, number];
  pupil_r: number;
  brow_y: number;
  brow_wh: [number, number];
  mouth: [number, number];
  mouth_scale: number;
  skin: string;
  skin_shade: string;
};
export type RigSlot = { part: string; at: [number, number]; set: "hands"; style: "round" | "block"; size_u: number; fill: string };
export type RigView = { parts: RigPart[]; face?: RigFace; slots: Record<string, RigSlot>; face_box?: [number, number, number, number] };
export type PartPose = { rot?: number; scale?: number; dx?: number; dy?: number };
export type RigCycle = { period_f: number; poses: string[]; stride_u: number };
export type IdlePart = { rot?: number; dx?: number; dy?: number; period_f: number; phase: number };
export type RigIdle = { parts: Record<string, IdlePart> };
export type RigKind = "civilian" | "hero" | "threat" | "animal" | "prop";
export type Rig = {
  schema: string;
  id: string;
  kind: RigKind;
  height_H?: number;
  views: Record<string, RigView>;
  poses: Record<string, Record<string, PartPose>>;
  defaults: Record<string, string>;
  contact?: [number, number] | null;
  cycles?: Record<string, RigCycle>;
  idles?: Record<string, RigIdle>;
};

export type PlaneName = "sky" | "far" | "mid" | "stage" | "fg";
export const PLANES: readonly PlaneName[] = ["sky", "far", "mid", "stage", "fg"];
export type PlaneItem = {
  type: "rect" | "ellipse" | "path" | "image";
  src?: string;
  x?: number;
  y?: number;
  w?: number;
  h?: number;
  d?: string;
  r?: number;
  opacity?: number;
  blur?: number;
  fill: string;
};
export type Location = { size: [number, number]; planes: Partial<Record<PlaneName, PlaneItem[]>> };

export type SceneKey = {
  name: string;
  sky?: [string, string];
  haze?: string;
  tint: [string, number];
  key_deg: number;
  tint_ink?: string;
  halftone?: boolean;
  rim?: string;
};

export type CameraMove =
  | { kind: "push"; at_f: number; dur_f: number; to_zoom: number }
  | { kind: "pan"; at_f: number; dur_f: number; to_x: number; to_y: number }
  | { kind: "whip"; at_f: number }
  | { kind: "snap_zoom"; at_f: number }
  | { kind: "shake"; at_f: number };
export type Ease = "linear" | "in" | "out" | "inOut";
export type CameraKey = { at_f: number; x: number; y: number; zoom: number; ease: Ease };
export type AspectCamera = { x: number; y: number; zoom: number; move: CameraMove | null; keys: CameraKey[] };

export const FACE_FIELDS = ["eyes", "brows", "mouth", "gaze", "hands"] as const;
export type Face = Record<(typeof FACE_FIELDS)[number], string>;
export type ActorKey = {
  at_f: number;
  pose?: string;
  x?: number;
  y?: number;
  view?: string;
  face?: Partial<Face>;
  flip?: boolean;
  move_f?: number;
  snap?: boolean;
  ease?: Ease;
  add?: Record<string, PartPose>;
};
export type ActorCycle = { name: string; at_f: number; dur_f: number };
export type Actor = {
  clip?: [number, number, number, number];
  cast: string;
  rig: string;
  plane: PlaneName;
  x: number;
  y: number;
  view: string;
  pose: string;
  scale: number;
  face: Face;
  keys: ActorKey[];
  cast_ink: string | null;
  flip: boolean;
  cycles: ActorCycle[];
  idle: string | null;
};

export type Card = {
  id: string;
  kind: "title" | "label" | "count" | "rule";
  header: string;
  body: string | null;
  number: number | string | null;
  ink: string;
  at_f: number;
  dur_f: number;
  out: "cut" | "peel";
  anchor: "world" | "screen";
  x: number | null;
  y: number | null;
  words: number;
  icon: "alert" | null;
  chip: string | null;
  foot: string | null;
};

export type Shot = {
  id: string;
  scene: string;
  index: number;
  in_slice: boolean;
  record_f: number;
  dur_f: number;
  render_f: [number, number];
  location: string | null;
  key: SceneKey;
  register: "flat" | "splash";
  camera: Partial<Record<Aspect, AspectCamera>>;
  actors: Actor[];
  cards: Card[];
  has_cards: boolean;
  beat: string | null;
  deadpan_from_f: number | null;
  motion: Motion[];
  notes: string;
};

export type TransitionKind = "ink_wipe" | "panel_slide" | "halftone_dither" | "spot_flash";
export type Transition = {
  id: string;
  kind: TransitionKind;
  from: string;
  to: string;
  cut_f: number;
  record_f: number;
  dur_f: number;
  from_f: [number, number];
  to_f: [number, number];
  chip?: string;
  ink: string | null;
};

export type Caption = {
  id: string;
  shot: string;
  text: string;
  lines: string[];
  words: number;
  key: string;
  key_span: [number, number];
  ink: string;
  record_f: number;
  dur_f: number;
  aspects: Aspect[];
};

export type SubWord = { w: string; at_f: number; end_f: number };
export type Sub = { id: string; shot: string; record_f: number; dur_f: number; words: SubWord[] };

export type ToonTimeline = {
  schema: "cf-toon-timeline/1";
  episode: string;
  title: string;
  fps: number;
  handles_f: number;
  duration_f: number;
  style: { version: string; path: string; sha256: string };
  source_hash: string;
  aspects: Partial<Record<Aspect, AspectInfo>>;
  rigs: Record<string, Rig>;
  locations: Record<string, Location>;
  shots: Shot[];
  transitions: Transition[];
  captions: Caption[];
  subs?: Sub[];
  lines: unknown[];
  sfx: unknown[];
  music: unknown[];
  markers: unknown[];
};

export type EntryKind = "picture" | "cards" | "transition" | "caption" | "preview";
export const ENTRY_KINDS: readonly EntryKind[] = ["picture", "cards", "transition", "caption", "preview"];

export type RenderIndexEntry = {
  id: string;
  kind: EntryKind;
  aspect: Aspect;
  shot?: string;
  transition?: string;
  caption?: string;
  file: string;
  frames: number;
  width: number;
  height: number;
  codec: string;
  alpha: boolean;
  hash: string;
  status: "rendered" | "cached";
};

export type RenderIndex = {
  schema: "cf-toon-render-index/1";
  timeline: string;
  source_hash: string;
  engine_hash: string;
  entries: RenderIndexEntry[];
};

type Obj = Record<string, unknown>;

const fail = (path: string, msg: string): never => {
  throw new Error(`${path}: ${msg}`);
};

const obj = (v: unknown, path: string): Obj =>
  typeof v === "object" && v !== null && !Array.isArray(v) ? (v as Obj) : fail(path, "must be an object");

const arr = (v: unknown, path: string): unknown[] => (Array.isArray(v) ? v : fail(path, "must be a list"));

const int = (o: Obj, k: string, path: string): number =>
  Number.isInteger(o[k]) ? (o[k] as number) : fail(`${path}.${k}`, "must be an integer");

const num = (o: Obj, k: string, path: string): number =>
  typeof o[k] === "number" && Number.isFinite(o[k]) ? (o[k] as number) : fail(`${path}.${k}`, "must be a number");

const str = (o: Obj, k: string, path: string): string =>
  typeof o[k] === "string" ? (o[k] as string) : fail(`${path}.${k}`, "must be a string");

const oneOf = <T extends string>(o: Obj, k: string, allowed: readonly T[], path: string): T =>
  allowed.includes(o[k] as T) ? (o[k] as T) : fail(`${path}.${k}`, `must be one of ${allowed.join("|")}`);

const pair = (o: Obj, k: string, path: string): void => {
  const v = arr(o[k], `${path}.${k}`);
  if (v.length !== 2 || !v.every((x) => typeof x === "number")) fail(`${path}.${k}`, "must be [number, number]");
};

const point = (v: unknown, path: string): void => {
  if (!Array.isArray(v) || v.length !== 2 || !v.every((x) => typeof x === "number")) fail(path, "must be [number, number]");
};

const has = (o: Obj, k: string, path: string): unknown => (k in o ? o[k] : fail(`${path}.${k}`, "is missing"));

const nullable = <T>(o: Obj, k: string, path: string, check: (o: Obj, k: string, path: string) => T): T | null =>
  has(o, k, path) === null ? null : check(o, k, path);

const optional = (o: Obj, k: string, path: string, check: (o: Obj, k: string, path: string) => unknown): void => {
  if (o[k] !== undefined) check(o, k, path);
};

const bool = (o: Obj, k: string, path: string): boolean =>
  typeof o[k] === "boolean" ? (o[k] as boolean) : fail(`${path}.${k}`, "must be a boolean");

const nonNegInt = (o: Obj, k: string, path: string): number => {
  const v = int(o, k, path);
  return v >= 0 ? v : fail(`${path}.${k}`, "must be >= 0");
};

const PLANE_NAMES = ["sky", "far", "mid", "stage", "fg"] as const;
const EASES = ["linear", "in", "out", "inOut"] as const;
const POSE_FIELDS = ["rot", "dx", "dy", "scale"] as const;

const checkAdd = (v: unknown, path: string): void => {
  for (const [part, pv] of Object.entries(obj(v, path))) {
    const pp = `${path}.${part}`;
    const p = obj(pv, pp);
    for (const k of Object.keys(p)) if (!(POSE_FIELDS as readonly string[]).includes(k)) fail(`${pp}.${k}`, "unknown field");
    for (const k of POSE_FIELDS) optional(p, k, pp, num);
  }
};
const SHAPES = ["capsule", "bean", "rect", "ellipse", "wedge", "path", "poly"] as const;

const checkShape = (v: unknown, path: string): void => {
  const sh = obj(v, path);
  const type = oneOf(sh, "type", SHAPES, path);
  if (type === "path") return void str(sh, "d", path);
  if (type === "poly") {
    const pts = arr(sh.pts, `${path}.pts`);
    if (pts.length < 3) fail(`${path}.pts`, "must have at least 3 points");
    pts.forEach((p, i) => point(p, `${path}.pts[${i}]`));
    num(sh, "r", path);
    return;
  }
  num(sh, "w", path);
  num(sh, "h", path);
  optional(sh, "r", path, num);
};

const checkView = (v: unknown, path: string, kind: string): void => {
  const view = obj(v, path);
  const ids = new Set<string>();
  arr(view.parts, `${path}.parts`).forEach((pv, i) => {
    const pp = `${path}.parts[${i}]`;
    const p = obj(pv, pp);
    ids.add(str(p, "id", pp));
    if (p.parent !== null) str(p, "parent", pp);
    pair(p, "pivot", pp);
    num(p, "z", pp);
    checkShape(p.shape, `${pp}.shape`);
    str(p, "fill", pp);
    oneOf(p, "line", ["outer", "inner", "prop", "none"] as const, pp);
    oneOf(p, "dir", ["up", "down", "center"] as const, pp);
    optional(p, "rot", pp, num);
    optional(p, "shade", pp, num);
    if (p.role !== undefined) oneOf(p, "role", ["head", "torso"] as const, pp);
  });
  if (kind === "prop" && view.face !== undefined && view.face !== null) fail(`${path}.face`, "a prop has no face");
  if (kind !== "prop") {
    const fp = `${path}.face`;
    const face = obj(view.face, fp);
    const part = str(face, "part", fp);
    if (!ids.has(part)) fail(`${fp}.part`, `unknown part ${part}`);
    arr(face.eyes, `${fp}.eyes`).forEach((e, i) => e === null || point(e, `${fp}.eyes[${i}]`));
    pair(face, "eye_wh", fp);
    num(face, "pupil_r", fp);
    num(face, "brow_y", fp);
    pair(face, "brow_wh", fp);
    pair(face, "mouth", fp);
    num(face, "mouth_scale", fp);
    str(face, "skin", fp);
    str(face, "skin_shade", fp);
    const box = arr(view.face_box, `${path}.face_box`);
    if (box.length !== 4 || !box.every((x) => typeof x === "number")) fail(`${path}.face_box`, "must be [u, v, w, h]");
  }
  for (const [name, sv] of Object.entries(obj(view.slots, `${path}.slots`))) {
    const sp = `${path}.slots.${name}`;
    const slot = obj(sv, sp);
    const part = str(slot, "part", sp);
    if (!ids.has(part)) fail(`${sp}.part`, `unknown part ${part}`);
    pair(slot, "at", sp);
    oneOf(slot, "set", ["hands"] as const, sp);
    oneOf(slot, "style", ["round", "block"] as const, sp);
    num(slot, "size_u", sp);
    str(slot, "fill", sp);
  }
};

const checkRig = (v: unknown, path: string): void => {
  const r = obj(v, path);
  const kind = oneOf(r, "kind", ["civilian", "hero", "threat", "animal", "prop"] as const, path);
  if (kind !== "prop") num(r, "height_H", path);
  const poses = obj(r.poses, `${path}.poses`);
  for (const [name, vv] of Object.entries(obj(r.views, `${path}.views`))) checkView(vv, `${path}.views.${name}`, kind);
  if (r.contact !== null) optional(r, "contact", path, pair);
  if (r.idles !== undefined)
    for (const [name, iv] of Object.entries(obj(r.idles, `${path}.idles`))) {
      const ip = `${path}.idles.${name}.parts`;
      for (const [part, pv] of Object.entries(obj(obj(iv, `${path}.idles.${name}`).parts, ip))) {
        const pp = `${ip}.${part}`;
        const p = obj(pv, pp);
        for (const k of ["rot", "dx", "dy"]) optional(p, k, pp, num);
        int(p, "period_f", pp);
        num(p, "phase", pp);
      }
    }
  if (r.cycles === undefined) return;
  for (const [name, cv] of Object.entries(obj(r.cycles, `${path}.cycles`))) {
    const cp = `${path}.cycles.${name}`;
    const c = obj(cv, cp);
    int(c, "period_f", cp);
    num(c, "stride_u", cp);
    arr(c.poses, `${cp}.poses`).forEach((p, i) => (typeof p === "string" && p in poses) || fail(`${cp}.poses[${i}]`, `unknown pose ${String(p)}`));
  }
};

const checkLocation = (v: unknown, path: string): void => {
  const l = obj(v, path);
  pair(l, "size", path);
  for (const [plane, items] of Object.entries(obj(l.planes, `${path}.planes`))) {
    if (!PLANE_NAMES.includes(plane as PlaneName)) fail(`${path}.planes.${plane}`, "unknown plane");
    arr(items, `${path}.planes.${plane}`).forEach((iv, i) => {
      const ip = `${path}.planes.${plane}[${i}]`;
      const it = obj(iv, ip);
      oneOf(it, "type", ["rect", "ellipse", "path", "image"] as const, ip);
      if (it.type === "image") {
        str(it, "src", ip);
        if (!/^data:image\/(png|jpeg|webp);base64,/.test(it.src as string)) fail(`${ip}.src`, "want embedded image artwork");
        for (const field of ["x", "y", "w", "h"]) num(it, field, ip);
        if ((it.w as number) <= 0 || (it.h as number) <= 0) fail(ip, "image dimensions must be positive");
      }
      str(it, "fill", ip);
      for (const k of ["r", "opacity", "blur"]) optional(it, k, ip, num);
    });
  }
};

const checkCamera = (v: unknown, path: string): void => {
  const c = obj(v, path);
  num(c, "x", path);
  num(c, "y", path);
  num(c, "zoom", path);
  arr(c.keys, `${path}.keys`).forEach((kv, i) => {
    const kp = `${path}.keys[${i}]`;
    const k = obj(kv, kp);
    int(k, "at_f", kp);
    for (const f of ["x", "y", "zoom"]) num(k, f, kp);
    oneOf(k, "ease", EASES, kp);
  });
  if (c.move === null) return;
  const m = obj(c.move, `${path}.move`);
  const kind = oneOf(m, "kind", ["push", "pan", "whip", "snap_zoom", "shake"] as const, `${path}.move`);
  int(m, "at_f", `${path}.move`);
  if (kind === "push" || kind === "pan") int(m, "dur_f", `${path}.move`);
  if (kind === "push") num(m, "to_zoom", `${path}.move`);
  if (kind === "pan") {
    num(m, "to_x", `${path}.move`);
    num(m, "to_y", `${path}.move`);
  }
};

const checkFace = (v: unknown, path: string, partial: boolean): void => {
  const f = obj(v, path);
  for (const k of Object.keys(f)) if (!(FACE_FIELDS as readonly string[]).includes(k)) fail(`${path}.${k}`, "unknown face field");
  for (const k of FACE_FIELDS) if (!partial || f[k] !== undefined) str(f, k, path);
};

const checkActor = (av: unknown, ap: string, rigs: Obj): void => {
  const a = obj(av, ap);
  str(a, "cast", ap);
  const rig = str(a, "rig", ap);
  if (!(rig in rigs)) fail(`${ap}.rig`, `unknown rig ${rig}`);
  oneOf(a, "plane", PLANE_NAMES, ap);
  num(a, "x", ap);
  num(a, "y", ap);
  num(a, "scale", ap);
  if (a.clip !== undefined) {
    const clip = arr(a.clip, `${ap}.clip`);
    if (clip.length !== 4 || clip.some((n) => typeof n !== "number" || !Number.isFinite(n)) || (clip[2] as number) <= 0 || (clip[3] as number) <= 0)
      fail(`${ap}.clip`, "want [x, y, positive width, positive height]");
  }
  str(a, "view", ap);
  str(a, "pose", ap);
  bool(a, "flip", ap);
  checkFace(a.face, `${ap}.face`, false);
  arr(a.keys, `${ap}.keys`).forEach((kv, j) => {
    const kp = `${ap}.keys[${j}]`;
    const k = obj(kv, kp);
    int(k, "at_f", kp);
    optional(k, "flip", kp, bool);
    optional(k, "snap", kp, bool);
    optional(k, "move_f", kp, nonNegInt);
    if (k.ease !== undefined) oneOf(k, "ease", EASES, kp);
    if (k.add !== undefined) checkAdd(k.add, `${kp}.add`);
    if (k.face !== undefined) checkFace(k.face, `${kp}.face`, true);
  });
  const idle = nullable(a, "idle", ap, str);
  const idles = obj(rigs[rig], `rigs.${rig}`).idles;
  if (idle !== null && !(idles && idle in obj(idles, `rigs.${rig}.idles`))) fail(`${ap}.idle`, `unknown idle ${idle}`);
  const cycles = obj(rigs[rig], `rigs.${rig}`).cycles;
  arr(a.cycles, `${ap}.cycles`).forEach((cv, j) => {
    const cp = `${ap}.cycles[${j}]`;
    const c = obj(cv, cp);
    const name = str(c, "name", cp);
    if (!cycles || !(name in obj(cycles, `rigs.${rig}.cycles`))) fail(`${cp}.name`, `unknown cycle ${name}`);
    int(c, "at_f", cp);
    int(c, "dur_f", cp);
  });
};

const checkCard = (cv: unknown, cp: string): void => {
  const c = obj(cv, cp);
  str(c, "id", cp);
  oneOf(c, "kind", ["title", "label", "count", "rule"] as const, cp);
  str(c, "header", cp);
  str(c, "ink", cp);
  int(c, "at_f", cp);
  int(c, "dur_f", cp);
  oneOf(c, "out", ["cut", "peel"] as const, cp);
  oneOf(c, "anchor", ["world", "screen"] as const, cp);
  nullable(c, "icon", cp, (o, k, p) => oneOf(o, k, ["alert"] as const, p));
  nullable(c, "chip", cp, str);
  nullable(c, "foot", cp, str);
};

const checkShot = (v: unknown, path: string, aspects: string[], t: Obj): void => {
  const s = obj(v, path);
  str(s, "id", path);
  if (typeof s.in_slice !== "boolean") fail(`${path}.in_slice`, "must be a boolean");
  int(s, "record_f", path);
  int(s, "dur_f", path);
  pair(s, "render_f", path);
  const splash = oneOf(s, "register", ["flat", "splash"] as const, path) === "splash";
  const loc = nullable(s, "location", path, str);
  if (loc === null && !splash) fail(`${path}.location`, "null only in the splash register");
  if (loc !== null && !(loc in obj(t.locations, "locations"))) fail(`${path}.location`, `unknown location ${loc}`);
  const kp = `${path}.key`;
  const key = obj(s.key, kp);
  str(key, "name", kp);
  const tint = arr(key.tint, `${kp}.tint`);
  if (tint.length !== 2 || typeof tint[0] !== "string" || typeof tint[1] !== "number") fail(`${kp}.tint`, "must be [colour, alpha]");
  num(key, "key_deg", kp);
  if (!splash || key.sky !== undefined) {
    const sky = arr(key.sky, `${kp}.sky`);
    if (sky.length !== 2 || !sky.every((x) => typeof x === "string")) fail(`${kp}.sky`, "must be [colour, colour]");
  }
  if (!splash || key.haze !== undefined) str(key, "haze", kp);
  optional(key, "tint_ink", kp, str);
  optional(key, "halftone", kp, bool);
  if (splash) str(key, "rim", kp);
  else optional(key, "rim", kp, str);
  nullable(s, "deadpan_from_f", path, int);
  checkMotion(has(s, "motion", path), `${path}.motion`);
  const cam = obj(s.camera, `${path}.camera`);
  for (const a of aspects) checkCamera(cam[a], `${path}.camera.${a}`);
  const rigs = obj(t.rigs, "rigs");
  arr(s.actors, `${path}.actors`).forEach((av, i) => checkActor(av, `${path}.actors[${i}]`, rigs));
  arr(s.cards, `${path}.cards`).forEach((cv, i) => checkCard(cv, `${path}.cards[${i}]`));
  if (typeof s.has_cards !== "boolean") fail(`${path}.has_cards`, "must be a boolean");
};

export const assertTimeline = (x: unknown): ToonTimeline => {
  const t = obj(x, "timeline");
  if (t.schema !== "cf-toon-timeline/1") fail("schema", `expected cf-toon-timeline/1, got ${JSON.stringify(t.schema)}`);
  str(t, "episode", "timeline");
  int(t, "fps", "timeline");
  int(t, "handles_f", "timeline");
  int(t, "duration_f", "timeline");
  str(t, "source_hash", "timeline");
  const style = obj(t.style, "style");
  str(style, "version", "style");
  str(style, "sha256", "style");
  const aspects = Object.keys(obj(t.aspects, "aspects"));
  for (const a of aspects) {
    if (!ASPECTS.includes(a as Aspect)) fail(`aspects.${a}`, "unknown aspect");
    const info = obj((t.aspects as Obj)[a], `aspects.${a}`);
    int(info, "width", `aspects.${a}`);
    int(info, "height", `aspects.${a}`);
    int(info, "reference_width", `aspects.${a}`);
    oneOf(info, "preset", ["portrait", "landscape"] as const, `aspects.${a}`);
  }
  for (const [id, r] of Object.entries(obj(t.rigs, "rigs"))) checkRig(r, `rigs.${id}`);
  for (const [id, l] of Object.entries(obj(t.locations, "locations"))) checkLocation(l, `locations.${id}`);
  const shots = arr(t.shots, "shots");
  shots.forEach((s, i) => checkShot(s, `shots[${i}]`, aspects, t));
  const ids = new Set(shots.map((s) => (s as Obj).id));
  arr(t.transitions, "transitions").forEach((v, i) => {
    const p = `transitions[${i}]`;
    const tr = obj(v, p);
    str(tr, "id", p);
    oneOf(tr, "kind", ["ink_wipe", "panel_slide", "halftone_dither", "spot_flash"] as const, p);
    for (const k of ["from", "to"]) if (!ids.has(str(tr, k, p))) fail(`${p}.${k}`, "unknown shot");
    int(tr, "cut_f", p);
    int(tr, "record_f", p);
    int(tr, "dur_f", p);
    nullable(tr, "ink", p, str);
    optional(tr, "chip", p, str);
  });
  arr(t.captions, "captions").forEach((v, i) => {
    const p = `captions[${i}]`;
    const c = obj(v, p);
    str(c, "id", p);
    if (!ids.has(str(c, "shot", p))) fail(`${p}.shot`, "unknown shot");
    arr(c.lines, `${p}.lines`).forEach((l, j) => typeof l === "string" || fail(`${p}.lines[${j}]`, "must be a string"));
    str(c, "key", p);
    const span = arr(c.key_span, `${p}.key_span`);
    if (span.length !== 2 || !span.every(Number.isInteger)) fail(`${p}.key_span`, "must be [start, end] code-point offsets");
    str(c, "ink", p);
    int(c, "record_f", p);
    int(c, "dur_f", p);
    arr(c.aspects, `${p}.aspects`).forEach((a, j) => aspects.includes(a as string) || fail(`${p}.aspects[${j}]`, "unknown aspect"));
  });
  if ("subs" in t && t.subs !== undefined) {
    arr(t.subs, "subs").forEach((v, i) => {
      const p = `subs[${i}]`;
      const s = obj(v, p);
      str(s, "id", p);
      if (!ids.has(str(s, "shot", p))) fail(`${p}.shot`, "unknown shot");
      int(s, "record_f", p);
      int(s, "dur_f", p);
      arr(s.words, `${p}.words`).forEach((w, j) => {
        const wp = `${p}.words[${j}]`;
        const word = obj(w, wp);
        str(word, "w", wp);
        int(word, "at_f", wp);
        int(word, "end_f", wp);
      });
    });
  }
  for (const k of ["lines", "sfx", "music", "markers"]) arr(t[k], k);
  return t as unknown as ToonTimeline;
};

export const assertRenderIndex = (x: unknown): RenderIndex => {
  const r = obj(x, "index");
  if (r.schema !== "cf-toon-render-index/1") fail("schema", `expected cf-toon-render-index/1, got ${JSON.stringify(r.schema)}`);
  str(r, "timeline", "index");
  str(r, "source_hash", "index");
  str(r, "engine_hash", "index");
  arr(r.entries, "entries").forEach((v, i) => {
    const p = `entries[${i}]`;
    const e = obj(v, p);
    str(e, "id", p);
    oneOf(e, "kind", ENTRY_KINDS, p);
    oneOf(e, "aspect", ASPECTS, p);
    str(e, "file", p);
    int(e, "frames", p);
    int(e, "width", p);
    int(e, "height", p);
    str(e, "codec", p);
    if (typeof e.alpha !== "boolean") fail(`${p}.alpha`, "must be a boolean");
    str(e, "hash", p);
    oneOf(e, "status", ["rendered", "cached"] as const, p);
  });
  return r as unknown as RenderIndex;
};
