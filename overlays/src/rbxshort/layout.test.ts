import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import type { BubbleFrame } from "./layout.ts";
import { bubbleFollows, bubblePlace, bubblesPlace, burnedTitle, insertBoxes, phoneFit, phoneFrame, PHONE } from "./layout.ts";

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

const still = (x0: number, y0: number): [number, number, number, number] => [x0, y0, x0 + 120, y0 + 140];
const apart = (a: BubbleFrame, b: BubbleFrame) =>
  a.x1 + bubble.gap_px <= b.x0 || b.x1 + bubble.gap_px <= a.x0 || a.y1 + bubble.gap_px <= b.y0 || b.y1 + bubble.gap_px <= a.y0;

test("a later bubble that would hit an earlier one takes its other side when that side is clear", () => {
  const earlier = { at: 0, frames: 3, count: 1, head: [still(300, 600), still(300, 600), still(300, 600)] };
  const later = { at: 1, frames: 2, count: 1, head: [still(280, 620), still(280, 620)] };
  const [a, b] = bubblesPlace([later, earlier], bubble).reverse();
  assert.deepEqual(a, bubblePlace(earlier.head, 1, bubble));
  assert.deepEqual(b, Array(2).fill({ x0: 200, y0: 454, x1: 340, y1: 594, side: "left", tip: [340, 620] }));
});

test("when both sides hit, the later bubble moves away from the earlier one vertically and the earlier stays", () => {
  const earlier = { at: 0, frames: 2, count: 1, head: [still(300, 600), still(300, 600)] };
  const later = { at: 0, frames: 2, count: 1, head: [still(400, 620), still(400, 620)] };
  const [a, b] = bubblesPlace([earlier, later], bubble);
  assert.deepEqual(a, bubblePlace(earlier.head, 1, bubble));
  assert.deepEqual(b[0], { x0: 460, y0: 590, x1: 600, y1: 730, side: "right", tip: [460, 620] });
});

test("the fixture's two bubbles never overlap: the right-edge head's bubble moves up off the moving one", () => {
  const a = Array.from({ length: 20 }, (_, f) => [260 + 4 * f, 700, 420 + 4 * f, 880] as [number, number, number, number]);
  const b = Array(20).fill([800, 640, 960, 820]);
  const [first, second] = bubblesPlace([
    { at: 2, frames: 14, count: 2, head: [null, ...a.slice(3, 16)] },
    { at: 4, frames: 12, count: 3, head: b.slice(4, 16) },
  ], bubble);
  assert.deepEqual(first, bubblePlace([null, ...a.slice(3, 16)], 2, bubble));
  second.forEach((frame, i) => {
    assert.ok(apart(frame, first[i + 2]), `frame ${i + 4}`);
    assert.ok(frame.y0 >= bubble.box.y0 && frame.y1 <= bubble.box.y1);
  });
  assert.equal(second[6].y1, first[8].y0 - bubble.gap_px);
});

test("a bubble that replaces one on its role keeps its side and anchor and grows from there", () => {
  const right = (f: number): [number, number, number, number] => [760 + 10 * f, 600, 880 + 10 * f, 740];
  const one = { at: 0, frames: 2, count: 1, head: [right(0), right(1)] };
  const two = { at: 2, frames: 2, count: 2, head: [right(2), right(3)], follows: 0 };
  const [first, second] = bubblesPlace([one, two], bubble);
  assert.equal(first[0].side, "left");
  assert.deepEqual(second, bubblePlace([...one.head, ...two.head], 2, bubble, "left").slice(2));
  assert.deepEqual(second[0], { x0: 830 - 252, y0: 434, x1: 830, y1: 574, side: "left", tip: [830, 600] });
});

test("a replacing bubble that would hit another role's bubble on its side takes the clear side", () => {
  const other = { at: 0, frames: 4, count: 3, head: Array(4).fill(still(840, 640)) };
  const one = { at: 1, frames: 1, count: 1, head: [still(300, 700)] };
  const two = { at: 2, frames: 2, count: 3, head: [still(300, 700), still(300, 700)], follows: 1 };
  const [, first, second] = bubblesPlace([other, one, two], bubble);
  assert.equal(first[0].side, "right");
  assert.deepEqual(second[0], { x0: 130, y0: 534, x1: 494, y1: 674, side: "left", tip: [360, 700] });
});

test("a bubble replaces only the one on its role in its own shot that ends where it starts", () => {
  const b = (shot: string, role: string, at: number, frames: number) => ({ shot, role, at, frames });
  assert.deepEqual(bubbleFollows([
    b("s05", "cop", 10, 4), b("s05", "cop", 14, 12), b("s05", "driver", 26, 12),
    b("s06", "cop", 26, 12), b("s06", "driver", 38, 12),
  ]), [-1, 0, -1, -1, -1]);
});
