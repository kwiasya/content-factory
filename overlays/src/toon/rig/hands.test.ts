import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { primBox } from "./faceParts.ts";
import { applyM, worldMatrices } from "../rig.ts";
import { actorAt } from "../steps.ts";
import { handMatrix, handMirrored, handPrims } from "./hands.ts";

const dp = JSON.parse(fs.readFileSync(new URL("../../../../formats/cartoon/style.json", import.meta.url), "utf8")).deadprint;
const sets: string[] = dp.character.sets.hands;
const styles: ("round" | "block")[] = dp.character.hand_styles;

test("every hand set has a round and a block drawing within size_u × 2 of the slot", () => {
  assert.equal(sets.length * styles.length, 10);
  for (const style of styles)
    for (const set of sets)
      for (const size of [9, 24]) {
        const b = primBox(handPrims(set, style, size, "#EDC1A0", "#1B1730", 2));
        assert.ok(b.x >= -2 * size && b.y >= -2 * size && b.x + b.w <= 2 * size && b.y + b.h <= 2 * size, `${style}/${set}/${size}: ${JSON.stringify(b)}`);
        assert.ok(b.w >= size && b.h >= size, `${style}/${set} too small`);
      }
});

test("the five sets of one style are five different drawings", () => {
  for (const style of styles) {
    const drawn = new Set(sets.map((s) => JSON.stringify(handPrims(s, style, 10, "#EDC1A0", "#1B1730", 2))));
    assert.equal(drawn.size, sets.length, style);
  }
});

test("a pointing hand reaches down the arm past the fist", () => {
  for (const style of styles) {
    const fist = primBox(handPrims("fist", style, 10, "#EDC1A0", "#1B1730", 2));
    const point = primBox(handPrims("point", style, 10, "#EDC1A0", "#1B1730", 2));
    assert.ok(point.y + point.h > fist.y + fist.h + 5, style);
  }
});

test("hands fill with the slot fill and edge in ink; an unknown set or style throws", () => {
  const ps = handPrims("open", "round", 9, "#EDC1A0", "#1B1730", 2);
  assert.ok(ps.some((p) => p.el !== "clip" && p.fill === "#EDC1A0"));
  assert.ok(ps.every((p) => p.el === "clip" || p.fill === "#EDC1A0" || p.fill === "none" || p.fill === "#1B1730"));
  assert.throws(() => handPrims("wave", "round", 9, "#EDC1A0", "#1B1730", 2), /wave/);
  assert.throws(() => handPrims("open", "claw" as "round", 9, "#EDC1A0", "#1B1730", 2), /claw/);
});

test("the hand matrix Actor draws keeps one mirror on every frame of a cycle, even when the hand swings across x = 0 (style-frames sf-walk, farmer profile hand_r)", () => {
  const t = JSON.parse(fs.readFileSync(new URL("../../../../formats/cartoon/style-frames/timeline.json", import.meta.url), "utf8"));
  const shot = t.shots.find((s: { id: string }) => s.id === "sf-walk");
  const actor = shot.actors.find((a: { cast: string }) => a.cast === "farmer");
  const rig = t.rigs[actor.rig];
  const xs: number[] = [];
  const signs = new Set<number>();
  for (let f = 0; f < shot.dur_f; f++) {
    const st = actorAt(actor, rig, f, shot.dur_f, dp.steps.character, dp.timing_f);
    const view = rig.views[st.view];
    const slot = view.slots.hand_r;
    const mats = worldMatrices(view, st.pose);
    const at = applyM(mats[slot.part], slot.at);
    const m = handMatrix(view, "hand_r", mats);
    assert.ok(Math.abs(m[4] - at[0]) < 1e-9 && Math.abs(m[5] - at[1]) < 1e-9, `f${f}: the hand sits on its posed slot`);
    xs.push(at[0]);
    signs.add(Math.sign(m[0] * m[3] - m[1] * m[2]));
  }
  assert.ok(Math.min(...xs) < 0 && Math.max(...xs) > 0, "the hand crosses x = 0");
  assert.equal(signs.size, 1);
});

test("the mirror comes from the slot's place at rest: hands left of the root are mirrored", () => {
  const view = {
    parts: [
      { id: "body", parent: null, pivot: [0, -60], z: 0, dir: "up", shape: { type: "rect", w: 60, h: 100 }, fill: "#888888", line: "outer" },
      { id: "arm_l", parent: "body", pivot: [-30, -90], z: 1, dir: "down", shape: { type: "capsule", w: 14, h: 80 }, fill: "#888888", line: "outer" },
      { id: "arm_r", parent: "body", pivot: [30, -90], z: 1, dir: "down", shape: { type: "capsule", w: 14, h: 80 }, fill: "#888888", line: "outer" },
    ],
    slots: {
      hand_l: { part: "arm_l", at: [0, 80], set: "hands", style: "round", size_u: 9, fill: "#EDC1A0" },
      hand_r: { part: "arm_r", at: [0, 80], set: "hands", style: "round", size_u: 9, fill: "#EDC1A0" },
    },
  } as unknown as Parameters<typeof handMirrored>[0];
  assert.equal(handMirrored(view, "hand_l"), true);
  assert.equal(handMirrored(view, "hand_r"), false);
  assert.throws(() => handMirrored(view, "hand_x"), /hand_x/);
});

test("hand edges and lines take the edge width they are given", () => {
  for (const set of ["open", "fist"]) {
    const ps = handPrims(set, "round", 9, "#EDC1A0", "#1B1730", 3.5);
    assert.ok(ps.filter((p) => p.el === "path" && p.stroke).every((p) => p.el === "path" && p.sw === 3.5));
  }
});
