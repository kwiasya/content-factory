import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { insertBoxes, phoneFit, phoneFrame, PHONE } from "./layout.ts";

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
