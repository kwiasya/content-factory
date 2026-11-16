import assert from "node:assert/strict";
import { test } from "node:test";
import { clampBox, loopPoints, rng } from "./marker.ts";

test("seeded and deterministic", () => {
  assert.deepEqual(loopPoints({ x: 455, y: 710 }, 345, 165, -4, 7), loopPoints({ x: 455, y: 710 }, 345, 165, -4, 7));
  assert.notEqual(rng(1)(), rng(2)());
});

test("loop runs past one full turn and stays near its ellipse", () => {
  const pts = loopPoints({ x: 0, y: 0 }, 100, 50, 0, 3);
  for (const p of pts) assert.ok(Math.abs(Math.hypot(p.x / 100, p.y / 50) - 1) < 0.12);
});

test("labels stay in the safe zone", () => {
  const c = clampBox({ x: 900, y: 200 }, 300, 100, [120, 888], [288, 1248]);
  assert.deepEqual(c, { x: 738, y: 338 });
});

test("no Math.random or clocks in gameshort sources", async () => {
  const { readdirSync, readFileSync } = await import("node:fs");
  const dir = new URL(".", import.meta.url);
  for (const f of readdirSync(dir)) {
    if (!/\.(ts|tsx)$/.test(f) || f.endsWith(".test.ts")) continue;
    const s = readFileSync(new URL(f, dir), "utf8");
    assert.ok(!/Math\.random\(|Date\.now\(|performance\.now\(/.test(s), f);
    assert.ok(!/#[0-9a-fA-F]{3,8}\b/.test(s), `hex colour literal in ${f}`);
  }
});

test("two marker colours and no third: red-orange and white, both with the dark halo", async () => {
  const { gs } = await import("./tokens.ts");
  const markers = Object.keys(gs.color).filter((k) => k.startsWith("marker"));
  assert.deepEqual(markers.sort(), ["marker", "marker_halo", "marker_white"]);
  assert.equal(gs.color.marker.toUpperCase(), "#FF5A36");
  assert.equal(gs.color.marker_white.toUpperCase(), "#FFFFFF");
  assert.equal(gs.color.marker_halo, "#000000");
  assert.equal(gs.note.halo_alpha, 0.72);
  assert.equal(gs.note.halo_ratio, 0.4);
  // strokes in the composition take only these tokens
  const { readFileSync } = await import("node:fs");
  const src = readFileSync(new URL("./GameShort.tsx", import.meta.url), "utf8");
  const used = new Set([...src.matchAll(/gs\.color\.(marker\w*)/g)].map((m) => m[1]));
  assert.deepEqual([...used].sort(), ["marker", "marker_halo", "marker_white"]);
});
