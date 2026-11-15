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
