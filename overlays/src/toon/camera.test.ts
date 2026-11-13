import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { cameraAt, planeTransform, screenToPlane, shotCameraAt } from "./camera.ts";
import { contractTimeline } from "./fixtures/contract.ts";
import type { AspectCamera } from "./timeline.ts";

const timing = { whip: 4, snap_zoom: 2, snap_zoom_scale: 1.35, shake: 6, shake_px: 14 };
const ctx = (width: number) => ({ timing, seed: "s01", width, travelW: 1 });
const close = (a: number, b: number) => assert.ok(Math.abs(a - b) < 1e-9, `${a} != ${b}`);

const push: AspectCamera = { x: 900, y: 1350, zoom: 1, move: { kind: "push", at_f: 0, dur_f: 40, to_zoom: 1.06 }, keys: [] };

test("push eases zoom from its start to to_zoom with the midpoint halfway", () => {
  close(cameraAt(push, 0, ctx(1080)).zoom, 1);
  close(cameraAt(push, 20, ctx(1080)).zoom, 1.03);
  close(cameraAt(push, 40, ctx(1080)).zoom, 1.06);
});

test("push holds its end values outside the move, in handles too", () => {
  close(cameraAt(push, -15, ctx(1080)).zoom, 1);
  close(cameraAt(push, 55, ctx(1080)).zoom, 1.06);
});

test("pan moves the camera centre to to_x, to_y", () => {
  const pan: AspectCamera = { x: 100, y: 200, zoom: 1, move: { kind: "pan", at_f: 10, dur_f: 20, to_x: 300, to_y: 0 }, keys: [] };
  assert.deepEqual(cameraAt(pan, 10, ctx(1080)), { x: 100, y: 200, zoom: 1 });
  const mid = cameraAt(pan, 20, ctx(1080));
  close(mid.x, 200);
  close(mid.y, 100);
  assert.deepEqual(cameraAt(pan, 30, ctx(1080)), { x: 300, y: 0, zoom: 1 });
});

test("snap zoom reaches 1.35x of the start zoom in 2 frames", () => {
  const snap: AspectCamera = { x: 0, y: 0, zoom: 0.8, move: { kind: "snap_zoom", at_f: 6 }, keys: [] };
  close(cameraAt(snap, 6, ctx(1080)).zoom, 0.8);
  close(cameraAt(snap, 8, ctx(1080)).zoom, 0.8 * 1.35);
});

test("shake stays within shake_px, is seeded and ends after 6 frames", () => {
  const shake: AspectCamera = { x: 500, y: 500, zoom: 1, move: { kind: "shake", at_f: 3 }, keys: [] };
  let moved = false;
  for (let f = 3; f < 9; f++) {
    const c = cameraAt(shake, f, ctx(1080));
    assert.ok(Math.abs(c.x - 500) <= 14 && Math.abs(c.y - 500) <= 14);
    if (c.x !== 500 || c.y !== 500) moved = true;
    assert.deepEqual(c, cameraAt(shake, f, ctx(1080)));
  }
  assert.ok(moved);
  assert.deepEqual(cameraAt(shake, 9, ctx(1080)), { x: 500, y: 500, zoom: 1 });
  assert.notDeepEqual(cameraAt(shake, 4, ctx(1080)), cameraAt(shake, 4, { ...ctx(1080), seed: "s02" }));
});

test("whip travel is whip.travel_w x width / zoom, reached in whip frames", () => {
  const whip: AspectCamera = { x: 0, y: 0, zoom: 2, move: { kind: "whip", at_f: 0 }, keys: [] };
  close(cameraAt(whip, 4, ctx(1080)).x, 540);
  close(cameraAt(whip, 4, { ...ctx(1080), travelW: 0.5 }).x, 270);
  close(cameraAt(whip, 9, { ...ctx(1920), travelW: 1.5 }).x, 1440);
});

test("shotCameraAt takes the whip travel from the style's whip.travel_w", () => {
  const dp = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8")).deadprint;
  const t = contractTimeline();
  const s = t.shots[0];
  s.camera["16x9"] = { x: 0, y: 0, zoom: 1, move: { kind: "whip", at_f: 0 }, keys: [] };
  const info = t.aspects["16x9"]!;
  close(shotCameraAt(s, "16x9", info, s.dur_f, { ...dp, whip: { ...dp.whip, travel_w: 0.25 } }).x, 480);
});

const stage = { parallax: 1, haze: 0, blur: 0 };
const sky = { parallax: 0.05, haze: 0, blur: 0 };
const canvas = { width: 1080, height: 1920 };
const center: [number, number] = [1200, 1200];

test("the stage point under the frame centre is the camera centre", () => {
  const p = screenToPlane(planeTransform({ x: 900, y: 1350, zoom: 1.2 }, stage, canvas, center), [540, 960]);
  close(p[0], 900);
  close(p[1], 1350);
});

test("sky moves 0.05 of what the stage moves", () => {
  const a = { x: 1200, y: 1200, zoom: 1 };
  const b = { x: 1300, y: 1200, zoom: 1 };
  const dStage = planeTransform(b, stage, canvas, center).tx - planeTransform(a, stage, canvas, center).tx;
  const dSky = planeTransform(b, sky, canvas, center).tx - planeTransform(a, sky, canvas, center).tx;
  close(dStage, -100);
  close(dSky, -5);
});

test("each aspect of the demo s01 is framed by its own camera", () => {
  const t = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/demo/timeline.json", import.meta.url), "utf8"));
  const s01 = t.shots[0];
  const at = (aspect: "9x16" | "16x9") => {
    const info = t.aspects[aspect];
    const cam = cameraAt(s01.camera[aspect], 0, ctx(info.width));
    const tr = planeTransform(cam, stage, info, center);
    return screenToPlane(tr, [info.width / 2, info.height / 2]);
  };
  assert.deepEqual(at("9x16").map(Math.round), [900, 1430]);
  assert.deepEqual(at("16x9").map(Math.round), [1300, 1450]);
});

test("shotCameraAt is cameraAt with the shot's seed, the reference width and the style timing, clamped to the shot", () => {
  const dp = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8")).deadprint;
  const t = contractTimeline();
  const s = t.shots[0];
  const cam: AspectCamera = { x: 1600, y: 1400, zoom: 1.4, move: { kind: "shake", at_f: 10 }, keys: [] };
  s.camera["16x9"] = cam;
  const info = t.aspects["16x9"]!;
  const ctx16 = { timing: dp.timing_f, seed: "s01", width: 1920, travelW: dp.whip.travel_w };
  assert.deepEqual(shotCameraAt(s, "16x9", info, 12, dp), cameraAt(cam, 12, ctx16));
  assert.deepEqual(shotCameraAt(s, "16x9", info, -5, dp), cameraAt(cam, 0, ctx16));
  assert.deepEqual(shotCameraAt(s, "16x9", info, 99, dp), cameraAt(cam, s.dur_f, ctx16));
  delete s.camera["16x9"];
  assert.throws(() => shotCameraAt(s, "16x9", info, 0, dp), /s01 has no camera for 16x9/);
});
