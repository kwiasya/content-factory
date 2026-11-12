import { test } from "node:test";
import assert from "node:assert/strict";
import { actorAt, stepFrame } from "./steps.ts";
import type { Actor } from "./timeline.ts";

test("stepFrame holds each value for n frames", () => {
  assert.deepEqual([0, 1, 2, 3, 4, 5].map((f) => stepFrame(f, 2)), [0, 0, 2, 2, 4, 4]);
  assert.deepEqual([0, 1, 2, 3, 4].map((f) => stepFrame(f, 3)), [0, 0, 0, 3, 3]);
});

test("stepFrame steps negative frames down", () => {
  assert.deepEqual([-1, -2, -3].map((f) => stepFrame(f, 2)), [-2, -2, -4]);
});

const vex: Actor = {
  cast: "vex", rig: "vex", plane: "stage", x: 1500, y: 1900, view: "front", pose: "idle", scale: 2,
  face: { eyes: "half", brows: "neutral", mouth: "X" },
  keys: [{ at_f: 0, x: 1900 }, { at_f: 12, x: 1500, pose: "fists", face: { mouth: "flat" } }],
  cast_ink: null,
};

test("actorAt moves between keys on 2s and holds pose until its key", () => {
  assert.equal(actorAt(vex, 0, 60, 2).x, 1900);
  assert.equal(actorAt(vex, 6, 60, 2).x, 1700);
  assert.equal(actorAt(vex, 7, 60, 2).x, 1700);
  assert.equal(actorAt(vex, 11, 60, 2).pose, "idle");
  const at12 = actorAt(vex, 12, 60, 2);
  assert.equal(at12.x, 1500);
  assert.equal(at12.pose, "fists");
  assert.deepEqual(at12.face, { eyes: "half", brows: "neutral", mouth: "flat" });
});

test("actorAt holds the first and last pose in the handles", () => {
  assert.equal(actorAt(vex, -15, 60, 2).x, 1900);
  assert.equal(actorAt(vex, 70, 60, 2).pose, "fists");
});

test("an actor without keys keeps its base values", () => {
  const a = actorAt({ ...vex, keys: [] }, 30, 60, 2);
  assert.equal(a.x, 1500);
  assert.equal(a.pose, "idle");
});
