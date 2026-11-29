import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { bubbleScale } from "./pop.ts";

const tokens = JSON.parse(readFileSync(new URL("../../../formats/roblox-world/style.json", import.meta.url), "utf8")).bubble;
const scales = (frames: number, swapIn: boolean, swapOut: boolean) =>
  Array.from({ length: frames }, (_, local) => bubbleScale(local, frames, swapIn, swapOut, tokens).scale);

test("a shortest bubble overshoots on its pop and is fully up for most of its frames", () => {
  const curve = scales(tokens.min_dur_f, false, false);
  assert.ok(curve.slice(0, tokens.pop_f).some((scale) => scale > 1.05), `no overshoot in ${curve}`);
  assert.ok(curve.filter((scale) => Math.abs(scale - 1) < 1e-9).length >= tokens.min_dur_f - tokens.pop_f - tokens.out_f);
});

test("a replacing bubble swaps in within two frames and overshoots", () => {
  const curve = scales(tokens.min_dur_f, true, false);
  assert.ok(tokens.out_f <= 2);
  assert.ok(curve[0] >= 0.85 && curve.slice(0, 2).some((scale) => scale > 1), `${curve}`);
  assert.equal(curve[2], 1);
});

test("a replaced bubble holds to its last frame", () => {
  assert.ok(scales(tokens.min_dur_f, false, true).slice(tokens.pop_f).every((scale) => scale === 1));
});
