import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { contractTimeline } from "./fixtures/contract.ts";
import { faceBoxes } from "./faceBoxes.ts";

const dp = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8")).deadprint;

test("a still actor's face box is its head-frame box inflated by face_margin_u, on screen in reference px", () => {
  assert.deepEqual(faceBoxes(contractTimeline(), "9x16", 110, 12, dp), [{ shot: "s04", cast: "milo", box: [452, 1232, 216, 200] }]);
});

test("a flipped actor's face box is mirrored about its x", () => {
  const t = contractTimeline();
  t.shots[3].actors[0].flip = true;
  assert.deepEqual(faceBoxes(t, "9x16", 110, 12, dp), [{ shot: "s04", cast: "milo", box: [412, 1232, 216, 200] }]);
});

test("the face box follows the head pose", () => {
  const t = contractTimeline();
  t.shots[3].actors[0].pose = "nod";
  const [{ box }] = faceBoxes(t, "9x16", 110, 12, dp);
  assert.notDeepEqual(box, [452, 1232, 216, 200]);
});

test("a moving actor's boxes are unioned over the span", () => {
  const t = contractTimeline();
  const one = faceBoxes(t, "9x16", 110, 1, dp)[0].box;
  t.shots[3].actors[0].keys = [{ at_f: 0, x: 1600 }, { at_f: 12, x: 1700 }];
  const [{ box }] = faceBoxes(t, "9x16", 108, 13, dp);
  assert.deepEqual(box, [one[0], one[1], one[2] + 200, one[3]]);
});

test("a span across a cut gives the faces of both shots", () => {
  const got = faceBoxes(contractTimeline(), "9x16", 44, 8, dp).map((b) => `${b.shot}:${b.cast}`);
  assert.deepEqual(got, ["s01:milo", "s01:vex", "s02:milo"]);
});

test("an actor off screen over the whole span has no face box", () => {
  const t = contractTimeline();
  t.shots[3].actors[0].x = 9000;
  assert.deepEqual(faceBoxes(t, "9x16", 110, 12, dp), []);
});

test("a Splash shot without a location still gives its actors' faces", () => {
  assert.deepEqual(faceBoxes(contractTimeline(), "16x9", 80, 4, dp).map((b) => b.shot), ["s03"]);
});

test("an fg silhouette in a Flat shot has no face box, even under a card", () => {
  const t = contractTimeline();
  const s = t.shots[1];
  s.actors[0].plane = "fg";
  s.cards = [{ id: "s02.k1", kind: "rule", header: "MUG NOTICE", body: null, number: null, ink: "#FF4B33", at_f: 0, dur_f: 20, out: "cut", anchor: "screen", x: null, y: null, words: 2, icon: null, chip: null, foot: null }];
  assert.deepEqual(faceBoxes(t, "9x16", s.record_f, 20, dp), []);
  s.actors[0].plane = "stage";
  assert.equal(faceBoxes(t, "9x16", s.record_f, 20, dp).length, 1);
});

const s04Live = () => {
  const t = contractTimeline();
  t.shots[3].deadpan_from_f = null;
  return t;
};

test("the face box moves with an add overlay on the head", () => {
  const base = faceBoxes(s04Live(), "9x16", 110, 1, dp)[0].box;
  const t = s04Live();
  t.shots[3].actors[0].keys = [{ at_f: 0, add: { head: { dx: 40 } }, snap: true }];
  assert.deepEqual(faceBoxes(t, "9x16", 110, 1, dp)[0].box, [base[0] + 80, base[1], base[2], base[3]]);
});

test("the face box takes in the idle's bob over the span", () => {
  const still = faceBoxes(s04Live(), "9x16", 108, 24, dp)[0].box;
  const t = s04Live();
  t.shots[3].actors[0].idle = "sway";
  const box = faceBoxes(t, "9x16", 108, 24, dp)[0].box;
  assert.ok(box[3] >= still[3] + 12, `${box} vs ${still}`);
});

test("the face box follows the camera path's keys", () => {
  const t = s04Live();
  t.shots[3].camera["9x16"]!.keys = [{ at_f: 12, x: 1700, y: 1500, zoom: 2, ease: "linear" }];
  const at0 = faceBoxes(t, "9x16", 108, 1, dp)[0].box;
  const at12 = faceBoxes(t, "9x16", 120, 1, dp)[0].box;
  assert.deepEqual(at12, [at0[0] - 200, at0[1], at0[2], at0[3]]);
});
