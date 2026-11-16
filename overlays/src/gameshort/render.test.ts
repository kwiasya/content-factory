import assert from "node:assert/strict";
import test from "node:test";
import { chunks, levelFor, rateArgs, scaleArgs } from "./render.ts";

test("scaleArgs passes a whole factor 2–4 to Remotion and nothing for 1 or no flag", () => {
  assert.deepEqual(scaleArgs(undefined), []);
  assert.deepEqual(scaleArgs("1"), []);
  assert.deepEqual(scaleArgs("2"), ["--scale=2"]);
  assert.throws(() => scaleArgs("1.5"), /--scale/);
  assert.throws(() => scaleArgs("8"), /--scale/);
});

test("rateArgs is a CRF by default and a capped average bitrate with --upload-bitrate", () => {
  assert.deepEqual(rateArgs({}), ["-crf", "12"]);
  assert.deepEqual(rateArgs({ crf: "18" }), ["-crf", "18"]);
  assert.deepEqual(rateArgs({ crf: "18", bitrate: "40" }), ["-b:v", "40M", "-maxrate", "50M", "-bufsize", "80M"]);
  assert.throws(() => rateArgs({ bitrate: "fast" }), /--upload-bitrate/);
});

test("levelFor picks 5.1 for a 4K vertical frame and 4.2 for 1080", () => {
  assert.equal(levelFor(2160, 3840), "5.1");
  assert.equal(levelFor(1080, 1920), "4.2");
});

test("chunks covers every frame once in ranges of at most n", () => {
  assert.deepEqual(chunks(10, 4), [[0, 3], [4, 7], [8, 9]]);
  assert.deepEqual(chunks(4, 4), [[0, 3]]);
  assert.throws(() => chunks(4, 0), /chunk/);
});
