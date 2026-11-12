import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { browPrim, eyePrims, mouthPrims, primBox, type FacePalette, type Prim } from "./faceParts.ts";

const dp = JSON.parse(fs.readFileSync(new URL("../../../../formats/cartoon/style.json", import.meta.url), "utf8")).deadprint;
const ch = dp.character;

const pal: FacePalette = { ink: "#111111", eye: "#EEEEEE", skin: "#CC9988", teeth: "#F4ECDD", tongue: "#D9625E" };

const flat = (ps: Prim[]): Prim[] => ps.flatMap((p) => (p.el === "clip" ? [p, ...flat(p.children)] : [p]));
const pupils = (ps: Prim[]) => flat(ps).filter((p) => p.el === "circle" && p.fill === pal.ink);

test("every mouth, eye, brow and gaze name in the style tokens has a drawing", () => {
  for (const m of [...ch.mouths.lip_sync, ...ch.mouths.acting]) assert.ok(mouthPrims(m, pal).length > 0, m);
  for (const e of ch.sets.eyes) for (const g of ch.sets.gaze) assert.ok(eyePrims(e, g, [0, 0], [19, 30], 5.5, pal).length > 0, `${e}/${g}`);
  for (const b of ch.sets.brows) assert.equal(browPrim(b, 0, [0, -24], [22, 6.5], pal.ink).el, "rect", b);
});

test("an unknown mouth, eye, brow or gaze name throws with the name", () => {
  assert.throws(() => mouthPrims("O", pal), /O/);
  assert.throws(() => eyePrims("sleepy", "center", [0, 0], [19, 30], 5.5, pal), /sleepy/);
  assert.throws(() => eyePrims("open", "behind", [0, 0], [19, 30], 5.5, pal), /behind/);
  assert.throws(() => browPrim("furious", 0, [0, 0], [22, 6.5], pal.ink), /furious/);
});

test("every mouth fits mouth_max_w_u at mouth_scale 1", () => {
  for (const m of [...ch.mouths.lip_sync, ...ch.mouths.acting]) {
    const b = primBox(mouthPrims(m, pal));
    assert.ok(b.w <= ch.mouth_max_w_u, `${m} is ${b.w} u wide`);
    assert.ok(b.w > 10, `${m} is ${b.w} u wide`);
  }
});

test("the wide-open D mouth spans the full mouth width", () => {
  assert.equal(primBox(mouthPrims("D", pal)).w, 46);
});

test("a closed eye draws no pupil; every other eye draws one", () => {
  assert.equal(pupils(eyePrims("closed", "center", [0, 0], [19, 30], 5.5, pal)).length, 0);
  for (const e of ch.sets.eyes.filter((x: string) => x !== "closed")) assert.equal(pupils(eyePrims(e, "center", [0, 0], [19, 30], 5.5, pal)).length, 1, e);
});

test("the pinpoint pupil is under 3 u; the open pupil is the rig's pupil_r", () => {
  const pin = pupils(eyePrims("pinpoint", "center", [0, 0], [19, 30], 5.5, pal))[0];
  const open = pupils(eyePrims("open", "center", [0, 0], [19, 30], 5.5, pal))[0];
  assert.ok(pin.el === "circle" && pin.r < 3);
  assert.ok(open.el === "circle" && open.r === 5.5);
});

test("gaze moves the pupil inside the eye toward the named side", () => {
  const at = (g: string) => {
    const p = pupils(eyePrims("wide", g, [10, 20], [19, 30], 5.5, pal))[0];
    assert.ok(p.el === "circle");
    return [p.cx, p.cy];
  };
  const [cx, cy] = at("center");
  assert.ok(at("left")[0] < cx && at("right")[0] > cx);
  assert.ok(at("up")[1] < cy && at("down")[1] > cy);
  for (const g of ch.sets.gaze) {
    const [x, y] = at(g);
    assert.ok(Math.abs(x - 10) + 5.5 * 0.75 <= 19 / 2 && Math.abs(y - 20) <= 30 / 2, g);
  }
});

test("eyelids are the skin colour; the eye white and pupils are not", () => {
  const ps = flat(eyePrims("half", "center", [0, 0], [19, 30], 5.5, pal));
  assert.ok(ps.some((p) => p.el === "path" && p.fill === pal.skin));
  assert.ok(ps.some((p) => p.el === "rect" && p.fill === pal.eye));
});

test("angry brows tilt toward the nose, mirrored between the two eyes", () => {
  const l = browPrim("angry", 0, [-12, -24], [22, 6.5], pal.ink);
  const r = browPrim("angry", 1, [24, -24], [22, 6.5], pal.ink);
  assert.ok(l.el === "rect" && r.el === "rect" && l.rot && r.rot);
  assert.ok(l.rot[0] > 0 && r.rot[0] < 0);
  assert.equal(l.rot[0], -r.rot[0]);
});
