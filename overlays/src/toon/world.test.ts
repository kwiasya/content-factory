import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { contractTimeline } from "./fixtures/contract.ts";
import { actorEnv, isSilhouette, splashInk, worldColor } from "./world.ts";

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

test("an fg actor in a Flat shot is a silhouette; in Splash every actor stands on the stage", () => {
  const t = contractTimeline();
  const a = { ...t.shots[0].actors[0], plane: "fg" as const };
  assert.equal(isSilhouette(a, t.shots[0]), true);
  assert.equal(isSilhouette(t.shots[0].actors[0], t.shots[0]), false);
  assert.equal(isSilhouette(a, t.shots[2]), false);
});

test("the Splash ink is the key's tint ink, else ink_soft", () => {
  const t = contractTimeline();
  assert.equal(splashInk(t.shots[2].key, dp), "#2F5BFF");
  assert.equal(splashInk(t.shots[0].key, dp), "#3A3554");
});

test("an actor's env carries the shot frame, its seed and the shot's light, rim and deadpan", () => {
  const t = contractTimeline();
  const s = t.shots[3];
  assert.deepEqual(actorEnv(s, s.actors[0], 0, 17, dp), {
    f: 17,
    seed: "s04|milo|0",
    tint: ["#232B4A", 0.45],
    keyDeg: 45,
    register: "flat",
    rim: null,
    silhouette: null,
    deadpanFrom: 6,
    splashInk: "#3A3554",
  });
  const splash = actorEnv(t.shots[2], t.shots[2].actors[0], 0, 3, dp);
  assert.deepEqual([splash.seed, splash.rim, splash.register], ["s03|vex|0", "#FFD60A", "splash"]);
});

test("an actor's env carries the Splash ink: the cast ink under a power key, ink_soft under a threat key in Splash", () => {
  const t = contractTimeline();
  const power = t.shots[2];
  assert.equal(actorEnv(power, power.actors[0], 0, 0, dp).splashInk, "#2F5BFF");
  const threat = { ...power, key: { name: "threat", tint: ["#5B5A8C", 0.25] as [string, number], key_deg: 0, rim: "#FFD60A" } };
  assert.equal(actorEnv(threat, threat.actors[0], 0, 0, dp).splashInk, "#3A3554");
});

test("an fg actor's env carries its silhouette colour, the fg world colour of ink_soft", () => {
  const t = contractTimeline();
  const s = t.shots[0];
  const env = actorEnv(s, { ...s.actors[1], plane: "fg" }, 1, 0, dp);
  assert.equal(env.silhouette, worldColor("#3A3554", "fg", s.key, dp));
  assert.equal(env.seed, "s01|vex|1");
});
