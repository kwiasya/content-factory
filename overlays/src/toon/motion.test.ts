import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { ambientPrims, checkMotion, itemPaint, motionFrame, itemTransform, type Motion, type MotionTokens, type Prim } from "./motion.ts";

const dp: MotionTokens = {
  steps: { bg_idle: 3 },
  ambient: { drift: { wobble_period_f: [60, 90], twinkle_period_f: 36 }, flock: { stagger_f: 6, bob_period_f: 14 } },
};

const sway: Motion = { kind: "sway", items: [{ plane: "fg", i: 2, pivot: [100, 400] }, { plane: "fg", i: 5, pivot: [300, 420] }], deg: 4, period_f: 24 };

const rotOf = (t: string | null): number => {
  const m = t?.match(/rotate\((-?[\d.]+) /);
  assert.ok(m, `no rotate in ${t}`);
  return Number(m[1]);
};

test("sway rotates a tagged item about its pivot by at most deg, and leaves other items alone", () => {
  const t = itemTransform([sway], "fg", 2, 7, "s01", dp);
  assert.match(t ?? "", /rotate\(-?[\d.]+ 100 400\)/);
  for (let f = 0; f < 48; f++) assert.ok(Math.abs(rotOf(itemTransform([sway], "fg", 2, f, "s01", dp))) <= 4 + 1e-9);
  assert.equal(itemTransform([sway], "fg", 3, 7, "s01", dp), null);
  assert.equal(itemTransform([sway], "mid", 2, 7, "s01", dp), null);
});

test("sway is a pure function of entry, frame and seed: same inputs agree, two seeds differ", () => {
  assert.equal(itemTransform([sway], "fg", 2, 10, "s01", dp), itemTransform([sway], "fg", 2, 10, "s01", dp));
  assert.notEqual(itemTransform([sway], "fg", 2, 10, "s01", dp), itemTransform([sway], "fg", 2, 10, "s02", dp));
  assert.notEqual(itemTransform([sway], "fg", 2, 10, "s01", dp), itemTransform([sway], "fg", 5, 10, "s01", dp)?.replace("300 420", "100 400"));
});

test("sway steps on steps.bg_idle and repeats after period_f", () => {
  assert.equal(itemTransform([sway], "fg", 2, 9, "s01", dp), itemTransform([sway], "fg", 2, 11, "s01", dp));
  assert.notEqual(itemTransform([sway], "fg", 2, 9, "s01", dp), itemTransform([sway], "fg", 2, 12, "s01", dp));
  for (const f of [0, 5, 13]) assert.equal(itemTransform([sway], "fg", 2, f, "s01", dp), itemTransform([sway], "fg", 2, f + 24, "s01", dp));
});

const id = (h: string) => h;

const slide: Motion = {
  kind: "key",
  items: [{ plane: "mid", i: 0, pivot: [100, 200] }, { plane: "mid", i: 1, pivot: [100, 200] }],
  keys: [
    { at_f: 10, dx: 0, opacity: 1, ease: "linear" },
    { at_f: 20, dx: 40, opacity: 0, ease: "linear" },
  ],
  loop_f: null,
  stagger_f: 6,
};

test("key holds the authored state before its first key, then ramps on 1s between keys", () => {
  assert.equal(itemTransform([slide], "mid", 0, 5, "s01", dp), null);
  assert.deepEqual(itemPaint([slide], "mid", 0, "#ABCDEF", 5, id, dp), { fill: "#ABCDEF" });
  assert.equal(itemTransform([slide], "mid", 0, 15, "s01", dp), "translate(120 200) rotate(0) scale(1 1) translate(-100 -200)");
  assert.equal(itemTransform([slide], "mid", 0, 16, "s01", dp), "translate(124 200) rotate(0) scale(1 1) translate(-100 -200)");
  assert.deepEqual(itemPaint([slide], "mid", 0, "#ABCDEF", 15, id, dp), { fill: "#ABCDEF", opacity: 0.5 });
  assert.equal(itemTransform([slide], "mid", 0, 40, "s01", dp), "translate(140 200) rotate(0) scale(1 1) translate(-100 -200)");
});

test("key staggers the nth tagged item by n x stagger_f", () => {
  assert.equal(itemTransform([slide], "mid", 1, 21, "s01", dp), itemTransform([slide], "mid", 0, 15, "s01", dp));
  assert.equal(itemTransform([slide], "mid", 1, 15, "s01", dp), null);
});

test("key eases each segment by the ease of the key it arrives at", () => {
  const eased = (ease: "in" | "out" | "inOut") => ({ ...slide, keys: [slide.keys[0], { ...slide.keys[1], ease }] }) as Motion;
  const dxAt = (m: Motion, f: number) => Number(itemTransform([m], "mid", 0, f, "s01", dp)!.match(/translate\(([\d.]+) /)![1]) - 100;
  assert.ok(dxAt(eased("in"), 13) < 12);
  assert.ok(dxAt(eased("out"), 13) > 12);
  assert.equal(dxAt(eased("inOut"), 15), 20);
});

test("key mixes fill toward each key's fill through the world colour", () => {
  const lights: Motion = {
    kind: "key",
    items: [{ plane: "far", i: 3, pivot: [0, 0] }],
    keys: [
      { at_f: 0, fill: "#000000", ease: "linear" },
      { at_f: 10, fill: "#FFFFFF", ease: "linear" },
    ],
    loop_f: null,
    stagger_f: 0,
  };
  assert.deepEqual(itemPaint([lights], "far", 3, "#123456", 5, id, dp), { fill: "#808080" });
  assert.deepEqual(itemPaint([lights], "far", 3, "#123456", 5, () => "#FFFFFF", dp), { fill: "#FFFFFF" });
  assert.deepEqual(itemPaint([lights], "far", 3, "#123456", 30, id, dp), { fill: "#FFFFFF" });
});

test("a looping key repeats after loop_f and steps on steps.bg_idle", () => {
  const pulse: Motion = {
    kind: "key",
    items: [{ plane: "stage", i: 4, pivot: [50, 50] }],
    keys: [
      { at_f: 0, scale: [1, 1], ease: "linear" },
      { at_f: 12, scale: [1.5, 1.5], ease: "out" },
      { at_f: 24, scale: [1, 1], ease: "inOut" },
    ],
    loop_f: 30,
    stagger_f: 0,
  };
  const at = (f: number) => itemTransform([pulse], "stage", 4, f, "s01", dp);
  assert.equal(at(6), at(8));
  assert.notEqual(at(6), at(9));
  for (const f of [0, 4, 13, 27]) assert.equal(at(f), at(f + 30));
  assert.equal(at(12), "translate(50 50) rotate(0) scale(1.5 1.5) translate(-50 -50)");
});

type Dot = Extract<Prim, { el: "ellipse" }>;
const dots = (ps: Prim[]): Dot[] => ps.map((p) => (assert.equal(p.el, "ellipse"), p as Dot));

const smoke: Motion = { kind: "smoke", plane: "mid", at: [400, 900], fill: "#E0D8C8", n: 5, rise: 200, drift: 60, r: [10, 30], period_f: 45, opacity: 0.6 };

test("smoke rises from its point, grows from r0 to r1, fades in and out, on its plane only", () => {
  const ps = dots(ambientPrims([smoke], "mid", 20, "s03a", dp));
  assert.equal(ps.length, 5);
  for (const p of ps) {
    assert.ok(p.cy <= 900 && p.cy >= 700, `cy ${p.cy}`);
    assert.ok(p.rx >= 10 && p.rx <= 30, `rx ${p.rx}`);
    assert.ok((p.opacity ?? 1) <= 0.6);
    assert.equal(p.fill, "#E0D8C8");
  }
  assert.deepEqual(ambientPrims([smoke], "far", 20, "s03a", dp), []);
});

test("smoke is a loop: stepped on steps.bg_idle, repeating after period_f, seeded by the shot", () => {
  const at = (f: number, seed = "s03a") => ambientPrims([smoke], "mid", f, seed, dp);
  assert.deepEqual(at(9), at(11));
  assert.notDeepEqual(at(9), at(12));
  for (const f of [0, 7, 30]) assert.deepEqual(at(f), at(f + 45));
  assert.deepEqual(at(10), at(10));
  assert.notDeepEqual(at(10), at(10, "s03b"));
});

const drift: Motion = { kind: "drift", plane: "stage", box: [100, 200, 300, 400], n: 12, r: [2, 4], vel: [0.5, -0.3], wobble: 8, fill: "#FFF4D6", opacity: 0.5, twinkle: false };

test("drift keeps n motes inside its box at their radius and opacity, stepped and seeded", () => {
  const at = (f: number, m: Motion = drift, seed = "s01") => dots(ambientPrims([m], "stage", f, seed, dp));
  for (const f of [0, 33, 500]) {
    const ps = at(f);
    assert.equal(ps.length, 12);
    for (const p of ps) {
      assert.ok(p.cx >= 100 && p.cx <= 400 && p.cy >= 200 && p.cy <= 600, `${p.cx},${p.cy}`);
      assert.ok(p.rx >= 2 && p.rx <= 4);
      assert.equal(p.opacity, 0.5);
    }
  }
  assert.deepEqual(at(30), at(32));
  assert.notDeepEqual(at(30), at(33));
  assert.notDeepEqual(at(30), at(30, drift, "s02"));
  const tw = { ...drift, twinkle: true } as Motion;
  const ops = [0, 9, 18, 27].flatMap((f) => at(f, tw).map((p) => p.opacity ?? 1));
  assert.ok(ops.every((o) => o >= 0 && o <= 0.5));
  assert.ok(new Set(ops).size > 4);
});

const flow: Motion = { kind: "flow", plane: "mid", path: [[0, 0], [100, 0], [100, 50]], n: 3, speed: 5, r: 6, fill: "#F4ECDD", opacity: 0.8 };

const onPath = (p: Dot) => (Math.abs(p.cy) < 1e-6 && p.cx >= 0 && p.cx <= 100) || (Math.abs(p.cx - 100) < 1e-6 && p.cy >= 0 && p.cy <= 50);
const sorted = (ps: Dot[]) => ps.map((p) => `${p.cx.toFixed(2)},${p.cy.toFixed(2)}`).sort();

test("flow moves n dots along its polyline on 1s, wrapping at the end", () => {
  const at = (f: number, seed = "s11") => dots(ambientPrims([flow], "mid", f, seed, dp));
  const a = at(10);
  assert.equal(a.length, 3);
  assert.ok(a.every(onPath), JSON.stringify(a));
  assert.ok(a.every((p) => p.rx === 6 && p.opacity === 0.8));
  assert.notDeepEqual(at(10), at(11));
  assert.deepEqual(sorted(at(10)), sorted(at(20)));
  assert.deepEqual(sorted(at(4)), sorted(at(34)));
  assert.notDeepEqual(sorted(at(10)), sorted(at(10, "s12")));
});

const flock: Motion = { kind: "flock", plane: "far", from: [500, 300], to: [1500, -200], at_f: 20, dur_f: 30, n: 4, size: 12, spread: 40, flap_f: 6, fill: "#2A2540" };

test("flock perches at from before at_f, flies toward to over dur_f, and is gone after", () => {
  const at = (f: number, seed = "s03a") => ambientPrims([flock], "far", f, seed, dp);
  const perched = dots(at(10));
  assert.equal(perched.length, 4);
  for (const p of perched) assert.ok(Math.abs(p.cx - 500) <= 20 && Math.abs(p.cy - 300) <= 20);
  assert.deepEqual(at(0), at(19));
  const flying = at(40);
  assert.ok(flying.length > 0 && flying.every((p) => p.el === "path"));
  assert.notDeepEqual(at(40), at(41));
  assert.equal(at(20 + 3 * 6 + 29).length, 1);
  assert.deepEqual(at(20 + 3 * 6 + 30), []);
  assert.notDeepEqual(at(40), at(40, "s03b"));
});

const every: Motion[] = [sway, slide, smoke, drift, flow, flock];

test("motionFrame clamps the shot frame to [0, min(dur_f, deadpan_from_f)], so the tail freezes everything where it stands", () => {
  assert.equal(motionFrame(-4, 60, null), 0);
  assert.equal(motionFrame(30, 60, null), 30);
  assert.equal(motionFrame(75, 60, null), 60);
  assert.equal(motionFrame(50, 60, 44), 44);
  assert.equal(motionFrame(50, 60, 70), 50);
  const frozen = (f: number) => {
    const fm = motionFrame(f, 106, 88);
    return JSON.stringify([
      ambientPrims(every, "mid", fm, "s12", dp),
      ambientPrims(every, "far", fm, "s12", dp),
      ambientPrims(every, "stage", fm, "s12", dp),
      itemTransform(every, "fg", 2, fm, "s12", dp),
      itemTransform(every, "mid", 0, fm, "s12", dp),
    ]);
  };
  for (const f of [89, 95, 105, 120]) assert.equal(frozen(f), frozen(88));
});

test("checkMotion accepts every kind as compile writes it", () => {
  checkMotion(JSON.parse(JSON.stringify(every)), "shots[0].motion");
  checkMotion([], "shots[0].motion");
});

test("checkMotion rejects each malformed entry with its path", () => {
  const bad = (m: unknown, re: RegExp) => assert.throws(() => checkMotion(m, "shots[2].motion"), re);
  bad(undefined, /shots\[2\]\.motion: must be a list/);
  bad([{ ...sway, kind: "spin" }], /shots\[2\]\.motion\[0\]\.kind: must be one of/);
  bad([{ ...sway, deg: "4" }], /motion\[0\]\.deg: must be a number/);
  bad([{ ...sway, period_f: 2.5 }], /motion\[0\]\.period_f: must be an integer/);
  bad([sway, { ...smoke, wind: 3 }], /motion\[1\]\.wind: unknown field/);
  bad([{ ...sway, items: [{ plane: "roof", i: 0, pivot: [0, 0] }] }], /motion\[0\]\.items\[0\]\.plane: must be one of/);
  bad([{ ...sway, items: [{ plane: "fg", i: 0 }] }], /motion\[0\]\.items\[0\]\.pivot: is missing/);
  bad([{ ...sway, items: [{ plane: "fg", i: 0, pivot: [1] }] }], /motion\[0\]\.items\[0\]\.pivot: must be \[number, number\]/);
  bad([{ ...slide, keys: [{ at_f: 0, ease: "bounce" }] }], /motion\[0\]\.keys\[0\]\.ease: must be one of/);
  bad([{ ...slide, keys: [{ at_f: 0, scale: 2, ease: "linear" }] }], /keys\[0\]\.scale: must be \[number, number\]/);
  bad([{ ...slide, keys: [{ at_f: 0, tint: 1, ease: "linear" }] }], /keys\[0\]\.tint: unknown field/);
  bad([{ ...slide, keys: [{ at_f: 5, ease: "linear" }, { at_f: 5, ease: "linear" }] }], /keys\[1\]\.at_f: must be after/);
  bad([{ ...slide, loop_f: 0 }], /loop_f: must be > 0/);
  bad([{ ...slide, loop_f: undefined }], /loop_f: is missing/);
  bad([{ ...drift, box: [0, 0, 10] }], /box: must be \[x, y, w, h\]/);
  bad([{ ...drift, twinkle: "yes" }], /twinkle: must be a boolean/);
  bad([{ ...flow, path: [[0, 0]] }], /path: must have at least 2 points/);
  bad([{ ...smoke, n: 0 }], /n: must be > 0/);
  bad([{ ...smoke, fill: "sky" }], /fill: must be a hex colour/);
});

test("the motion tokens are style.json's steps.bg_idle and ambient", () => {
  const style = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8")).deadprint;
  const fm = 40;
  assert.ok(ambientPrims(every, "far", fm, "s03a", style).length > 0);
  assert.ok(ambientPrims(every, "stage", fm, "s03a", style).every((p) => p.el === "ellipse" && Number.isFinite(p.cx)));
});

test("a flock is gone on the frame its flight ends, so a flock ending on the tail does not hold a bird at to", () => {
  const one = { ...flock, n: 1, at_f: 0, dur_f: 30 } as Motion;
  assert.equal(ambientPrims([one], "far", 29, "s07", dp).length, 1);
  assert.deepEqual(ambientPrims([one], "far", 30, "s07", dp), []);
  for (const f of [30, 40, 60]) assert.deepEqual(ambientPrims([one], "far", motionFrame(f, 60, 30), "s07", dp), []);
});

test("a flock with a negative at_f is already in flight at frame 0 and keeps flying on 1s", () => {
  const early = { ...flock, at_f: -20, dur_f: 40, n: 3 } as Motion;
  const at = (f: number) => ambientPrims([early], "far", f, "s07", dp);
  assert.equal(at(0).length, 3);
  assert.ok(at(0).every((p) => p.el === "path"));
  assert.notDeepEqual(at(0), at(1));
  assert.deepEqual(at(0), at(motionFrame(-5, 44, null)));
  assert.equal(at(7).length, 3);
  assert.equal(at(20).length, 2);
  assert.deepEqual(at(20 + 2 * 6), []);
});
