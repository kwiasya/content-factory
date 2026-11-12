import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { worldColor } from "./world.ts";

const dp = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8")).deadprint;

test("a world colour takes the plane's haze, then the key's tint", () => {
  assert.equal(worldColor("#000000", "far", { haze: "#FFFFFF", tint: ["#000000", 0] }, dp), "#999999");
  assert.equal(worldColor("#000000", "stage", { haze: "#FFFFFF", tint: ["#FFFFFF", 0.5] }, dp), "#808080");
});

test("the fg plane darkens toward ink after haze and tint", () => {
  assert.equal(worldColor("#FFFFFF", "fg", { haze: "#000000", tint: ["#FFFFFF", 0] }, dp), "#C6C5CB");
});

test("a key without haze, as in Splash, only tints", () => {
  assert.equal(worldColor("#000000", "far", { tint: ["#FFFFFF", 0.5] }, dp), "#808080");
});
