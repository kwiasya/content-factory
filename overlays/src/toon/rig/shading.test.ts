import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { contactShadow, facePalette, lightVector, shadowShift, splashLook, tintFill } from "./shading.ts";

const dp = JSON.parse(fs.readFileSync(new URL("../../../../formats/cartoon/style.json", import.meta.url), "utf8")).deadprint;

const shift = (deg: number, off: number, shade: number, flip: boolean): [number, number] => {
  const v = shadowShift(deg, off, shade, flip);
  assert.ok(v);
  return v;
};

const near = (a: [number, number], b: [number, number]) => assert.ok(Math.abs(a[0] - b[0]) < 1e-9 && Math.abs(a[1] - b[1]) < 1e-9, `${a} vs ${b}`);

test("the light bearing is a compass: 0 from the top, 90 from the right, 315 from the upper left", () => {
  near(lightVector(0), [0, -1]);
  near(lightVector(90), [1, 0]);
  const ul = lightVector(315);
  assert.ok(ul[0] < 0 && ul[1] < 0);
  near(ul, [-Math.SQRT1_2, -Math.SQRT1_2]);
});

test("the shadow shift is the light vector times offset_u and the part's shade", () => {
  near(shift(0, 16, 1, false), [0, -16]);
  near(shift(90, 16, 0.5, false), [8, 0]);
  const s = shift(315, 16, 1, false);
  assert.ok(s[0] < 0 && s[1] < 0);
});

test("under flip the local shift is mirrored so the world direction stays", () => {
  const a = shift(315, 16, 1, false);
  const b = shift(315, 16, 1, true);
  near([-b[0], b[1]], a);
});

test("shade 0 gives no shadow", () => {
  assert.equal(shadowShift(315, 16, 0, false), null);
});

const golden = { tint: ["#FF8A3D", 0.12] as [string, number], register: "flat" as const };

test("the key tint changes a part fill and the eyelid skin", () => {
  assert.equal(tintFill("#8E9C6C", golden), "#9C9A66");
  assert.equal(facePalette("#EDC1A0", golden, dp).skin, "#EFBA94");
});

test("the tint never touches the eye white, ink, teeth or tongue", () => {
  const p = facePalette("#EDC1A0", golden, dp);
  assert.equal(p.eye, "#FAF5EA");
  assert.equal(p.ink, "#1B1730");
  assert.equal(p.teeth, "#F4ECDD");
  assert.equal(p.tongue, dp.color.character_palette.tongue);
});

test("Splash characters take no tint", () => {
  const power = { tint: ["#2F5BFF", 0.5] as [string, number], register: "splash" as const };
  assert.equal(tintFill("#8E9C6C", power), "#8E9C6C");
  assert.equal(facePalette("#EDC1A0", power, dp).skin, "#EDC1A0");
});

test("Splash halftone is mix(env.splashInk, ink, 0.45), not the tint colour; rim and misregistration keep their world direction under flip", () => {
  const env = { tint: ["#FF4FA3", 0.5] as [string, number], splashInk: "#2F5BFF", keyDeg: 0, register: "splash" as const };
  const a = splashLook(env, dp, 2, false);
  assert.equal(a.halftone.color, "#263CA2");
  assert.equal(a.halftone.dot, 7);
  assert.equal(a.halftone.angle, 30);
  near(a.rimShift, [0, -7]);
  const b = splashLook({ ...env, keyDeg: 315 }, dp, 2, true);
  const c = splashLook({ ...env, keyDeg: 315 }, dp, 2, false);
  near([-b.rimShift[0], b.rimShift[1]], c.rimShift);
  near([-b.misregister[0], b.misregister[1]], c.misregister);
  near(c.misregister, [2, 1.5]);
});

test("the contact shadow is the rig's contact, character.shadow.contact_u when it is missing, and none when it is null", () => {
  assert.deepEqual(contactShadow({ contact: [82.5, 13.2] }, dp), [82.5, 13.2]);
  assert.deepEqual(contactShadow({}, dp), [60, 9]);
  assert.equal(contactShadow({ contact: null }, dp), null);
  const wide = { ...dp, character: { ...dp.character, shadow: { ...dp.character.shadow, contact_u: [70, 12] } } };
  assert.deepEqual(contactShadow({}, wide), [70, 12]);
});

test("the Splash misregistration runs down by splash.misregister_y of its sideways shift", () => {
  const env = { splashInk: "#2F5BFF", keyDeg: 0 };
  near(splashLook(env, dp, 2, false).misregister, [2, 1.5]);
  near(splashLook(env, { ...dp, splash: { ...dp.splash, misregister_y: 0.5 } }, 2, false).misregister, [2, 1]);
});

test("the Splash halftone takes its opacity, ink mix and dot ratio from the splash tokens", () => {
  const env = { tint: ["#FF4FA3", 0.5] as [string, number], splashInk: "#2F5BFF", keyDeg: 0, register: "splash" as const };
  const a = splashLook(env, dp, 2, false);
  assert.deepEqual([a.halftone.opacity, a.halftone.ratio], [0.14, 0.27]);
  const b = splashLook(env, { ...dp, splash: { ...dp.splash, halftone_opacity: 0.3, halftone_ink_mix: 0, halftone_dot_ratio: 0.4 } }, 2, false);
  assert.deepEqual([b.halftone.opacity, b.halftone.color, b.halftone.ratio], [0.3, "#2F5BFF", 0.4]);
});
