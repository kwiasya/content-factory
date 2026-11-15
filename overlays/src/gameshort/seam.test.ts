import assert from "node:assert/strict";
import { test } from "node:test";
import { boomParts, checkLoop, endLen, seamAt, startLen } from "./seam.ts";

const t = {
  seam_frame: 26, start_until_frame: 103, plate_rise: [23, 26], plate_fall: [26, 30],
  voice_clear_before_s: 0.3, voice_clear_after_s: 0.5, last_word_before_end_s: 1.2, title_readable_by_s: 1.2,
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
