import assert from "node:assert/strict";
import { test } from "node:test";
import { checkCues, checkLabelBoxes, clipPagesAt, labelAt, snapPagesToCuts } from "./cues.ts";
import type { Cue } from "./types.ts";

const cue = (id: string, at: number, until: number): Cue => ({ id, kind: "loop", anchor: "A", at, until });

test("checkCues lets labels share the screen in time; space is checkLabelBoxes' job", () => {
  assert.deepEqual(checkCues([cue("a", 1, 2), cue("b", 1.5, 3)], [5], 0.2), []);
});

test("checkCues finds a label across a cut (its fade included) and a duplicate id", () => {
  const p = checkCues([cue("a", 1, 2), cue("a", 4, 5)], [2.1], 0.2);
  assert.ok(p.some((s) => /label a is on across the cut at 2.100/.test(s)));
  assert.ok(p.some((s) => /used twice/.test(s)));
  assert.deepEqual(checkCues([cue("a", 1, 2)], [2.21], 0.2), []);
});

test("steps must lie inside the label's life, in order", () => {
  const c: Cue = { ...cue("p", 1, 5), label: { en: "1 in 3" }, steps: [{ at: 2, label: { en: "1 in 6" } }, { at: 3, label: { en: "1 in 3" } }] };
  assert.deepEqual(checkCues([c], [], 0.2), []);
  assert.equal(labelAt(c, 1.5)?.en, "1 in 3");
  assert.equal(labelAt(c, 2)?.en, "1 in 6");
  assert.equal(labelAt(c, 4.9)?.en, "1 in 3");
  assert.match(checkCues([{ ...c, steps: [{ at: 3, label: {} }, { at: 2, label: {} }] }], [], 0.2).join(), /step at 2 is not after 3/);
  assert.match(checkCues([{ ...c, steps: [{ at: 5, label: {} }] }], [], 0.2).join(), /step at 5/);
});

test("checkLabelBoxes: labels together are fine apart, reported when their boxes touch or cover a counter", () => {
  const a = cue("a", 0, 1);
  const b = cue("b", 0.5, 1);
  const apart = (c: Cue) => (c.id === "a" ? { x0: 0, y0: 0, x1: 100, y1: 50 } : { x0: 0, y0: 60, x1: 100, y1: 110 });
  assert.deepEqual(checkLabelBoxes([a, b], 30, 0.2, apart), []);
  const moving = (c: Cue, f: number) => (c.id === "a" ? { x0: 0, y0: 0, x1: 100, y1: 50 } : { x0: 0, y0: 70 - f, x1: 100, y1: 120 - f });
  assert.deepEqual(checkLabelBoxes([a, b], 30, 0.2, moving), ["labels a and b overlap on frame 21"]);
  const counter = { what: "counter", from_f: 10, to_f: 40, box: [50, 40, 400, 200] as [number, number, number, number] };
  assert.deepEqual(checkLabelBoxes([a], 30, 0.2, apart, [counter]), ["label a covers the counter on frame 10"]);
});

test("clipPagesAt ends a page's hold at the end explosion's start", () => {
  const p = clipPagesAt([{ start: 1, end: 2 }, { start: 3, end: 4.1 }], 3.9);
  assert.deepEqual(p, [{ start: 1, end: 2 }, { start: 3, end: 3.9 }]);
});

const page = (start: number, end: number, s: number, e: number) => ({ start, end, first: 0, last: 0, times: [{ s, e }] });

test("a page spoken before a cut that lingers just past it ends on the cut", () => {
  assert.deepEqual(snapPagesToCuts([page(1, 3.1, 1.2, 2.8)], [3], 0.25)[0], page(1, 3, 1.2, 2.8));
});

test("a page whose word comes after a cut but that appears just before it starts on the cut", () => {
  assert.deepEqual(snapPagesToCuts([page(2.85, 4, 3.0, 3.4)], [3], 0.25)[0], page(3, 4, 3.0, 3.4));
});

test("pages are never moved past a word or from far away", () => {
  const spoken = page(1, 3.1, 1.2, 3.05);
  const far = page(1, 3.4, 1.2, 2.8);
  const early = page(2.85, 4, 2.95, 3.4);
  assert.equal(snapPagesToCuts([spoken], [3], 0.25)[0], spoken);
  assert.equal(snapPagesToCuts([far], [3], 0.25)[0], far);
  assert.equal(snapPagesToCuts([early], [3], 0.25)[0], early);
});
