import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { partBox, partDirections } from "./rig.ts";

const demo = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/demo/timeline.json", import.meta.url), "utf8"));

test("trunks and heads grow up, limbs hang down from where they attach", () => {
  const dirs = (rig: string) => partDirections(demo.rigs[rig].views.front.parts);
  assert.deepEqual(
    Object.fromEntries(Object.entries(dirs("milo")).filter(([k]) => ["body", "head", "arm_l", "leg_l"].includes(k))),
    { body: "up", head: "up", arm_l: "down", leg_l: "down" },
  );
  const vex = dirs("vex");
  assert.deepEqual([vex.chest, vex.head, vex.jaw, vex.leg_r, vex.boot_r, vex.arm_l, vex.gauntlet_l], ["up", "up", "down", "down", "down", "down", "down"]);
});

test("a part's box spans h above its pivot when up and below when down", () => {
  assert.deepEqual(partBox({ type: "rect", w: 20, h: 60 }, "up"), { x: -10, y: -60, w: 20, h: 60 });
  assert.deepEqual(partBox({ type: "rect", w: 20, h: 60 }, "down"), { x: -10, y: 0, w: 20, h: 60 });
});
