import assert from "node:assert/strict";
import { test } from "node:test";
import { povCardLayers, povCardStrength } from "./card.mjs";

test("a pov card holds its dim and blur, then fades them out over its last frames", () => {
  assert.equal(povCardStrength(0, 40, 5), 1);
  assert.equal(povCardStrength(34, 40, 5), 1);
  assert.ok(povCardStrength(35, 40, 5) < 1 && povCardStrength(35, 40, 5) > povCardStrength(37, 40, 5));
  assert.ok(povCardStrength(39, 40, 5) > 0 && povCardStrength(39, 40, 5) < 0.25);
});

test("a pov card's text fades out with its dim and blur instead of dropping off on the cut", () => {
  const token = { still_dim: 0.4, still_blur_px: 3 };
  assert.deepEqual(povCardLayers(10, 40, token), { dim: 0.4, blur: 3, text: 1 });
  const last = povCardLayers(39, 40, token);
  assert.ok(last.text > 0 && last.text < 0.25);
  assert.ok(povCardLayers(36, 40, token).text > last.text);
  assert.ok(last.dim < 0.1 && last.blur < 0.75);
});
