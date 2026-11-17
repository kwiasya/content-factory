import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { sectionRate } from "./rate.ts";

const S = JSON.parse(readFileSync(new URL("../../../formats/game-mechanics-short/style.json", import.meta.url), "utf8")).long_16x9.section;

test("section rate: the style's constant rate by default", () => {
  assert.deepEqual(sectionRate(S), { video_bitrate: S.video_bitrate, minrate: S.minrate, maxrate: S.maxrate, bufsize: S.bufsize });
  assert.deepEqual(sectionRate(S, ""), sectionRate(S));
});

test("section rate: a draft override is constant with a 2x buffer", () => {
  assert.deepEqual(sectionRate(S, "16M"), { video_bitrate: "16000k", minrate: "16000k", maxrate: "16000k", bufsize: "32000k" });
  assert.deepEqual(sectionRate(S, "16"), sectionRate(S, "16M"));
  assert.deepEqual(sectionRate(S, "12.5M"), { video_bitrate: "12500k", minrate: "12500k", maxrate: "12500k", bufsize: "25000k" });
  assert.deepEqual(sectionRate(S, "8000k"), { video_bitrate: "8000k", minrate: "8000k", maxrate: "8000k", bufsize: "16000k" });
});

test("section rate: nonsense is refused", () => {
  for (const bad of ["fast", "16 Mbps", "-4M", "0.5M", "500M"]) assert.throws(() => sectionRate(S, bad), /--bitrate/);
});
