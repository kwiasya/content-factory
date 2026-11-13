import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { cameraAt, cameraPath, planeTransform, screenToPlane, shotCameraAt } from "./camera.ts";
import { contractTimeline } from "./fixtures/contract.ts";
import type { AspectCamera, CameraKey } from "./timeline.ts";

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

const MOVES: (AspectCamera["move"])[] = [
  null,
  { kind: "push", at_f: 4, dur_f: 20, to_zoom: 1.3 },
  { kind: "pan", at_f: 2, dur_f: 30, to_x: 1500, to_y: 1100 },
  { kind: "whip", at_f: 10 },
  { kind: "snap_zoom", at_f: 6 },
  { kind: "shake", at_f: 3 },
];
const TABLE_FRAMES = [-3, 0, 3, 5, 8, 11, 14, 20, 40];

test("cameraAt with no keys gives the states recorded before camera paths existed, for every move", () => {
  const before = JSON.parse(fs.readFileSync(new URL("./fixtures/camera-moves-without-keys.json", import.meta.url), "utf8"));
  const c = { timing, seed: "s07", width: 1080, travelW: 1 };
  const got = MOVES.map((move) => TABLE_FRAMES.map((f) => {
    const s = cameraAt({ x: 1200, y: 1300, zoom: 1.15, move, keys: [] }, f, c);
    return [s.x, s.y, s.zoom];
  }));
  assert.deepEqual(got, before);
});

const keyed = (ease: CameraKey["ease"]): AspectCamera => ({
  x: 0,
  y: 0,
  zoom: 1,
  move: null,
  keys: [
    { at_f: 10, x: 100, y: 0, zoom: 2, ease },
    { at_f: 20, x: 100, y: 60, zoom: 2, ease: "linear" },
  ],
});

test("cameraPath holds the base before the first key and in the head handle", () => {
  assert.deepEqual(cameraPath(keyed("linear"), 0), { x: 0, y: 0, zoom: 1 });
  assert.deepEqual(cameraPath(keyed("linear"), -15), { x: 0, y: 0, zoom: 1 });
});

test("cameraPath reaches each key on its frame and holds the last key past it", () => {
  for (const ease of ["linear", "in", "out", "inOut"] as const) {
    assert.deepEqual(cameraPath(keyed(ease), 10), { x: 100, y: 0, zoom: 2 }, ease);
    assert.deepEqual(cameraPath(keyed(ease), 20), { x: 100, y: 60, zoom: 2 }, ease);
    assert.deepEqual(cameraPath(keyed(ease), 45), { x: 100, y: 60, zoom: 2 }, ease);
  }
});

test("cameraPath shapes the segment arriving at a key with that key's ease", () => {
  const mid = (ease: CameraKey["ease"]) => cameraPath(keyed(ease), 5);
  close(mid("linear").x, 50);
  close(mid("linear").zoom, 1.5);
  close(mid("in").x, 12.5);
  close(mid("out").x, 87.5);
  close(mid("inOut").x, 50);
  close(cameraPath(keyed("inOut"), 2.5).x, 6.25);
  close(cameraPath(keyed("out"), 15).y, 30);
});

test("an impulse rides on the path: a shake jitters around it and a whip travels from it at the path's zoom", () => {
  const shake = { ...keyed("linear"), move: { kind: "shake" as const, at_f: 4 } };
  const on = cameraAt(shake, 5, ctx(1080));
  const path = cameraPath(shake, 5);
  assert.notDeepEqual([on.x, on.y], [path.x, path.y]);
  assert.ok(Math.abs(on.x - path.x) <= 14 / path.zoom && Math.abs(on.y - path.y) <= 14 / path.zoom);
  assert.equal(on.zoom, path.zoom);
  assert.deepEqual(cameraAt(shake, 12, ctx(1080)), cameraPath(shake, 12));
  const whip = { ...keyed("linear"), move: { kind: "whip" as const, at_f: 14 } };
  close(cameraAt(whip, 18, ctx(1080)).x, 100 + 1080 / 2);
  close(cameraAt(whip, 18, ctx(1080)).y, cameraPath(whip, 18).y);
  const snap = { ...keyed("linear"), move: { kind: "snap_zoom" as const, at_f: 12 } };
  close(cameraAt(snap, 14, ctx(1080)).zoom, 2 * 1.35);
});
