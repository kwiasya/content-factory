import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

const style = JSON.parse(readFileSync(new URL("../../../formats/roblox-family/style.json", import.meta.url), "utf8"));
const full = style.layout_full;
const safe = style.safe_zone;
type Box = { x: number; y: number; w: number; h: number };
const inside = (inner: Box, outer: Box) =>
  inner.x >= outer.x && inner.y >= outer.y && inner.x + inner.w <= outer.x + outer.w && inner.y + inner.h <= outer.y + outer.h;

test("keeps the letterbox layout the long reads", () => {
  assert.deepEqual(style.layout.picture, { x: 0, y: 315, w: 1080, h: 1290 });
  assert.equal(style.layout.background, "#000000");
});

test("the full title box sits inside the Shorts text-safe box", () => {
  const textBox = { x: safe.text_box.x0, y: safe.text_box.y0, w: safe.text_box.x1 - safe.text_box.x0, h: safe.text_box.y1 - safe.text_box.y0 };
  assert.deepEqual(textBox, { x: 162, y: 288, w: 756, h: 960 });
  assert.ok(inside(full.title_box, textBox));
  assert.ok(full.title_box.y >= safe.top);
});

test("two title rows at full size fit the title box height", () => {
  const { size, max_rows: rows, line_height: lineHeight } = style.title_full;
  assert.equal(rows, 2);
  assert.ok(rows * size * lineHeight <= full.title_box.h);
});

test("the frame window lies inside the full picture", () => {
  assert.ok(inside(full.frame_window, full.picture));
  assert.deepEqual(full.picture, { x: 0, y: 0, w: style.canvas.width, h: style.canvas.height });
});

test("the full watermark slot is inside the text-safe box and clear of the right rail", () => {
  const { x, y } = style.watermark.full_center;
  assert.ok(x >= safe.text_box.x0 && x <= safe.text_box.x1 && y >= safe.text_box.y0 && y <= safe.text_box.y1);
  assert.ok(y < safe.right_rail.from_y || x <= style.canvas.width - safe.right_rail.width);
  assert.equal(style.watermark.text, null);
});
