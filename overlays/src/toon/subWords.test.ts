import { test } from "node:test";
import assert from "node:assert/strict";
import { visiblePrefix } from "./subWords.ts";

const words = [
  { w: "ONE", at_f: 0, end_f: 4 },
  { w: "TWO", at_f: 4, end_f: 10 },
  { w: "THREE.", at_f: 10, end_f: 30 },
];

test("the visible prefix is the words that have started, and the last of them is the key", () => {
  assert.equal(visiblePrefix(words, -1), null);
  assert.equal(visiblePrefix([], 4), null);
  assert.deepEqual(visiblePrefix(words, 0), { words: ["ONE"], key: 0 });
  assert.deepEqual(visiblePrefix(words, 3), { words: ["ONE"], key: 0 });
  assert.deepEqual(visiblePrefix(words, 4), { words: ["ONE", "TWO"], key: 1 });
  assert.deepEqual(visiblePrefix(words, 9), { words: ["ONE", "TWO"], key: 1 });
  const all = visiblePrefix(words, 10);
  assert.deepEqual(all, { words: ["ONE", "TWO", "THREE."], key: 2 });
  assert.equal(all && all.words[all.key], "THREE.");
  assert.deepEqual(visiblePrefix(words, 29), all);
  assert.deepEqual(visiblePrefix([{ w: "ONE", at_f: 8 }, { w: "TWO", at_f: 2 }], 3), { words: ["TWO"], key: 0 });
});
