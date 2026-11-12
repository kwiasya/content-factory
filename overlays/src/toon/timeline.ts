export type Aspect = "9x16" | "16x9";
export const ASPECTS: readonly Aspect[] = ["9x16", "16x9"];

export type AspectInfo = { width: number; height: number; reference_width: number; preset: "portrait" | "landscape" };

export type Shape = { type: "capsule" | "bean" | "rect" | "ellipse" | "wedge" | "path"; w?: number; h?: number; w2?: number; d?: string };

export type RigPart = { id: string; parent: string | null; pivot: [number, number]; z: number; shape: Shape; fill: string; line: "outer" | "inner" | "prop" | "none" };
export type RigSlot = { part: string; at: [number, number]; set: string };
export type RigView = { parts: RigPart[]; slots: Record<string, RigSlot>; face_box: [number, number, number, number] };
export type PartPose = { rot?: number; scale?: number; dx?: number; dy?: number };
export type Rig = {
  schema: string;
  id: string;
  kind: string;
  height_H: number;
  views: Record<string, RigView>;
  poses: Record<string, Record<string, PartPose>>;
  defaults: Record<string, string>;
};

export type PlaneName = "sky" | "far" | "mid" | "stage" | "fg";
export const PLANES: readonly PlaneName[] = ["sky", "far", "mid", "stage", "fg"];
export type PlaneItem = { type: "rect" | "ellipse" | "path"; x?: number; y?: number; w?: number; h?: number; d?: string; fill: string };
export type Location = { size: [number, number]; planes: Partial<Record<PlaneName, PlaneItem[]>> };

export type SceneKey = { name: string; sky: [string, string]; haze: string; tint: [string, number]; key_deg: number; tint_ink?: string };

export type CameraMove =
  | { kind: "push"; at_f: number; dur_f: number; to_zoom: number }
  | { kind: "pan"; at_f: number; dur_f: number; to_x: number; to_y: number }
  | { kind: "whip"; at_f: number }
  | { kind: "snap_zoom"; at_f: number }
  | { kind: "shake"; at_f: number };
export type AspectCamera = { x: number; y: number; zoom: number; move: CameraMove | null };

export type Face = Record<string, string>;
export type ActorKey = { at_f: number; pose?: string; x?: number; y?: number; view?: string; face?: Face };
export type Actor = {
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
};

export type Shot = {
  id: string;
  scene: string;
  index: number;
  in_slice: boolean;
  record_f: number;
  dur_f: number;
  render_f: [number, number];
  location: string;
  key: SceneKey;
  register: "flat" | "splash";
  camera: Partial<Record<Aspect, AspectCamera>>;
  actors: Actor[];
  cards: Card[];
  has_cards: boolean;
  beat: string | null;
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

const checkCamera = (v: unknown, path: string): void => {
  const c = obj(v, path);
  num(c, "x", path);
  num(c, "y", path);
  num(c, "zoom", path);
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

const checkShot = (v: unknown, path: string, aspects: string[], t: Obj): void => {
  const s = obj(v, path);
  str(s, "id", path);
  if (typeof s.in_slice !== "boolean") fail(`${path}.in_slice`, "must be a boolean");
  int(s, "record_f", path);
  int(s, "dur_f", path);
  pair(s, "render_f", path);
  const loc = str(s, "location", path);
  if (!(loc in obj(t.locations, "locations"))) fail(`${path}.location`, `unknown location ${loc}`);
  const key = obj(s.key, `${path}.key`);
  const tint = arr(key.tint, `${path}.key.tint`);
  if (tint.length !== 2 || typeof tint[0] !== "string" || typeof tint[1] !== "number") fail(`${path}.key.tint`, "must be [colour, alpha]");
  arr(key.sky, `${path}.key.sky`);
  str(key, "haze", `${path}.key`);
  const cam = obj(s.camera, `${path}.camera`);
  for (const a of aspects) checkCamera(cam[a], `${path}.camera.${a}`);
  const rigs = obj(t.rigs, "rigs");
  arr(s.actors, `${path}.actors`).forEach((av, i) => {
    const ap = `${path}.actors[${i}]`;
    const a = obj(av, ap);
    const rig = str(a, "rig", ap);
    if (!(rig in rigs)) fail(`${ap}.rig`, `unknown rig ${rig}`);
    num(a, "x", ap);
    num(a, "y", ap);
    num(a, "scale", ap);
    str(a, "view", ap);
    str(a, "pose", ap);
    arr(a.keys, `${ap}.keys`);
  });
  arr(s.cards, `${path}.cards`).forEach((cv, i) => {
    const cp = `${path}.cards[${i}]`;
    const c = obj(cv, cp);
    str(c, "id", cp);
    oneOf(c, "kind", ["title", "label", "count", "rule"] as const, cp);
    str(c, "header", cp);
    str(c, "ink", cp);
    int(c, "at_f", cp);
    int(c, "dur_f", cp);
    oneOf(c, "out", ["cut", "peel"] as const, cp);
    oneOf(c, "anchor", ["world", "screen"] as const, cp);
  });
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
  obj(t.rigs, "rigs");
  obj(t.locations, "locations");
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
