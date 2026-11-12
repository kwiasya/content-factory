import { test } from "node:test";
import assert from "node:assert/strict";
import { contractTimeline } from "./fixtures/contract.ts";
import { applyM, partBox, worldMatrices } from "./rig.ts";

const close = (a: number[], b: number[]) => a.forEach((v, i) => assert.ok(Math.abs(v - b[i]) < 1e-6, `${a} vs ${b}`));
const front = () => contractTimeline().rigs.civ.views.front;

test("a part's box spans h above its pivot when up, below when down and around it when center", () => {
  assert.deepEqual(partBox({ type: "rect", w: 20, h: 60 }, "up"), { x: -10, y: -60, w: 20, h: 60 });
  assert.deepEqual(partBox({ type: "rect", w: 20, h: 60 }, "down"), { x: -10, y: 0, w: 20, h: 60 });
  assert.deepEqual(partBox({ type: "rect", w: 20, h: 60 }, "center"), { x: -10, y: -30, w: 20, h: 60 });
});

test("poly and path boxes come from their points whatever the direction", () => {
  assert.deepEqual(partBox({ type: "poly", pts: [[-50, 0], [50, 0], [0, -30]], r: 4 }, "down"), { x: -50, y: -30, w: 100, h: 30 });
  assert.deepEqual(partBox({ type: "path", d: "M -7 0 L 7 0 Q 9 14 0 10 C -3 4 -4 -2 -6 -1 H -12 V 3 Z" }, "up"), { x: -12, y: -2, w: 21, h: 16 });
});

test("path numbers may carry exponents with either sign, as Python reads them", () => {
  assert.deepEqual(partBox({ type: "path", d: "M -1e+1 0 L 2.5E1 5e-1 L .5 3 Z" }, "up"), { x: -10, y: 0, w: 35, h: 3 });
});

test("a relative path command throws", () => {
  assert.throws(() => partBox({ type: "path", d: "M 0 0 l 5 5" }, "up"), /only absolute/);
});

test("worldMatrices chains pivots and adds the pose rotation to the rest rotation", () => {
  const m = worldMatrices(front(), { head: { dy: 6 }, arm_l: { rot: 4 } });
  close(applyM(m.head, [0, 0]), [0, -162]);
  const r = (10 * Math.PI) / 180;
  close(applyM(m.arm_l, [0, 84]), [-50 - 84 * Math.sin(r), -156 + 84 * Math.cos(r)]);
  close(applyM(m.hair, [0, 0]), [0, -232]);
});

test("worldMatrices scales a part about its pivot", () => {
  const m = worldMatrices(front(), { head: { scale: 2 } });
  close(applyM(m.head, [10, -10]), [20, -188]);
  close(applyM(m.hair, [0, 0]), [0, -308]);
});

test("a part with an unknown parent throws with its id", () => {
  const v = front();
  v.parts[1].parent = "pelvis";
  assert.throws(() => worldMatrices(v, {}), /leg_l.*pelvis/);
});
