import { test } from "node:test";
import assert from "node:assert/strict";
import { hashSeed, rand, rng } from "./seed.ts";

test("the seeds give the values the engine had before the shared module, so no frame or hash moves", () => {
  assert.deepEqual([hashSeed("s01"), hashSeed("s05|dog|1")], [2359500805, 1631542528]);
  const r = rng("s01|milo|0|idle");
  assert.deepEqual([r(), r(), r()], [0.7240977494511753, 0.390592411858961, 0.3364178796764463]);
  assert.deepEqual([rand("s01", 3, 0), rand("s07", 12, 1), rand("s02|9", 0, 2)], [0.7483729380182922, 0.9502638191916049, -0.1699921484105289]);
});
