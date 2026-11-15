import assert from "node:assert/strict";
import { test } from "node:test";
import { checkCues, snapPagesToCuts } from "./cues.ts";
import type { Cue } from "./types.ts";

const cue = (id: string, at: number, until: number): Cue => ({ id, kind: "loop", anchor: "A", at, until });

test("checkCues passes notes one after another with no cut inside", () => {
  assert.deepEqual(checkCues([cue("a", 1, 2), cue("b", 2.2, 3)], [5], 0.2), []);
});

test("checkCues finds two notes on screen together, counting the fade", () => {
  assert.match(checkCues([cue("a", 1, 2), cue("b", 2.1, 3)], [], 0.2).join(), /notes a and b are on screen together/);
});

test("checkCues finds a note across a cut and a duplicate id", () => {
  const p = checkCues([cue("a", 1, 2), cue("a", 4, 5)], [2.1], 0.2);
  assert.ok(p.some((s) => /note a is on across the cut at 2.100/.test(s)));
  assert.ok(p.some((s) => /used twice/.test(s)));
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
