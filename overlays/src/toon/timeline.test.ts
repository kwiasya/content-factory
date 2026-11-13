import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { contractTimeline } from "./fixtures/contract.ts";
import { assertRenderIndex, assertTimeline } from "./timeline.ts";

const load = () => JSON.parse(JSON.stringify(contractTimeline()));

const compiled = (rel: string) => JSON.parse(fs.readFileSync(new URL(rel, import.meta.url), "utf8"));

test("assertTimeline accepts the contract fixture, the compiled demo and the compiled full fixture", () => {
  assert.equal(assertTimeline(load()).shots.length, 4);
  assert.equal(assertTimeline(compiled("../../../formats/cartoon/demo/timeline.json")).shots.length, 5);
  assertTimeline(compiled("../../../tests/fixtures/toon/full/timeline.json"));
});

test("assertTimeline rejects a wrong schema string naming the field", () => {
  const t = load();
  t.schema = "cf-toon-timeline/2";
  assert.throws(() => assertTimeline(t), /schema/);
});

test("assertTimeline names the path of a missing nested field", () => {
  const t = load();
  delete t.shots[2].dur_f;
  assert.throws(() => assertTimeline(t), /shots\[2\]\.dur_f/);
});

test("assertTimeline requires each caption's key span", () => {
  const t = load();
  delete t.captions[1].key_span;
  assert.throws(() => assertTimeline(t), /captions\[1\]\.key_span/);
});

test("assertTimeline rejects a shot whose camera lacks an aspect", () => {
  const t = load();
  delete t.shots[0].camera["16x9"];
  assert.throws(() => assertTimeline(t), /shots\[0\]\.camera\.16x9/);
});

test("a null location passes only in Splash", () => {
  const t = load();
  t.shots[0].location = null;
  assert.throws(() => assertTimeline(t), /shots\[0\]\.location: null only in the splash register/);
});

test("a power key without sky or haze passes in Splash and fails in Flat", () => {
  const t = load();
  t.shots[2].location = "kitchen";
  assertTimeline(t);
  t.shots[2].register = "flat";
  assert.throws(() => assertTimeline(t), /shots\[2\]\.key\.sky/);
});

test("a Splash key needs its rim ink", () => {
  const t = load();
  delete t.shots[2].key.rim;
  assert.throws(() => assertTimeline(t), /shots\[2\]\.key\.rim/);
});

test("deadpan_from_f is an integer or null", () => {
  const t = load();
  t.shots[3].deadpan_from_f = "6";
  assert.throws(() => assertTimeline(t), /shots\[3\]\.deadpan_from_f/);
  delete t.shots[3].deadpan_from_f;
  assert.throws(() => assertTimeline(t), /shots\[3\]\.deadpan_from_f/);
});

test("actors need flip and cycles, and a cycle must name one of its rig's cycles", () => {
  const t = load();
  delete t.shots[0].actors[1].flip;
  assert.throws(() => assertTimeline(t), /shots\[0\]\.actors\[1\]\.flip/);
  const u = load();
  u.shots[0].actors[0].cycles[0].name = "run";
  assert.throws(() => assertTimeline(u), /shots\[0\]\.actors\[0\]\.cycles\[0\]\.name: unknown cycle run/);
});

test("actor keys may carry flip, move_f and snap of the right types", () => {
  const t = load();
  t.shots[0].actors[0].keys[1].move_f = -1;
  assert.throws(() => assertTimeline(t), /shots\[0\]\.actors\[0\]\.keys\[1\]\.move_f/);
  const u = load();
  u.shots[0].actors[0].keys[2].snap = "yes";
  assert.throws(() => assertTimeline(u), /keys\[2\]\.snap/);
});

test("an actor's face names eyes, brows, mouth, gaze and hands; a key's face only some of them", () => {
  const t = load();
  delete t.shots[0].actors[0].face.hands;
  assert.throws(() => assertTimeline(t), /shots\[0\]\.actors\[0\]\.face\.hands/);
  const u = load();
  u.shots[0].actors[0].keys[1].face.hands = 3;
  assert.throws(() => assertTimeline(u), /shots\[0\]\.actors\[0\]\.keys\[1\]\.face\.hands/);
  const v = load();
  v.shots[0].actors[0].keys[1].face.nose = "big";
  assert.throws(() => assertTimeline(v), /keys\[1\]\.face\.nose: unknown face field/);
});

test("cards carry icon, chip and foot, each null or of its type", () => {
  const t = load();
  t.shots[0].cards[0].icon = "bell";
  assert.throws(() => assertTimeline(t), /shots\[0\]\.cards\[0\]\.icon/);
  const u = load();
  delete u.shots[0].cards[1].foot;
  assert.throws(() => assertTimeline(u), /shots\[0\]\.cards\[1\]\.foot/);
});

test("a transition's ink is a colour or null", () => {
  const t = load();
  delete t.transitions[0].ink;
  assert.throws(() => assertTimeline(t), /transitions\[0\]\.ink/);
});

test("rig parts need an explicit direction and a known shape", () => {
  const t = load();
  delete t.rigs.civ.views.front.parts[1].dir;
  assert.throws(() => assertTimeline(t), /rigs\.civ\.views\.front\.parts\[1\]\.dir/);
  const u = load();
  u.rigs.civ.views.front.parts[4].shape.pts = [[0, 0]];
  assert.throws(() => assertTimeline(u), /parts\[4\]\.shape\.pts/);
});

test("a rig's face names a part and carries its skin; only props go without one", () => {
  const t = load();
  t.rigs.civ.views.front.face.part = "torso";
  assert.throws(() => assertTimeline(t), /rigs\.civ\.views\.front\.face\.part: unknown part torso/);
  const u = load();
  delete u.rigs.hero.views.profile.face.skin_shade;
  assert.throws(() => assertTimeline(u), /rigs\.hero\.views\.profile\.face\.skin_shade/);
  const v = load();
  delete v.rigs.civ.views.front.face;
  assert.throws(() => assertTimeline(v), /rigs\.civ\.views\.front\.face/);
  v.rigs.civ.kind = "prop";
  delete v.rigs.civ.views.front.face_box;
  delete v.rigs.civ.views.profile.face;
  delete v.rigs.civ.views.profile.face_box;
  assertTimeline(v);
});

test("hand slots carry style, size and fill", () => {
  const t = load();
  t.rigs.civ.views.front.slots.hand_l.style = "claw";
  assert.throws(() => assertTimeline(t), /slots\.hand_l\.style/);
});

test("rig cycles name known poses", () => {
  const t = load();
  t.rigs.civ.cycles.walk.poses = ["walk_a", "skip"];
  assert.throws(() => assertTimeline(t), /rigs\.civ\.cycles\.walk\.poses\[1\]: unknown pose skip/);
});

test("location items' radius, opacity and blur are numbers", () => {
  const t = load();
  t.locations.kitchen.planes.far[0].opacity = "0.8";
  assert.throws(() => assertTimeline(t), /locations\.kitchen\.planes\.far\[0\]\.opacity/);
});

test("assertRenderIndex accepts a minimal index and rejects a bad entry kind", () => {
  const idx = {
    schema: "cf-toon-render-index/1",
    timeline: "/x/timeline.json",
    source_hash: "sha256:a",
    engine_hash: "sha256:b",
    entries: [
      { id: "preview.9x16", kind: "preview", aspect: "9x16", file: "/x/p.mp4", frames: 10, width: 1080, height: 1920, codec: "h264", alpha: false, hash: "0123456789abcdef", status: "rendered" },
    ],
  };
  assert.equal(assertRenderIndex(idx).entries.length, 1);
  idx.entries[0].kind = "poster";
  assert.throws(() => assertRenderIndex(idx), /entries\[0\]\.kind/);
});

test("assertTimeline accepts a rig with contact null and still rejects a malformed contact", () => {
  const t = load();
  const rig = Object.values(t.rigs)[0] as Record<string, unknown>;
  rig.contact = null;
  assertTimeline(t);
  rig.contact = [60];
  assert.throws(() => assertTimeline(t), /contact/);
});

test("assertTimeline checks each camera key, naming its path", () => {
  const t = load();
  delete t.shots[1].camera["9x16"].keys[0].ease;
  assert.throws(() => assertTimeline(t), /shots\[1\]\.camera\.9x16\.keys\[0\]\.ease/);
  const u = load();
  delete u.shots[0].camera["16x9"].keys;
  assert.throws(() => assertTimeline(u), /shots\[0\]\.camera\.16x9\.keys: must be a list/);
  const v = load();
  v.shots[1].camera["9x16"].keys[0].zoom = "2";
  assert.throws(() => assertTimeline(v), /shots\[1\]\.camera\.9x16\.keys\[0\]\.zoom/);
});

test("assertTimeline checks actor key ease and add overlays", () => {
  const t = load();
  t.shots[0].actors[0].keys[0].ease = "bounce";
  assert.throws(() => assertTimeline(t), /shots\[0\]\.actors\[0\]\.keys\[0\]\.ease/);
  const u = load();
  u.shots[0].actors[0].keys[0].add = { head: { rot: "10" } };
  assert.throws(() => assertTimeline(u), /shots\[0\]\.actors\[0\]\.keys\[0\]\.add\.head\.rot/);
  const v = load();
  v.shots[0].actors[0].keys[0].add = { head: { tilt: 3 } };
  assert.throws(() => assertTimeline(v), /keys\[0\]\.add\.head\.tilt: unknown field/);
  const w = load();
  w.shots[0].actors[0].keys[0].add = { head: { rot: 4, scale: 1.1 } };
  assertTimeline(w);
});

test("assertTimeline checks the actor idle against its rig's idles", () => {
  const t = load();
  t.shots[0].actors[0].idle = "dance";
  assert.throws(() => assertTimeline(t), /shots\[0\]\.actors\[0\]\.idle: unknown idle dance/);
  const u = load();
  delete u.shots[0].actors[1].idle;
  assert.throws(() => assertTimeline(u), /shots\[0\]\.actors\[1\]\.idle/);
  const v = load();
  v.rigs.civ.idles.sway.parts.head.period_f = 2.5;
  assert.throws(() => assertTimeline(v), /rigs\.civ\.idles\.sway\.parts\.head\.period_f/);
  const w = load();
  delete w.rigs.civ.idles.sway.parts.root.phase;
  assert.throws(() => assertTimeline(w), /rigs\.civ\.idles\.sway\.parts\.root\.phase/);
});

test("assertTimeline checks each Shot's motion list", () => {
  const t = load();
  t.shots[0].motion[0].kind = "wiggle";
  assert.throws(() => assertTimeline(t), /shots\[0\]\.motion\[0\]/);
  const u = load();
  delete u.shots[1].motion;
  assert.throws(() => assertTimeline(u), /shots\[1\]\.motion/);
});
