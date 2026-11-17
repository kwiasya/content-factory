import assert from "node:assert/strict";
import { test } from "node:test";
import { boomParts, boxCoverage, checkLoop, endLen, loopFor, seamAt, startLen, type CoverageMap } from "./seam.ts";

const t = {
  seam_frame: 26, start_until_frame: 103, plate_rise: [23, 26], plate_fall: [26, 30],
  voice_clear_before_s: 0.3, voice_clear_after_s: 0.5, last_word_before_explosion_s: 0, title_readable_by_s: 1.2, title_cover_max: 0.01,
};

test("frame 0 and the last frame both show source frame 26 under a full plate", () => {
  const dur = 360;
  assert.deepEqual(seamAt(0, dur, t), { src: 26, plate: 1 });
  assert.deepEqual(seamAt(dur - 1, dur, t), { src: 26, plate: 1 });
  assert.equal(startLen(t), 78);
  assert.equal(endLen(t), 27);
  assert.equal(seamAt(4, dur, t).plate, 0);
  assert.equal(seamAt(dur - 27 + 23, dur, t).plate, 0);
  assert.deepEqual(seamAt(100, dur, t), { src: null, plate: 0 });
});

test("boom halves meet at the seam on a whole millisecond", () => {
  for (const dur of [360, 361, 362, 2700]) {
    const b = boomParts(dur, 26, 2);
    assert.equal(b.attack.from % 3, 0);
    // source frame 0 (file frame pad) lands at dur - 26, the attack ends at the last frame
    assert.equal(b.attack.from - b.attack.trimBefore + 2, dur - 26);
    assert.equal(b.attack.from + b.attack.durationInFrames, dur);
    assert.equal(b.attack.trimAfter - b.attack.trimBefore, b.attack.durationInFrames);
    assert.equal(b.tail.trimBefore, b.attack.trimAfter);
  }
  assert.throws(() => boomParts(361, 26, 1), /silent frames/);
});

test("loop rules", () => {
  const ok = checkLoop({ fps: 30, dur: 360, words: [{ s: 1, e: 2, line: "a" }], textOff: [{ what: "q", t: 11 }], titleIn: 0.9 }, t);
  assert.deepEqual(ok, []);
  const bad = checkLoop({ fps: 30, dur: 360, words: [{ s: 0.2, e: 11.5, line: "a" }], textOff: [{ what: "q", t: 11.2 }], titleIn: 1.5 }, t);
  assert.equal(bad.length, 4);
});

test("the hook title area must be clear of the explosion from 1.2 s", () => {
  // 2×2 grid over a 100×200 canvas; source frames 0..103, debris only in the top-left cell.
  const frames = Array.from({ length: 104 }, (_, f) => Uint8Array.from(f < 66 ? [255, 0, 0, 0] : [0, 0, 0, 0]));
  const m: CoverageMap = { grid: [2, 2], canvas: [100, 200], frames };
  assert.equal(boxCoverage(m, 30, { x0: 0, y0: 0, x1: 50, y1: 100 }), 1);
  assert.equal(boxCoverage(m, 30, { x0: 0, y0: 0, x1: 100, y1: 100 }), 0.5);
  const base = { fps: 30, dur: 360, words: [], textOff: [], titleIn: 1.0 };
  const top = { box: { x0: 0, y0: 0, x1: 100, y1: 100 }, outAt: 2 };
  const low = { box: { x0: 0, y0: 100, x1: 100, y1: 200 }, outAt: 2 };
  // output frame 36 shows source 62 (< 66): the top box is still half covered
  assert.match(checkLoop({ ...base, title: top, coverage: m }, t).join(), /covered by the explosion at frame 36/);
  assert.deepEqual(checkLoop({ ...base, title: low, coverage: m }, t), []);
  assert.match(checkLoop({ ...base, title: low, coverage: null }, t).join(), /no explosion coverage map/);
});

test("the last word may end right up to the end explosion's start, not after it", () => {
  // dur 360: the end explosion starts at frame 333 = 11.1 s
  const at = (e: number) => checkLoop({ fps: 30, dur: 360, words: [{ s: 1, e, line: "a" }], textOff: [], titleIn: null }, t);
  assert.deepEqual(at(11.1), []);
  assert.match(at(11.15).join(), /before the end explosion starts \(11.100 s\)/);
});

test("text above the explosion waits until the opening smoke plate is gone", () => {
  // plate_fall ends at source 30 = output frame 4 = 0.133 s
  const at = (on: number) => checkLoop({ fps: 30, dur: 360, words: [], textOff: [], titleIn: null, firstTextOn: on }, t);
  assert.deepEqual(at(0.134), []);
  assert.match(at(0.1).join(), /seam frame must be fully covered/);
});

test("a clip's own loop numbers replace style.json's, the rest stays", () => {
  const d = loopFor(t, { seam_frame: 24, start_until_frame: 79, plate: false });
  assert.equal(d.voice_clear_after_s, 0.5);
  assert.equal(startLen(d, d.seam_frame), 56);
  assert.equal(endLen(d, d.seam_frame), 25);
  // no flat plate on either side of the seam: the clip covers the frame by itself
  for (const f of [0, 10, 55]) assert.equal(seamAt(f, 2818, d, 24).plate, 0);
  for (const f of [2793, 2810, 2817]) assert.equal(seamAt(f, 2818, d, 24).plate, 0);
  assert.equal(seamAt(0, 2818, loopFor(t, { seam_frame: 24, start_until_frame: 79 }), 24).plate, 1);
  assert.deepEqual(checkLoop({ fps: 30, dur: 2818, words: [], textOff: [], titleIn: null, firstTextOn: 0.1 }, d, 24), []);
  assert.deepEqual(loopFor(t, null), t);
  assert.deepEqual(loopFor(t, { seam_frame: undefined }), t);
  assert.throws(() => loopFor(t, { start_until_frame: 20 }), /not after seam_frame/);
});

test("start_from_frame shows the seam frame once, at the end", () => {
  const d = loopFor(t, { seam_frame: 24, start_until_frame: 79, start_from_frame: 25, plate: false });
  assert.equal(seamAt(2849, 2850, d).src, 24);
  assert.equal(seamAt(0, 2850, d).src, 25);
  assert.equal(startLen(d), 55);
  assert.equal(seamAt(54, 2850, d).src, 79);
  assert.equal(seamAt(55, 2850, d).src, null);
});
