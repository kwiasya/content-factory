import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { primBox } from "./faceParts.ts";
import { handPrims } from "./hands.ts";

const dp = JSON.parse(fs.readFileSync(new URL("../../../../formats/cartoon/style.json", import.meta.url), "utf8")).deadprint;
const sets: string[] = dp.character.sets.hands;
const styles: ("round" | "block")[] = dp.character.hand_styles;

test("every hand set has a round and a block drawing within size_u × 2 of the slot", () => {
  assert.equal(sets.length * styles.length, 10);
  for (const style of styles)
    for (const set of sets)
      for (const size of [9, 24]) {
        const b = primBox(handPrims(set, style, size, "#EDC1A0", "#1B1730"));
        assert.ok(b.x >= -2 * size && b.y >= -2 * size && b.x + b.w <= 2 * size && b.y + b.h <= 2 * size, `${style}/${set}/${size}: ${JSON.stringify(b)}`);
        assert.ok(b.w >= size && b.h >= size, `${style}/${set} too small`);
      }
});

test("the five sets of one style are five different drawings", () => {
  for (const style of styles) {
    const drawn = new Set(sets.map((s) => JSON.stringify(handPrims(s, style, 10, "#EDC1A0", "#1B1730"))));
    assert.equal(drawn.size, sets.length, style);
  }
});

test("a pointing hand reaches down the arm past the fist", () => {
  for (const style of styles) {
    const fist = primBox(handPrims("fist", style, 10, "#EDC1A0", "#1B1730"));
    const point = primBox(handPrims("point", style, 10, "#EDC1A0", "#1B1730"));
    assert.ok(point.y + point.h > fist.y + fist.h + 5, style);
  }
});

test("hands fill with the slot fill and edge in ink; an unknown set or style throws", () => {
  const ps = handPrims("open", "round", 9, "#EDC1A0", "#1B1730");
  assert.ok(ps.some((p) => p.el !== "clip" && p.fill === "#EDC1A0"));
  assert.ok(ps.every((p) => p.el === "clip" || p.fill === "#EDC1A0" || p.fill === "none" || p.fill === "#1B1730"));
  assert.throws(() => handPrims("wave", "round", 9, "#EDC1A0", "#1B1730"), /wave/);
  assert.throws(() => handPrims("open", "claw" as "round", 9, "#EDC1A0", "#1B1730"), /claw/);
});
