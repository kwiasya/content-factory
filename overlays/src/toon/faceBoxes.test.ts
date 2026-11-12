import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { contractDp, contractTimeline } from "./fixtures/contract.ts";
import { faceBoxes } from "./faceBoxes.ts";

const dp = contractDp(JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8")));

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
