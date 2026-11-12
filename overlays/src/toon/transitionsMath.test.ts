import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { blendSpan, transitionSpan } from "./transitionsMath.ts";

const t = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/demo/timeline.json", import.meta.url), "utf8"));

test("an ink wipe shows the from-shot until the cut and the to-shot after it", () => {
  const span = transitionSpan(t.transitions[0], t.shots);
  assert.deepEqual(
    span.map((s) => [s.shot, s.f]),
    [["s02", 75], ["s02", 76], ["s02", 77], ["s03", 0], ["s03", 1], ["s03", 2]],
  );
});

test("the ink covers the whole frame on both sides of the cut", () => {
  const span = transitionSpan(t.transitions[0], t.shots);
  const cover = span.map((s) => Math.round(s.cover * 3));
  assert.deepEqual(cover, [1, 2, 3, 3, 2, 1]);
  assert.deepEqual(span.map((s) => s.side), ["from", "from", "from", "to", "to", "to"]);
});

test("the source frames mirror the timeline's from_f and to_f", () => {
  const tr = t.transitions[0];
  const span = transitionSpan(tr, t.shots);
  const s02 = t.shots[1];
  const s03 = t.shots[2];
  assert.equal(span[0].f + s02.record_f, tr.from_f[0]);
  assert.equal(span[span.length - 1].f + s03.record_f + 1, tr.to_f[1]);
});

test("the panel slide and the dither split from and to frames as the ink wipe does, and draw both pictures throughout", () => {
  const tr = t.transitions[0];
  const span = transitionSpan(tr, t.shots);
  const blend = blendSpan(tr, t.shots);
  assert.deepEqual(blend.map((b) => b.side), span.map((s) => s.side));
  assert.deepEqual(blend.map((b) => (b.side === "from" ? [b.from.shot, b.from.f] : [b.to.shot, b.to.f])), span.map((s) => [s.shot, s.f]));
  assert.deepEqual(blend.map((b) => [b.from.f, b.to.f]), [[75, -3], [76, -2], [77, -1], [78, 0], [79, 1], [80, 2]]);
  assert.deepEqual(blend.map((b) => Math.round(b.p * 7)), [1, 2, 3, 4, 5, 6]);
});
