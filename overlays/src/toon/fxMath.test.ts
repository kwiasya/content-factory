import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { burstCenter, burstGeometry, ditherRadius, flashAlpha, flashInk, panelOffsets, whipStreaks } from "./fxMath.ts";
import { contractTimeline } from "./fixtures/contract.ts";

const dp = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8")).deadprint;
const close = (a: number, b: number, eps = 1e-9) => assert.ok(Math.abs(a - b) < eps, `${a} != ${b}`);

test("the burst has burst.rays wedges, each half a period wide, round the full circle", () => {
  const g = burstGeometry(dp.burst, { width: 1080, height: 1920 });
  assert.equal(g.rays.length, 22);
  close(g.rays[0][0], 0);
  close(g.rays[0][1], Math.PI / 22);
  close(g.rays[11][0], Math.PI);
});

test("the burst rings are the A1 rings in a 1080 short side, so 9:16 and 16:9 frame them alike", () => {
  const portrait = burstGeometry(dp.burst, { width: 1080, height: 1920 });
  assert.deepEqual(
    portrait.rings.map((r) => [Math.round(r.r0), Math.round(r.r1), r.dot]),
    [[324, 518, 3], [518, 756, 5.4], [756, 2376, 8]],
  );
  const landscape = burstGeometry(dp.burst, { width: 1920, height: 1080 });
  assert.deepEqual(landscape.rings, portrait.rings);
  const big = burstGeometry(dp.burst, { width: 3840, height: 2160 });
  close(big.rings[0].r0, 2 * portrait.rings[0].r0);
  assert.ok(portrait.reach >= Math.hypot(1080, 1920));
});

test("the dither dot radius is 0 at progress 0 and covers its square cell at 1", () => {
  assert.equal(ditherRadius(0, 7), 0);
  close(ditherRadius(1, 7), 7 / Math.SQRT2);
  close(ditherRadius(0.5, 10), 2.5 * Math.SQRT2);
  assert.equal(ditherRadius(-1, 7), 0);
  close(ditherRadius(2, 7), 7 / Math.SQRT2);
});

test("the panel slide moves the from-panel 0 to -(W + gutter) and the to-panel W + gutter to 0, eased in-out", () => {
  assert.deepEqual(panelOffsets(0, 1080, 16), { from: 0, to: 1096 });
  assert.deepEqual(panelOffsets(1, 1080, 16), { from: -1096, to: 0 });
  const mid = panelOffsets(0.5, 1080, 16);
  close(mid.from, -548);
  close(mid.to, 548);
  const early = panelOffsets(0.25, 1080, 16);
  close(early.from, -1096 * 0.0625);
  close(early.to - early.from, 1096);
});

test("the spot flash is solid ink before the cut and the incoming picture under flash.multiply ink after it", () => {
  assert.equal(flashAlpha("from", dp.flash), 1);
  assert.equal(flashAlpha("to", dp.flash), 0.5);
  assert.equal(flashAlpha("to", { multiply: 0.3 }), 0.3);
});

test("a spot flash takes its compiled ink and throws on a null one", () => {
  assert.equal(flashInk({ id: "t-s04", ink: "#2F5BFF" }), "#2F5BFF");
  assert.throws(() => flashInk({ id: "t-s04", ink: null }), /^Error: transition t-s04: spot_flash needs an ink$/);
});

test("the burst centres on the first actor's face box, seen through the stage plane", () => {
  const t = contractTimeline();
  const s03 = t.shots[2];
  const size = { width: 1080, height: 1920 };
  assert.deepEqual(burstCenter(s03, t.rigs, { x: 1600, y: 1500, zoom: 2 }, size, 0, dp), [360, 1148]);
});

test("a burst with no actor centres on the camera centre", () => {
  const t = contractTimeline();
  const s03 = { ...t.shots[2], actors: [] };
  assert.deepEqual(burstCenter(s03, t.rigs, { x: 1600, y: 1500, zoom: 2 }, { width: 1080, height: 1920 }, 0, dp), [540, 960]);
});

test("whip streaks appear only while the camera moves, whip.streaks of them, as long as the frame's screen travel", () => {
  const size = { width: 1920, height: 1080 };
  const still = { x: 100, y: 0, zoom: 1.5 };
  assert.deepEqual(whipStreaks(still, still, size, dp.whip, "s04|5"), []);
  const moved = { x: 300, y: 0, zoom: 1.5 };
  const lines = whipStreaks(still, moved, size, dp.whip, "s04|5");
  assert.equal(lines.length, 14);
  for (const l of lines) {
    close(l.len, 300);
    assert.ok(l.y >= 0 && l.y <= 1080 && l.x >= -300 && l.x <= 1920 && l.h > 0);
  }
  assert.deepEqual(whipStreaks(still, moved, size, dp.whip, "s04|5"), lines);
  assert.notDeepEqual(whipStreaks(still, moved, size, dp.whip, "s04|6"), lines);
});

test("whip streaks are whip.streak_h_px high", () => {
  const size = { width: 1920, height: 1080 };
  const still = { x: 100, y: 0, zoom: 1 };
  const moved = { x: 300, y: 0, zoom: 1 };
  for (const l of whipStreaks(still, moved, size, dp.whip, "s04|5")) assert.ok(l.h >= 3 && l.h <= 7);
  const flat = whipStreaks(still, moved, size, { ...dp.whip, streak_h_px: [5, 5] }, "s04|5");
  assert.deepEqual([...new Set(flat.map((l) => l.h))], [5]);
});
