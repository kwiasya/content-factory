import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { URL } from "node:url";
import { POV_SLIDE_F, povBarTop, povCardStrength } from "./card.mjs";

const style = JSON.parse(readFileSync(new URL("../../../formats/roblox-family-long/style.json", import.meta.url), "utf8"));

test("a pov card slides in over its first frames, holds, then slides out over its last frames", () => {
  assert.ok(povCardStrength(0, 40, 5) > 0 && povCardStrength(0, 40, 5) < 0.25);
  assert.ok(povCardStrength(0, 40, 5) < povCardStrength(2, 40, 5));
  assert.equal(povCardStrength(5, 40, 5), 1);
  assert.equal(povCardStrength(34, 40, 5), 1);
  assert.ok(povCardStrength(35, 40, 5) < 1 && povCardStrength(35, 40, 5) > povCardStrength(37, 40, 5));
  assert.ok(povCardStrength(39, 40, 5) > 0 && povCardStrength(39, 40, 5) < 0.25);
});

test("the pov bar sits at the top of the frame while the card holds and rides above it at the ends", () => {
  const h = style.pov_card.bar.h;
  assert.equal(povBarTop(POV_SLIDE_F, 40, h), 0);
  assert.equal(povBarTop(20, 40, h), 0);
  for (const offset of [0, 39]) {
    const top = povBarTop(offset, 40, h);
    assert.ok(top < 0 && top > -h, `offset ${offset}: ${top}`);
  }
  assert.ok(povBarTop(0, 40, h) < povBarTop(2, 40, h));
  assert.ok(povBarTop(39, 40, h) < povBarTop(37, 40, h));
});

test("the pov bar is the short's title band look, tall enough for two rows of its text", () => {
  const { pov_card: pov, canvas } = style;
  assert.equal(pov.bar.fill, "#000000");
  assert.deepEqual([pov.font, pov.fill, pov.outline, pov.max_rows], ["title", "#FFFFFF", "#000000", 2]);
  assert.ok(pov.max_rows * pov.size * pov.line_height + 2 * pov.outline_px <= pov.bar.h);
  assert.ok(pov.size_min <= pov.size && pov.max_w < canvas.width);
  assert.equal(pov.center_y, pov.bar.h / 2);
  assert.ok(pov.bar.h <= canvas.height / 5);
});
