import assert from "node:assert/strict";
import { test } from "node:test";
import { frameEnvelope, photoBox, quoteCards, quoteTops, waveLine } from "./quote.ts";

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

test("a photo pushes the words down by its height and gap", () => {
  const Q = { top_y: 330, photo_size: 340, photo_gap_px: 36, max_w: 696 };
  assert.deepEqual(quoteTops(340, Q), { photo: 330, words: 706 });
  assert.deepEqual(quoteTops(308, Q), { photo: 330, words: 674 });
  assert.deepEqual(quoteTops(null, Q), { photo: null, words: 330 });
});

test("the photo box keeps a known image's aspect inside max_w × photo_size, else a square", () => {
  const Q = { top_y: 330, photo_size: 340, photo_gap_px: 36, max_w: 696 };
  assert.deepEqual(photoBox(null, Q), { w: 340, h: 340 });
  assert.deepEqual(photoBox([438, 194], Q), { w: 696, h: 308 });
  assert.deepEqual(photoBox([240, 280], Q), { w: 291, h: 340 });
});

test("frameEnvelope is the per-frame loudness, normalised to the loudest frame", () => {
  const s = [...Array(4).fill(0), ...Array(4).fill(0.5), ...Array(4).fill(-0.25), 0.9];
  assert.deepEqual(frameEnvelope(s, 4, 1), [0, 1, 0.5]);
});

test("waveLine scrolls the last frames' loudness as a zigzag across the box, flat before the line", () => {
  const W = { wave_h: 200, wave_window_f: 2, wave_pts_per_f: 2 };
  const env = [1, 0.5, 0];
  const at2 = waveLine(env, 2, 400, 200, W);
  assert.equal(at2.length, 5);
  assert.deepEqual(at2.map((p) => p.x), [0, 100, 200, 300, 400]);
  // frames 0, 0, 1, 1, 2: full, full, half, half, floor; alternating sides of y = 100
  assert.deepEqual(at2.map((p) => p.y), [200, 0, 150, 50, 103]);
  assert.ok(waveLine(env, -1, 400, 200, W).every((p) => Math.abs(p.y - 100) === 3));
});
