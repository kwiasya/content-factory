import { test } from "node:test";
import assert from "node:assert/strict";
import { mergeEntries } from "./renderIndex.ts";
import type { RenderIndexEntry } from "./timeline.ts";

const entry = (id: string, hash: string, status: "rendered" | "cached" = "rendered"): RenderIndexEntry => ({
  id, kind: "picture", aspect: id.endsWith("16x9") ? "16x9" : "9x16", shot: id.split(".")[0],
  file: `/clips/${id}-${hash}.mov`, frames: 75, width: 1080, height: 1920, codec: "prores_4444", alpha: false, hash, status,
});

const current = new Map([
  ["s01.picture.9x16", "aaaa"],
  ["s01.picture.16x9", "bbbb"],
  ["s02.picture.16x9", "cccc"],
]);
const always = () => true;

test("a partial run keeps the other aspect's entries, marked cached", () => {
  const merged = mergeEntries([entry("s01.picture.16x9", "bbbb")], [entry("s01.picture.9x16", "aaaa")], current, always);
  assert.deepEqual(merged.map((e) => [e.id, e.status]), [["s01.picture.16x9", "cached"], ["s01.picture.9x16", "rendered"]]);
});

test("a fresh entry replaces the old one with the same id", () => {
  const merged = mergeEntries([entry("s01.picture.9x16", "old0")], [entry("s01.picture.9x16", "aaaa")], current, always);
  assert.deepEqual(merged.map((e) => e.hash), ["aaaa"]);
});

test("entries for ids no longer in the timeline are dropped", () => {
  const merged = mergeEntries([entry("s09.picture.9x16", "dddd"), entry("s02.picture.16x9", "cccc")], [], current, always);
  assert.deepEqual(merged.map((e) => e.id), ["s02.picture.16x9"]);
});

test("kept entries whose hash is stale or whose file is gone are dropped", () => {
  const exists = (f: string) => !f.includes("s02");
  const merged = mergeEntries([entry("s01.picture.16x9", "zzzz"), entry("s02.picture.16x9", "cccc")], [], current, exists);
  assert.deepEqual(merged, []);
});
