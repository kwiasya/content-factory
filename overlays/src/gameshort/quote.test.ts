import assert from "node:assert/strict";
import { test } from "node:test";
import { quoteCards, quoteTops } from "./quote.ts";

const a = { from: 3, to: 6, line: "q1", name: { en: "A" } };
const b = { from: 20, to: 24, line: "q2", name: { en: "B" }, photo: "gs-media/x/b.jpg" };

test("quote and quotes add up in time order", () => {
  assert.deepEqual(quoteCards({ quote: b, quotes: [a] }).map((q) => q.line), ["q1", "q2"]);
  assert.deepEqual(quoteCards({ quote: a, quotes: null }), [a]);
  assert.deepEqual(quoteCards({}), []);
});

test("two cards may not quote one line or overlap", () => {
  assert.throws(() => quoteCards({ quotes: [a, { ...b, line: "q1" }] }), /two quote cards quote line q1/);
  assert.throws(() => quoteCards({ quotes: [a, { ...b, from: 5 }] }), /overlap in time/);
});

test("a photo pushes the words down by its size and gap", () => {
  const Q = { top_y: 330, photo_size: 340, photo_gap_px: 36 };
  assert.deepEqual(quoteTops(b.photo, Q), { photo: 330, words: 706 });
  assert.deepEqual(quoteTops(undefined, Q), { photo: null, words: 330 });
  assert.deepEqual(quoteTops(null, Q), { photo: null, words: 330 });
});
