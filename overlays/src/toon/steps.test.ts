import { test } from "node:test";
import assert from "node:assert/strict";
import { contractTimeline } from "./fixtures/contract.ts";
import { actorAt, poseWeight, stepFrame } from "./steps.ts";
import type { Actor } from "./timeline.ts";

const timing = { pose_move: 4, anticipation: 3, overshoot: 2, anticipation_amt: 0.1, overshoot_amt: 0.08 };
const near = (a: number, b: number) => assert.ok(Math.abs(a - b) < 1e-9, `${a} vs ${b}`);
const t = contractTimeline();
const rig = t.rigs.civ;
const milo = t.shots[0].actors[0];
const at = (a: Actor, f: number, durF = 48) => actorAt(a, rig, f, durF, 2, timing);

test("stepFrame holds each value for n frames", () => {
  assert.deepEqual([0, 1, 2, 3, 4, 5].map((f) => stepFrame(f, 2)), [0, 0, 2, 2, 4, 4]);
  assert.deepEqual([0, 1, 2, 3, 4].map((f) => stepFrame(f, 3)), [0, 0, 0, 3, 3]);
});

test("stepFrame steps negative frames down", () => {
  assert.deepEqual([-1, -2, -3].map((f) => stepFrame(f, 2)), [-2, -2, -4]);
});

test("the blend dips by anticipation_amt, overshoots by overshoot_amt and settles at 1", () => {
  near(poseWeight(0, 4, timing), 0);
  near(poseWeight(1.5, 4, timing), -0.05);
  near(poseWeight(3, 4, timing), -0.1);
  near(poseWeight(7, 4, timing), 1.08);
  near(poseWeight(8, 4, timing), 1.04);
  near(poseWeight(9, 4, timing), 1);
  near(poseWeight(40, 4, timing), 1);
});

test("a pose key blends from the pose before it on the stepped frame", () => {
  assert.equal(at(milo, 23).pose.head, undefined);
  near(at(milo, 31).pose.head.rot ?? 0, 10 * (-0.1 + 1.18 * 0.9375));
  near(at(milo, 30).pose.head.rot ?? 0, 10 * (-0.1 + 1.18 * 0.9375));
  near(at(milo, 33).pose.head.dy ?? 0, 6 * 1.04);
  near(at(milo, 36).pose.head.rot ?? 0, 10);
  assert.equal(at(milo, 31).poseName, "nod");
  near(at(milo, 31).pose.arm_l.rot ?? 0, 6 + (0 - 6) * (-0.1 + 1.18 * 0.9375));
});

test("a snap key switches pose and flip on its frame", () => {
  const s = at(milo, 40);
  near(s.pose.head.rot ?? 0, 0);
  near(s.pose.arm_l.rot ?? 0, 6);
  assert.equal(s.flip, true);
  assert.equal(at(milo, 39).flip, false);
});

test("a key's move_f stretches the move", () => {
  const slow: Actor = { ...milo, keys: [{ at_f: 24, pose: "nod", move_f: 10 }], cycles: [] };
  near(at(slow, 34).pose.head.rot ?? 0, 10 * (-0.1 + 1.18 * 0.892));
});

test("a cycle steps through its poses linearly and overrides only the parts it names", () => {
  near(at(milo, 2).pose.leg_l.rot ?? 0, 20);
  near(at(milo, 4).pose.leg_l.rot ?? 0, 0);
  near(at(milo, 7).pose.leg_l.rot ?? 0, -20);
  near(at(milo, 10).pose.leg_l.rot ?? 0, 20);
  near(at(milo, 6).pose.head.dx ?? 0, -4);
  near(at(milo, 6).pose.arm_l.rot ?? 0, 6);
  assert.equal(at(milo, 6).cycle, "walk");
  assert.equal(at(milo, 18).cycle, null);
  assert.equal(at(milo, 18).pose.leg_l, undefined);
});

test("x moves between keys on 2s and the face merges key by key", () => {
  assert.equal(at(milo, 0).x, 1400);
  assert.equal(at(milo, 12).x, 1550);
  assert.equal(at(milo, 13).x, 1550);
  assert.deepEqual(at(milo, 24).face, { eyes: "half", brows: "neutral", mouth: "A", gaze: "left", hands: "fist" });
});

test("handles hold the first and last state", () => {
  assert.equal(at(milo, -15).x, 1400);
  assert.equal(at(milo, 70).flip, true);
  assert.equal(at(milo, 70).poseName, "idle");
});

test("an actor without keys or cycles keeps its base values", () => {
  const s = at({ ...milo, keys: [], cycles: [] }, 30);
  assert.deepEqual([s.x, s.y, s.view, s.flip, s.poseName, s.cycle], [1500, 1900, "front", false, "idle", null]);
  near(s.pose.arm_l.rot ?? 0, 6);
});

test("an unknown pose or cycle throws with the cast", () => {
  assert.throws(() => at({ ...milo, pose: "dab" }, 0), /milo.*dab/);
  assert.throws(() => at({ ...milo, cycles: [{ name: "run", at_f: 0, dur_f: 8 }] }, 0), /milo.*run/);
});
