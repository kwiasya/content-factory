import assert from "node:assert/strict";
import { test } from "node:test";
import { povCardStrength } from "./card.mjs";

test("a pov card holds its dim and blur, then fades them out over its last frames", () => {
  assert.equal(povCardStrength(0, 40, 5), 1);
  assert.equal(povCardStrength(34, 40, 5), 1);
  assert.ok(povCardStrength(35, 40, 5) < 1 && povCardStrength(35, 40, 5) > povCardStrength(37, 40, 5));
  assert.ok(povCardStrength(39, 40, 5) > 0 && povCardStrength(39, 40, 5) < 0.25);
});
