import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import hashFields from "./hash-fields.json" with { type: "json" };
import { contractTimeline } from "./fixtures/contract.ts";
import { fileName, jobHash } from "./hash.ts";
import { previewOnlyJob, renderJobs, type Job } from "./renderJobs.ts";
import { episodeLayers } from "./episodeLayers.ts";
import type { ToonTimeline } from "./timeline.ts";

const style = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8"));
const dp = style.deadprint;
const load = (): ToonTimeline => contractTimeline();
const opts = { outDir: "/tmp/clips", preview: true, engineHash: "sha256:engine", dp };

type Kind = Job["kind"];
type Obj = Record<string, unknown>;
const TYPES = ["Shot", "Actor", "Card", "Caption", "Transition"] as const;
type TypeName = (typeof TYPES)[number];
const FIELDS = hashFields as Record<TypeName, Record<string, string | string[]>>;
const SLICES = ["picture", "cards", "caption", "transition", "faces"];
const kinds = (rows: [string, Kind[]][]): Record<string, Kind[]> => Object.fromEntries(rows);
const PRIMARY = kinds([["picture", ["picture"]], ["cards", ["cards"]], ["caption", ["caption"]], ["transition", ["transition"]], ["faces", ["caption", "cards"]]]);
const ALLOWED = kinds([["picture", ["picture", "transition"]], ["cards", ["cards"]], ["caption", ["caption"]], ["transition", ["transition"]], ["faces", ["caption", "cards"]]]);

const objectsOf = (t: ToonTimeline): Record<TypeName, Obj[]> => ({
  Shot: t.shots as unknown as Obj[],
  Actor: t.shots.flatMap((s) => s.actors) as unknown as Obj[],
  Card: t.shots.flatMap((s) => s.cards) as unknown as Obj[],
  Caption: t.captions as unknown as Obj[],
  Transition: t.transitions as unknown as Obj[],
});

type Mutation = { apply: (t: ToonTimeline) => void; rename?: (id: string) => string };
const s01 = (t: ToonTimeline) => t.shots[0];
const milo = (t: ToonTimeline) => t.shots[0].actors[0];
const rule = (t: ToonTimeline) => t.shots[0].cards[0];
const cap = (t: ToonTimeline) => t.captions[0];
const wipe = (t: ToonTimeline) => t.transitions[0];
const flash = (t: ToonTimeline) => t.transitions[1];

const MUTATIONS: Record<TypeName, Record<string, Mutation>> = {
  Shot: {
    id: {
      apply: (t) => {
        s01(t).id = "s0x";
        for (const tr of t.transitions) if (tr.from === "s01") tr.from = "s0x";
        for (const c of t.captions) if (c.shot === "s01") c.shot = "s0x";
      },
      rename: (id) => id.replace(/^s01\.(picture|cards)\./, "s0x.$1."),
    },
    scene: { apply: (t) => void (s01(t).scene = "sc09") },
    index: { apply: (t) => void (s01(t).index += 10) },
    in_slice: { apply: (t) => void (t.shots[3].in_slice = false) },
    record_f: { apply: (t) => void (t.shots[1].record_f += 3) },
    dur_f: { apply: (t) => void (s01(t).dur_f += 6) },
    render_f: { apply: (t) => void (s01(t).render_f = [-30, 78]) },
    location: { apply: (t) => void (s01(t).location = "barn") },
    key: { apply: (t) => void (s01(t).key = { ...s01(t).key, tint: ["#FF8A3D", 0.2] }) },
    register: { apply: (t) => void (s01(t).register = "splash") },
    camera: {
      apply: (t) => {
        for (const c of Object.values(s01(t).camera)) c.x += 9;
      },
    },
    actors: { apply: (t) => void (t.shots[0].actors[1].x += 9) },
    cards: { apply: (t) => void (rule(t).body = "Touch it once.") },
    has_cards: { apply: (t) => void (s01(t).has_cards = false) },
    beat: { apply: (t) => void (s01(t).beat = "punchline") },
    deadpan_from_f: { apply: (t) => void (t.shots[3].deadpan_from_f = 8) },
    motion: { apply: (t) => void (s01(t).motion = []) },
    notes: { apply: (t) => void (s01(t).notes = "rewritten") },
  },
  Actor: {
    clip: { apply: (t) => void (milo(t).clip = [0, 0, 1500, 1400]) },
    cast: { apply: (t) => void (milo(t).cast = "otto") },
    rig: { apply: (t) => void (milo(t).rig = "hero") },
    plane: { apply: (t) => void (milo(t).plane = "mid") },
    x: { apply: (t) => void (t.shots[0].actors[1].x += 9) },
    y: { apply: (t) => void (milo(t).y += 9) },
    view: { apply: (t) => void (milo(t).view = "profile") },
    pose: { apply: (t) => void (milo(t).pose = "nod") },
    scale: { apply: (t) => void (milo(t).scale = 1.1) },
    face: { apply: (t) => void (milo(t).face = { ...milo(t).face, mouth: "D" }) },
    keys: { apply: (t) => void (milo(t).keys[0].x = 1409) },
    cast_ink: { apply: (t) => void (milo(t).cast_ink = "#B83CE0") },
    flip: { apply: (t) => void (milo(t).flip = true) },
    cycles: { apply: (t) => void (milo(t).cycles = []) },
    idle: { apply: (t) => void (milo(t).idle = null) },
  },
  Card: {
    id: { apply: (t) => void (rule(t).id = "s01.k9") },
    kind: { apply: (t) => void (rule(t).kind = "count") },
    header: { apply: (t) => void (rule(t).header = "PIER NOTICE") },
    body: { apply: (t) => void (rule(t).body = "Touch it once.") },
    number: { apply: (t) => void (rule(t).number = 7) },
    ink: { apply: (t) => void (rule(t).ink = "#FFD60A") },
    at_f: { apply: (t) => void (rule(t).at_f += 1) },
    dur_f: { apply: (t) => void (rule(t).dur_f += 1) },
    out: { apply: (t) => void (rule(t).out = "cut") },
    anchor: { apply: (t) => void (rule(t).anchor = "world") },
    x: { apply: (t) => void (rule(t).x = 1000) },
    y: { apply: (t) => void (rule(t).y = 1000) },
    words: { apply: (t) => void (rule(t).words += 1) },
    icon: { apply: (t) => void (rule(t).icon = null) },
    chip: { apply: (t) => void (rule(t).chip = "11:06") },
    foot: { apply: (t) => void (rule(t).foot = "LOG 4") },
  },
  Caption: {
    id: { apply: (t) => void (cap(t).id = "s01.c9"), rename: (id) => id.replace(/^s01\.c1\./, "s01.c9.") },
    shot: { apply: (t) => void (cap(t).shot = "s02") },
    text: { apply: (t) => void (cap(t).text = "I FIXED THE TOASTERS") },
    lines: { apply: (t) => void (cap(t).lines = ["I FIXED", "THE TOASTER"]) },
    words: { apply: (t) => void (cap(t).words = 5) },
    key: { apply: (t) => void (cap(t).key = "FIXED") },
    key_span: { apply: (t) => void (cap(t).key_span = [2, 7]) },
    ink: { apply: (t) => void (cap(t).ink = "#FF4FA3") },
    record_f: { apply: (t) => void (cap(t).record_f += 4) },
    dur_f: { apply: (t) => void (cap(t).dur_f += 4) },
    aspects: { apply: (t) => void (cap(t).aspects = ["9x16"]) },
  },
  Transition: {
    id: { apply: (t) => void (flash(t).id = "t-flash"), rename: (id) => id.replace(/^t-s03\./, "t-flash.") },
    kind: { apply: (t) => void (flash(t).kind = "panel_slide") },
    chip: { apply: (t) => void (flash(t).chip = "LOG 4") },
    ink: { apply: (t) => void (flash(t).ink = "#19C9A3") },
    from: { apply: (t) => void (flash(t).from = "s01") },
    to: { apply: (t) => void (flash(t).to = "s04") },
    cut_f: { apply: (t) => void (wipe(t).cut_f += 1) },
    record_f: { apply: (t) => void (wipe(t).record_f += 1) },
    dur_f: { apply: (t) => void (wipe(t).dur_f += 1) },
    from_f: { apply: (t) => void (wipe(t).from_f = [46, 48]) },
    to_f: { apply: (t) => void (wipe(t).to_f = [48, 52]) },
  },
};

const changedKinds = (a: Job[], b: Job[], rename: (id: string) => string = (id) => id): Set<Kind> => {
  const after = new Map(b.map((j) => [j.id, j]));
  const out = new Set<Kind>();
  for (const j of a) {
    const k = after.get(rename(j.id));
    if (k && k.hash !== j.hash && j.kind !== "preview") out.add(j.kind);
  }
  return out;
};

const compiled = (rel: string) => (): ToonTimeline => JSON.parse(fs.readFileSync(new URL(rel, import.meta.url), "utf8"));
const demo = compiled("../../../formats/cartoon/demo/timeline.json");
const full = compiled("../../../tests/fixtures/toon/full/timeline.json");
const TIMELINES: [string, () => ToonTimeline][] = [
  ["contract fixture", load],
  ["compiled demo", demo],
  ["compiled full fixture", full],
];

test("every Shot, Actor, Card, Caption and Transition key is hashed or listed as unhashed with a reason", () => {
  for (const type of TYPES)
    for (const [k, v] of Object.entries(FIELDS[type])) {
      const ok = typeof v === "string" ? /^unhashed:\S/.test(v) : v.length > 0 && v.every((x) => SLICES.includes(x));
      assert.ok(ok, `${type}.${k}: ${JSON.stringify(v)} is not a slice list or unhashed:<reason>`);
    }
  for (const [name, make] of TIMELINES) {
    const objects = objectsOf(make());
    for (const type of TYPES)
      for (const o of objects[type])
        for (const k of Object.keys(o)) assert.ok(k in FIELDS[type], `${name}: ${type}.${k} is not classified in hash-fields.json`);
  }
  const withClip = load();
  milo(withClip).clip = [0, 0, 1500, 1400];
  const seen = objectsOf(withClip);
  for (const type of TYPES) {
    const keys = new Set(seen[type].flatMap((o) => Object.keys(o)));
    assert.deepEqual(Object.keys(FIELDS[type]).filter((k) => !keys.has(k)), [], `${type}: classified keys the fixture never carries`);
    assert.deepEqual(Object.keys(FIELDS[type]).sort(), Object.keys(MUTATIONS[type]).sort(), `${type}: every classified key has a mutation`);
  }
  const base = renderJobs(load(), ["9x16", "16x9"], opts);
  const problems: string[] = [];
  for (const type of TYPES)
    for (const [k, v] of Object.entries(FIELDS[type])) {
      const t = load();
      const m = MUTATIONS[type][k];
      m.apply(t);
      const changed = changedKinds(base, renderJobs(t, ["9x16", "16x9"], opts), m.rename);
      const got = [...changed].sort().join(",") || "none";
      if (typeof v === "string") {
        if (changed.size) problems.push(`${type}.${k} is ${v} but changed ${got}`);
        continue;
      }
      for (const slice of v)
        if (!PRIMARY[slice].some((kind) => changed.has(kind))) problems.push(`${type}.${k} is ${slice} but changed ${got}`);
      const allowed = new Set(v.flatMap((slice) => ALLOWED[slice]));
      for (const kind of changed) if (!allowed.has(kind)) problems.push(`${type}.${k} is ${v.join("+")} but also changed ${kind}`);
    }
  assert.deepEqual(problems, []);
});

test("the compiled demo and full fixture give a job per pass, aspect and in-slice shot", () => {
  for (const [name, make] of TIMELINES.slice(1)) {
    const t = make();
    const jobs = renderJobs(t, ["9x16", "16x9"], opts);
    const shots = t.shots.filter((s) => s.in_slice);
    for (const a of ["9x16", "16x9"] as const) {
      const ids = jobs.filter((j) => j.aspect === a).map((j) => j.id);
      for (const s of shots) assert.ok(ids.includes(`${s.id}.picture.${a}`), `${name}: ${s.id}.picture.${a}`);
      for (const s of shots.filter((x) => x.has_cards)) assert.ok(ids.includes(`${s.id}.cards.${a}`), `${name}: ${s.id}.cards.${a}`);
      for (const c of t.captions.filter((x) => x.aspects.includes(a) && shots.some((s) => s.id === x.shot)))
        assert.ok(ids.includes(`${c.id}.${a}`), `${name}: ${c.id}.${a}`);
    }
  }
});

test("the fixture gives pictures, cards, transitions, captions and previews per aspect", () => {
  const jobs = renderJobs(load(), ["9x16", "16x9"], opts);
  const byAspect = (a: string) => jobs.filter((j) => j.aspect === a).map((j) => [j.id, j.kind, j.frames]);
  assert.deepEqual(byAspect("9x16"), [
    ["s01.picture.9x16", "picture", 78],
    ["s02.picture.9x16", "picture", 60],
    ["s03.picture.9x16", "picture", 60],
    ["s04.picture.9x16", "picture", 54],
    ["s01.cards.9x16", "cards", 78],
    ["t-s02.9x16", "transition", 6],
    ["t-s03.9x16", "transition", 2],
    ["s01.c1.9x16", "caption", 1],
    ["s02.c1.9x16", "caption", 1],
    ["s04.c1.9x16", "caption", 1],
    ["preview.9x16", "preview", 132],
  ]);
  const landscape = byAspect("16x9").map((j) => j[0]);
  assert.ok(!landscape.includes("s04.c1.16x9"));
  assert.equal(landscape.length, 10);
});

test("jobs carry their composition, canvas, codec and hashed file name", () => {
  const jobs = renderJobs(load(), ["16x9"], opts);
  const pic = jobs[0];
  assert.equal(pic.compositionId, "ToonShot");
  assert.deepEqual([pic.width, pic.height, pic.codec, pic.alpha], [1920, 1080, "prores_4444", false]);
  assert.deepEqual(pic.inputProps.pass, "picture");
  assert.match(pic.hash, /^[0-9a-f]{16}$/);
  assert.equal(pic.out, `/tmp/clips/s01-picture-16x9-${pic.hash.slice(0, 8)}.mov`);
  const kinds = (k: string) => jobs.filter((j) => j.kind === k).map((j) => [j.codec, j.alpha]);
  assert.deepEqual(kinds("cards"), [["prores_4444", true]]);
  assert.deepEqual(kinds("transition"), [["prores_4444", false], ["prores_4444", false]]);
  const c = jobs.find((j) => j.kind === "caption")!;
  assert.deepEqual([c.compositionId, c.codec, c.alpha], ["ToonCaption", "png", true]);
  assert.match(c.out, /s01-c1-16x9-[0-9a-f]{8}\.png$/);
});

test("an out-of-slice shot gives no jobs", () => {
  const t = load();
  t.shots[1].in_slice = false;
  const ids = renderJobs(t, ["9x16"], opts).map((j) => j.id);
  assert.ok(!ids.some((id) => id.startsWith("s02.")));
  assert.ok(!ids.includes("t-s02.9x16"));
  assert.ok(!ids.includes("t-s03.9x16"));
});

test("previews only with the preview option, and only lists the shots asked for", () => {
  const ids = renderJobs(load(), ["9x16"], { ...opts, preview: false, only: ["s02"] }).map((j) => j.id);
  assert.deepEqual(ids, ["s02.picture.9x16", "t-s02.9x16", "t-s03.9x16", "s02.c1.9x16"]);
});

test("jobHash is canonical over key order and fileName swaps dots for dashes", () => {
  assert.equal(jobHash({ a: 1, b: [1, { c: 2, d: 3 }] }, "e"), jobHash({ b: [1, { d: 3, c: 2 }], a: 1 }, "e"));
  assert.equal(fileName("s01.c1.9x16", "0123456789abcdef", "png"), "s01-c1-9x16-01234567.png");
});

const hashes = (t: ToonTimeline, aspects: ("9x16" | "16x9")[] = ["9x16", "16x9"], o = opts) =>
  Object.fromEntries(renderJobs(t, aspects, o).map((j) => [j.id, j.hash]));
const changedIds = (a: Record<string, string>, b: Record<string, string>) => Object.keys(a).filter((k) => a[k] !== b[k]);

test("hashes are stable and all change with the engine hash", () => {
  assert.deepEqual(hashes(load()), hashes(load()));
  const a = hashes(load());
  const c = hashes(load(), ["9x16", "16x9"], { ...opts, engineHash: "sha256:other" });
  assert.ok(Object.keys(a).every((k) => a[k] !== c[k]));
});

test("shifting every record frame by 30 keeps every clip hash", () => {
  const t = load();
  for (const s of t.shots) s.record_f += 30;
  for (const tr of t.transitions) {
    tr.record_f += 30;
    tr.cut_f += 30;
    tr.from_f = [tr.from_f[0] + 30, tr.from_f[1] + 30];
    tr.to_f = [tr.to_f[0] + 30, tr.to_f[1] + 30];
  }
  for (const c of t.captions) c.record_f += 30;
  t.duration_f += 30;
  assert.deepEqual(changedIds(hashes(load()), hashes(t)), ["preview.9x16", "preview.16x9"]);
});

test("a 16x9 camera edit leaves every 9x16 hash alone", () => {
  const t = load();
  t.shots[3].camera["16x9"]!.x += 50;
  assert.deepEqual(changedIds(hashes(load()), hashes(t)), ["s04.picture.16x9", "preview.16x9"]);
});

test("changing an actor's hands re-renders its picture and the transition out of it only", () => {
  const t = load();
  t.shots[0].actors[0].face.hands = "fist";
  assert.deepEqual(changedIds(hashes(load(), ["9x16"]), hashes(t, ["9x16"])), ["s01.picture.9x16", "t-s02.9x16", "preview.9x16"]);
  const u = load();
  u.shots[0].actors[0].keys[1].face = { ...u.shots[0].actors[0].keys[1].face, hands: "point" };
  assert.deepEqual(changedIds(hashes(load(), ["9x16"]), hashes(u, ["9x16"])), ["s01.picture.9x16", "t-s02.9x16", "preview.9x16"]);
});

test("changing a transition's ink changes its hash only", () => {
  const t = load();
  t.transitions[1].ink = "#19C9A3";
  assert.deepEqual(changedIds(hashes(load()), hashes(t)), ["t-s03.9x16", "preview.9x16", "t-s03.16x9", "preview.16x9"]);
});

test("moving an actor re-renders its picture, the transition into it and the captions over it", () => {
  const t = load();
  t.shots[1].actors[0].keys[0].x! += 40;
  assert.deepEqual(changedIds(hashes(load(), ["9x16"]), hashes(t, ["9x16"])), ["s02.picture.9x16", "t-s02.9x16", "t-s03.9x16", "s02.c1.9x16", "preview.9x16"]);
});

test("a Splash shot with a null location hashes without a plate", () => {
  const t = load();
  const before = hashes(t);
  t.locations.kitchen.planes.stage![0].w = 3100;
  const after = hashes(t);
  assert.ok(changedIds(before, after).every((id) => !id.startsWith("s03.")));
});

test("a preview-only job renders the episode composition for a record range, with its layers in the props and the file name", () => {
  const t = load();
  const job = previewOnlyJob(t, "9x16", { outDir: "/tmp/preview", layers: "picture", frames: [10, 40] });
  assert.deepEqual(
    [job.compositionId, job.codec, job.alpha, job.frames, job.frameRange, job.out, job.width, job.height],
    ["Toon-9x16", "h264", false, 30, [10, 39], "/tmp/preview/preview-9x16-picture-10-40.mp4", 1080, 1920],
  );
  assert.equal(job.inputProps.layers, "picture");
  assert.equal(job.inputProps.timeline, t);
  assert.equal("debug" in job.inputProps, false);
  const whole = previewOnlyJob(t, "16x9", { outDir: "/tmp/preview", layers: "all", frames: null });
  assert.deepEqual([whole.frames, whole.frameRange, whole.out], [132, null, "/tmp/preview/preview-16x9.mp4"]);
  assert.equal(previewOnlyJob(t, "9x16", { outDir: "/p", layers: "plate", frames: null }).out, "/p/preview-9x16-plate.mp4");
});

test("a preview-only range must lie inside the episode", () => {
  for (const frames of [[-1, 10], [10, 10], [100, 133]] as [number, number][])
    assert.throws(() => previewOnlyJob(load(), "9x16", { outDir: "/p", layers: "all", frames }), /--frames .* is not inside 0:132/);
});

test("episode layers: all draws everything, picture drops cards and captions, plate draws only the plates", () => {
  assert.deepEqual(episodeLayers("all"), { transitions: true, cards: true, captions: true, debug: undefined });
  assert.deepEqual(episodeLayers("picture"), { transitions: true, cards: false, captions: false, debug: undefined });
  assert.deepEqual(episodeLayers("plate"), { transitions: false, cards: false, captions: false, debug: { actors: false, fx: false } });
});

test("changing one Shot's motion in the full fixture changes that Shot's pictures, the transitions touching it and the previews, nothing else", () => {
  const base = full();
  const moving = base.shots.filter((s) => s.motion.length > 0);
  assert.ok(moving.length >= 2);
  for (const s of moving) {
    const t = full();
    const target = t.shots.find((x) => x.id === s.id)!;
    target.motion = target.motion.slice(1);
    const want = (["9x16", "16x9"] as const).flatMap((a) => [
      `${s.id}.picture.${a}`,
      ...base.transitions.filter((tr) => tr.from === s.id || tr.to === s.id).map((tr) => `${tr.id}.${a}`),
      `preview.${a}`,
    ]);
    assert.deepEqual(changedIds(hashes(base), hashes(t)).sort(), want.sort(), s.id);
  }
});

test("a preview-only PNG dump names a folder for the same composition and range, and h264 stays the default", () => {
  const t = load();
  const dump = previewOnlyJob(t, "9x16", { outDir: "/tmp/preview", layers: "picture", frames: [10, 40], codec: "png" });
  assert.deepEqual(
    [dump.compositionId, dump.codec, dump.frames, dump.frameRange, dump.out],
    ["Toon-9x16", "png", 30, [10, 39], "/tmp/preview/preview-9x16-picture-10-40-png"],
  );
  assert.equal(dump.inputProps.layers, "picture");
  assert.equal(previewOnlyJob(t, "9x16", { outDir: "/p", layers: "all", frames: null }).codec, "h264");
});

const moved = (before: (t: ToonTimeline) => void, after: (t: ToonTimeline) => void, aspects: ("9x16" | "16x9")[] = ["9x16", "16x9"]) => {
  const a = load();
  before(a);
  const b = load();
  after(b);
  return changedIds(hashes(a, aspects), hashes(b, aspects));
};

test("a camera key's zoom, ease or frame moves that aspect's picture and the faces under it, and nothing of the other aspect", () => {
  const key = (t: ToonTimeline) => t.shots[1].camera["9x16"]!.keys[0];
  for (const change of [(t: ToonTimeline) => void (key(t).zoom = 2.3), (t: ToonTimeline) => void (key(t).ease = "in"), (t: ToonTimeline) => void (key(t).at_f = 14)]) {
    const got = moved(() => {}, change);
    assert.ok(got.includes("s02.picture.9x16"), got.join(","));
    assert.ok(got.includes("s02.c1.9x16"), got.join(","));
    assert.ok(got.every((id) => id.endsWith(".9x16")), got.join(","));
  }
});

test("an actor key's add overlay moves its pictures and the faces of the captions and cards over it", () => {
  const add = (dx: number) => (t: ToonTimeline) => void (t.shots[0].actors[0].keys[0].add = { head: { dx } });
  const got = moved(add(10), add(30));
  for (const id of ["s01.picture.9x16", "s01.picture.16x9", "s01.c1.9x16", "s01.cards.9x16"]) assert.ok(got.includes(id), `${id} in ${got.join(",")}`);
});

test("an actor key's ease moves its pictures and the faces over it", () => {
  const got = moved(() => {}, (t) => void (t.shots[0].actors[0].keys[1].ease = "in"));
  for (const id of ["s01.picture.9x16", "s01.picture.16x9", "s01.c1.9x16", "s01.cards.9x16"]) assert.ok(got.includes(id), `${id} in ${got.join(",")}`);
});

test("a Rig idle moves the pictures of its actors' Shots and the faces over the idling actor", () => {
  const got = moved(() => {}, (t) => void (t.rigs.civ.idles!.sway.parts.root.dy = 12));
  for (const id of ["s01.picture.9x16", "s01.picture.16x9", "s01.c1.9x16", "s01.cards.9x16"]) assert.ok(got.includes(id), `${id} in ${got.join(",")}`);
});
