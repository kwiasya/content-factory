import { test } from "node:test";
import assert from "node:assert/strict";
import { contractTimeline } from "./fixtures/contract.ts";
import { actorAt, poseWeight, shotActorAt, stepFrame } from "./steps.ts";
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

const still: Actor = { ...milo, keys: [], cycles: [], idle: null };

test("a key's ease shapes the x and y travel into it, linear by default", () => {
  const eased: Actor = { ...still, keys: [{ at_f: 0, x: 0, y: 0 }, { at_f: 10, x: 100, y: 50, ease: "in" }] };
  near(at(eased, 4).x, 6.4);
  near(at(eased, 4).y, 3.2);
  const out: Actor = { ...still, keys: [{ at_f: 0, x: 0 }, { at_f: 10, x: 100, ease: "out" }] };
  near(at(out, 4).x, 78.4);
  near(at(out, 10).x, 100);
  const plain: Actor = { ...still, keys: [{ at_f: 0, x: 0 }, { at_f: 10, x: 100 }] };
  near(at(plain, 4).x, 40);
});

test("an add key blends its overlay in with the pose timing and adds it to the pose", () => {
  const a: Actor = { ...still, pose: "nod", keys: [{ at_f: 10, add: { head: { rot: 20, dy: -4 } } }, { at_f: 30, add: {} }] };
  near(at(a, 10).pose.head.rot ?? 0, 10);
  near(at(a, 12).pose.head.rot ?? 0, 10 + 20 * poseWeight(2, 4, timing));
  near(at(a, 16).pose.head.rot ?? 0, 10 + 20 * poseWeight(6, 4, timing));
  near(at(a, 24).pose.head.rot ?? 0, 30);
  near(at(a, 24).pose.head.dy ?? 0, 2);
  near(at(a, 34).pose.head.rot ?? 0, 30 - 20 * poseWeight(4, 4, timing));
  near(at(a, 44).pose.head.rot ?? 0, 10);
  near(at(a, 44).pose.head.dy ?? 0, 6);
});

test("an add key with snap lands on its frame, and scale multiplies", () => {
  const a: Actor = { ...still, pose: "nod", keys: [{ at_f: 6, add: { head: { scale: 1.5 }, arm_l: { rot: -6 } }, snap: true }] };
  near(at(a, 4).pose.head.scale ?? 1, 1);
  near(at(a, 6).pose.head.scale ?? 1, 1.5);
  near(at(a, 6).pose.arm_l.rot ?? 0, -6);
  near(at(a, 6).pose.head.rot ?? 0, 10);
});

test("an add overlay sits on top of a cycle", () => {
  const a: Actor = { ...milo, idle: null, keys: [{ at_f: 0, add: { head: { dx: 10 }, leg_l: { rot: 5 } }, snap: true }] };
  const b: Actor = { ...milo, idle: null, keys: [] };
  for (const f of [2, 4, 6, 10]) {
    near(at(a, f).pose.head.dx ?? 0, (at(b, f).pose.head.dx ?? 0) + 10);
    near(at(a, f).pose.leg_l.rot ?? 0, (at(b, f).pose.leg_l.rot ?? 0) + 5);
  }
});

const idling: Actor = { ...still, idle: "sway" };
const env = (seed: string, deadpanFrom: number | null = null) => ({ seed, deadpanFrom });
const atIdle = (a: Actor, f: number, e = env("s01|milo|0"), durF = 400) => actorAt(a, rig, f, durF, 2, timing, e);

test("an idle moves its parts and the actor's root periodically, within its amplitudes", () => {
  let moved = false;
  for (let f = 0; f < 120; f += 2) {
    const s = atIdle(idling, f);
    assert.ok(Math.abs(s.pose.head.rot ?? 0) <= 3 + 1e-9);
    assert.ok(Math.abs(s.y - 1900) <= 4 + 1e-9);
    near(s.pose.head.rot ?? 0, atIdle(idling, f + 120).pose.head.rot ?? 0);
    near(s.y, atIdle(idling, f + 120).y);
    near(s.pose.head.rot ?? 0, atIdle(idling, f + 24).pose.head.rot ?? 0);
    near(s.y, atIdle(idling, f + 30).y);
    if ((s.pose.head.rot ?? 0) !== 0) moved = true;
  }
  assert.ok(moved);
  near(atIdle(idling, 6).pose.arm_l.rot ?? 0, 6);
  assert.equal(atIdle(idling, 5).pose.head.rot, atIdle(idling, 4).pose.head.rot);
});

test("an idle's root shift scales with the actor", () => {
  const big: Actor = { ...idling, scale: 2 };
  for (const f of [0, 6, 12, 18]) near(atIdle(big, f).y - 1900, 2 * (atIdle(idling, f).y - 1900));
});

test("an idle is seeded per actor and needs a seed to run", () => {
  const rots = (seed: string) => [0, 4, 8, 12].map((f) => atIdle(idling, f, env(seed)).pose.head.rot ?? 0);
  assert.notDeepEqual(rots("s01|milo|0"), rots("s01|milo|1"));
  assert.deepEqual(rots("s01|milo|0"), rots("s01|milo|0"));
  assert.deepEqual(at(idling, 8), at(still, 8));
});

test("an idle holds its value from deadpan_from_f on", () => {
  const e = env("s04|milo|0", 9);
  const tail = atIdle(idling, 9, e);
  for (const f of [10, 14, 30, 61]) {
    assert.deepEqual(atIdle(idling, f, e).pose, tail.pose);
    assert.equal(atIdle(idling, f, e).y, tail.y);
  }
  assert.notDeepEqual(atIdle(idling, 2, e).pose.head, tail.pose.head);
});

test("shotActorAt runs the idle with the Shot's seed, timing and deadpan tail", () => {
  const dp = { steps: { character: 2 }, timing_f: timing };
  const tl = contractTimeline();
  const s04 = tl.shots[3];
  s04.actors[0].idle = "sway";
  const at6 = shotActorAt(s04, 0, rig, 6, dp);
  assert.deepEqual(at6, actorAt(s04.actors[0], rig, 6, s04.dur_f, 2, timing, { seed: "s04|milo|0", deadpanFrom: 6 }));
  assert.deepEqual(shotActorAt(s04, 0, rig, 20, dp), at6);
  assert.notDeepEqual(shotActorAt(s04, 0, rig, 2, dp).pose, at6.pose);
});

test("an idle's authored phases set how its parts move against each other; the seed shifts the whole actor", () => {
  const rigP = { ...rig, idles: { pair: { parts: { head: { rot: 3, period_f: 24, phase: 0 }, root: { dy: 4, period_f: 24, phase: 0.25 } } } } };
  const a: Actor = { ...still, idle: "pair" };
  const s = (f: number, seed: string) => actorAt(a, rigP, f, 400, 2, timing, env(seed));
  for (const seed of ["s01|milo|0", "s02|milo|1"])
    for (const f of [0, 4, 10, 16]) near((s(f, seed).y - 1900) / 4, (s(f + 6, seed).pose.head.rot ?? 0) / 3);
  assert.notEqual(s(4, "s01|milo|0").pose.head.rot, s(4, "s02|milo|1").pose.head.rot);
});
