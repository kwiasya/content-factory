import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { bubblePlace, burnedTitle, insertBoxes, phoneFit, phoneFrame, PHONE } from "./layout.ts";

const style = JSON.parse(readFileSync(new URL("../../../formats/roblox-family/style.json", import.meta.url), "utf8"));

test("letterbox draws inserts over the old 1080x1290 picture window", () => {
  assert.deepEqual(insertBoxes(style, "letterbox"), {
    area: { x: 0, y: 315, w: 1080, h: 1290 },
    content: { x: 0, y: 315, w: 1080, h: 1290 },
  });
});

test("full covers the whole canvas and centres insert content on the frame window", () => {
  assert.deepEqual(insertBoxes(style, "full"), {
    area: { x: 0, y: 0, w: 1080, h: 1920 },
    content: { x: 0, y: 480, w: 1080, h: 1290 },
  });
});

test("the phone keeps its size when it clears the title box by the gap", () => {
  assert.deepEqual(phoneFit({ x: 0, y: 480, w: 1080, h: 1290 }, 476, 16, 0.9), { scale: 1, top: 540 });
});

test("the phone shrinks when its top would come within the gap of the title box", () => {
  const fit = phoneFit({ x: 0, y: 300, w: 1080, h: 1290 }, 476, 16, 0.9);
  assert.equal(fit.scale, 0.9);
  assert.equal(fit.top, 945 - 0.9 * PHONE.h / 2);
});

test("the phone keeps its letterbox and long markup and only stops shrinking inside a full-layout box", () => {
  assert.deepEqual(phoneFrame(undefined, undefined), {});
  assert.deepEqual(phoneFrame(undefined, 1), {});
  assert.deepEqual(phoneFrame({ x: 0, y: 480, w: 1080, h: 1290 }, 1), { flexShrink: 0 });
  assert.deepEqual(phoneFrame({ x: 0, y: 480, w: 1080, h: 1290 }, 0.9), { flexShrink: 0, scale: "0.9" });
});

const world = JSON.parse(readFileSync(new URL("../../../formats/roblox-world/style.json", import.meta.url), "utf8"));
const bubble = world.bubble;

test("a bubble over a still head sits right of its centre, the tail's length above the head", () => {
  const head: [number, number, number, number] = [300, 600, 420, 740];
  const [first, last] = bubblePlace([head, head, head], 2, bubble).filter((_, i) => i !== 1);
  assert.deepEqual(first, { x0: 360, y0: 434, x1: 612, y1: 574, side: "right", tip: [360, 600] });
  assert.deepEqual(last, first);
});

test("a head near the right edge pops its bubble on the left and keeps that side as it walks left", () => {
  const right: [number, number, number, number] = [760, 600, 880, 740];
  const left: [number, number, number, number] = [200, 600, 320, 740];
  const frames = bubblePlace([right, ...Array(bubble.smooth_f).fill(left)], 1, bubble);
  assert.equal(frames[0].side, "left");
  assert.deepEqual(frames[0], { x0: 820 - 140, y0: 434, x1: 820, y1: 574, side: "left", tip: [820, 600] });
  assert.ok(frames.every((f) => f.side === "left"));
});

test("frames without a head hold the nearest box: the first seen before it appears, the last after it goes", () => {
  const head: [number, number, number, number] = [300, 600, 420, 740];
  const frames = bubblePlace([null, head, null, null], 1, bubble);
  assert.deepEqual(frames.map((f) => [f.x0, f.y0, f.side]), Array(4).fill([360, 434, "right"]));
});

test("a bubble needs a head on at least one frame", () => {
  assert.throws(() => bubblePlace([null, null], 1, bubble), /no head/);
});

test("a moving head pulls its bubble along the mean of its last smooth_f frames", () => {
  const still: [number, number, number, number] = [300, 600, 420, 740];
  const moved: [number, number, number, number] = [400, 640, 520, 780];
  const frames = bubblePlace([still, ...Array(6).fill(moved)], 1, bubble);
  assert.equal(bubble.smooth_f, 5);
  assert.deepEqual(frames.map((f) => f.tip), [[360, 600], [410, 620], [1280 / 3, 1880 / 3], [435, 630], [440, 632], [460, 640], [460, 640]]);
  assert.deepEqual([frames[3].x0, frames[3].y1], [435, 604]);
});

test("a bubble stays inside bubble.box while its tail still points at the head", () => {
  const high: [number, number, number, number] = [940, 300, 1060, 440];
  const [frame] = bubblePlace([high], 3, bubble);
  assert.deepEqual(frame, { x0: 950 - 364, y0: 288, x1: 950, y1: 428, side: "left", tip: [1000, 300] });
});

test("roblox-world and a null title burn no title; old roblox-family props keep theirs", () => {
  assert.equal(burnedTitle({ title: "POV: t" }), "POV: t");
  assert.equal(burnedTitle({ format: "roblox-family", title: "POV: t" }), "POV: t");
  assert.equal(burnedTitle({ format: "roblox-family", title: null }), null);
  assert.equal(burnedTitle({ format: "roblox-world", title: "POV: t" }), null);
});
