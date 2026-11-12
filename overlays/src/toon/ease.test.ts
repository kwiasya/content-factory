import { test } from "node:test";
import assert from "node:assert/strict";
import { inOut, outBack, stampScale } from "./ease.ts";

const timing = { stamp_in: 5, stamp_from_scale: 1.18 };

test("outBack starts at 0, ends at 1 and overshoots past 1 near 0.7", () => {
  assert.equal(outBack(0), 0);
  assert.ok(Math.abs(outBack(1) - 1) < 1e-12);
  assert.ok(outBack(0.7) > 1);
});

test("inOut is symmetric around the midpoint and clamps", () => {
  assert.equal(inOut(0), 0);
  assert.equal(inOut(1), 1);
  assert.ok(Math.abs(inOut(0.5) - 0.5) < 1e-12);
  assert.equal(inOut(-1), 0);
  assert.equal(inOut(2), 1);
});

test("stamp scale goes from 1.18 to 1 over 5 frames", () => {
  assert.equal(stampScale(0, timing), 1.18);
  assert.ok(Math.abs(stampScale(5, timing) - 1) < 1e-12);
  assert.equal(stampScale(9, timing), 1);
  assert.equal(stampScale(-3, timing), 1.18);
});
