import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { blinkStarts, breath, isBlinking } from "./idle.ts";

const dp = JSON.parse(fs.readFileSync(new URL("../../../../formats/cartoon/style.json", import.meta.url), "utf8")).deadprint;
const timing = dp.timing_f;
const step = dp.steps.character;

test("blinks are deterministic per seed and differ between seeds", (t) => {
  const a = blinkStarts("s01|milo|0", 2000, timing, step);
  assert.deepEqual(blinkStarts("s01|milo|0", 2000, timing, step), a);
  assert.notDeepEqual(blinkStarts("s03|vex|0", 2000, timing, step), a);
  t.diagnostic(`demo s01|milo|0 blinks start at ${a.slice(0, 3).join(", ")}`);
  t.diagnostic(`demo s05|milo|0 blinks start at ${blinkStarts("s05|milo|0", 200, timing, step).join(", ")}`);
});

test("gaps between blinks are within blink_gap and starts sit on the character step", () => {
  for (const seed of ["s01|milo|0", "s03|vex|0", "x|y|7"]) {
    const s = blinkStarts(seed, 3000, timing, step);
    assert.ok(s.length > 15);
    assert.ok(s[0] >= timing.blink_gap[0] / 4 && s[0] <= timing.blink_gap[0]);
    for (let i = 1; i < s.length; i++) {
      const gap = s[i] - s[i - 1];
      assert.ok(gap >= timing.blink_gap[0] && gap <= timing.blink_gap[1], `${seed} gap ${gap}`);
    }
    for (const v of s) assert.equal(v % step, 0);
  }
});

test("each blink closes the eyes for exactly blink frames", () => {
  const seed = "s01|milo|0";
  const [first] = blinkStarts(seed, 400, timing, step);
  const closed = [];
  for (let f = 0; f < first + 20; f++) if (isBlinking(seed, f, timing, step)) closed.push(f);
  assert.deepEqual(closed, Array.from({ length: timing.blink }, (_, i) => first + i));
});

test("head handle frames hold frame 0 for the blink", () => {
  const seed = "s01|milo|0";
  assert.equal(isBlinking(seed, -3, timing, step), isBlinking(seed, 0, timing, step));
});

test("breath moves the torso by at most breath_pct / 2 percent", () => {
  const vals = Array.from({ length: 200 }, (_, f) => breath("s01|milo|0", f, { inCycle: false, deadpanFrom: null }, timing, step));
  const max = Math.max(...vals.map(Math.abs));
  assert.ok(max > 0 && max <= timing.breath_pct / 200 + 1e-12);
});

test("breath is zero inside a cycle and from deadpanFrom on", () => {
  for (let f = 0; f < 120; f++) assert.equal(breath("s01|milo|0", f, { inCycle: true, deadpanFrom: null }, timing, step), 0);
  const on = Array.from({ length: 120 }, (_, f) => breath("s05|milo|0", f, { inCycle: false, deadpanFrom: 36 }, timing, step));
  assert.ok(on.slice(0, 36).some((v) => v !== 0));
  assert.ok(on.slice(36).every((v) => v === 0));
});

test("breath steps on the character step", () => {
  for (let f = 0; f < 60; f += step) assert.equal(breath("a", f + 1, { inCycle: false, deadpanFrom: null }, timing, step), breath("a", f, { inCycle: false, deadpanFrom: null }, timing, step));
});
