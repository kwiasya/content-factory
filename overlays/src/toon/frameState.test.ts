import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { frameState } from "./frameState.ts";
import { canonicalJson, sha256 } from "./hash.ts";
import type { Aspect, ToonTimeline } from "./timeline.ts";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const FULL = path.join(HERE, "../../../tests/fixtures/toon/full/timeline.json");
const STYLE = path.join(HERE, "../../../formats/cartoon/style.json");
const timeline = (): ToonTimeline => JSON.parse(fs.readFileSync(FULL, "utf8"));
const dp = JSON.parse(fs.readFileSync(STYLE, "utf8")).deadprint;

type Frame = { shot: string; aspect: Aspect; f: number };

const framesOf = (t: ToonTimeline): Frame[] =>
  t.shots.flatMap((s) =>
    (Object.keys(t.aspects) as Aspect[]).flatMap((aspect) =>
      Array.from({ length: s.dur_f + 2 * t.handles_f + 1 }, (_, k) => ({ shot: s.id, aspect, f: k - t.handles_f })),
    ),
  );

const shuffled = <T,>(xs: T[], seed: number): T[] => {
  const out = [...xs];
  let a = seed >>> 0;
  const next = () => {
    a = (a + 0x6d2b79f5) | 0;
    let r = Math.imul(a ^ (a >>> 15), 1 | a);
    r = (r + Math.imul(r ^ (r >>> 7), 61 | r)) ^ r;
    return ((r ^ (r >>> 14)) >>> 0) / 4294967296;
  };
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(next() * (i + 1));
    [out[i], out[j]] = [out[j], out[i]];
  }
  return out;
};

const withoutClocks = <T,>(run: () => T): T => {
  const saved = { random: Math.random, now: Date.now, perf: performance.now, Date: globalThis.Date };
  const boom = (what: string) => () => {
    throw new Error(`${what} called during frame evaluation`);
  };
  Math.random = boom("Math.random");
  const Clockless = function () {
    throw new Error("new Date called during frame evaluation");
  } as unknown as DateConstructor;
  Clockless.now = boom("Date.now");
  globalThis.Date = Clockless;
  performance.now = boom("performance.now");
  try {
    return run();
  } finally {
    Math.random = saved.random;
    globalThis.Date = saved.Date;
    Date.now = saved.now;
    performance.now = saved.perf;
  }
};

const evaluate = (t: ToonTimeline, frames: Frame[]): Map<string, string> => {
  const byId = new Map(t.shots.map((s) => [s.id, s]));
  return withoutClocks(() => {
    const out = new Map<string, string>();
    for (const fr of frames) out.set(`${fr.shot}|${fr.aspect}|${fr.f}`, canonicalJson(frameState(t, byId.get(fr.shot)!, fr.aspect, fr.f, dp)));
    return out;
  });
};

const digest = (states: Map<string, string>): string =>
  sha256([...states.keys()].sort().map((k) => `${k}\n${states.get(k)}`).join("\n"));

test("the frame state of every full-fixture Shot, aspect and frame is the same in order, shuffled and in another process, and never reads a clock or Math.random", () => {
  const t = timeline();
  const frames = framesOf(t);
  const inOrder = evaluate(t, frames);
  const reordered = evaluate(timeline(), shuffled(frames, 20261113));
  assert.equal(inOrder.size, frames.length);
  for (const [k, v] of inOrder) assert.equal(reordered.get(k), v, k);
  const script = [
    `import fs from "node:fs";`,
    `import { frameState } from ${JSON.stringify(path.join(HERE, "frameState.ts"))};`,
    `import { canonicalJson, sha256 } from ${JSON.stringify(path.join(HERE, "hash.ts"))};`,
    `const t = JSON.parse(fs.readFileSync(${JSON.stringify(FULL)}, "utf8"));`,
    `const dp = JSON.parse(fs.readFileSync(${JSON.stringify(STYLE)}, "utf8")).deadprint;`,
    `const rows = [];`,
    `for (const s of t.shots) for (const a of Object.keys(t.aspects)) for (let f = -t.handles_f; f <= s.dur_f + t.handles_f; f++) rows.push([s.id + "|" + a + "|" + f, canonicalJson(frameState(t, s, a, f, dp))]);`,
    `rows.sort((x, y) => (x[0] < y[0] ? -1 : x[0] > y[0] ? 1 : 0));`,
    `process.stdout.write(sha256(rows.map(([k, v]) => k + "\\n" + v).join("\\n")));`,
  ].join("\n");
  const other = execFileSync(process.execPath, ["--input-type=module", "-e", script], { encoding: "utf8" });
  assert.equal(other, digest(inOrder));
});

test("the frame state carries every input the picture is drawn from", () => {
  const t = timeline();
  const s02 = t.shots.find((s) => s.id === "s02")!;
  const st = frameState(t, s02, "9x16", 20, dp);
  assert.deepEqual(Object.keys(st).sort(), ["actors", "burst", "camera", "fm", "planes", "streaks"]);
  assert.deepEqual(Object.keys(st.planes).sort(), ["far", "fg", "mid", "sky", "stage"]);
  const far = st.planes.far!;
  assert.ok(far.items.length > 0 && "paint" in far.items[0] && "transform" in far.items[0]);
  assert.ok(Object.values(st.planes).some((p) => p.prims.length > 0));
  const withActor = t.shots.find((s) => s.actors.length > 0)!;
  const a = frameState(t, withActor, "9x16", 10, dp).actors[0];
  assert.deepEqual(Object.keys(a).sort(), ["blink", "breath", "state"]);
});

const sources = (dir: string): string[] =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) return e.name === "fixtures" ? [] : sources(p);
    return /\.tsx?$/.test(e.name) && !/\.test\.tsx?$/.test(e.name) ? [p] : [];
  });

test("no engine source reads a clock or an unseeded random", () => {
  const banned = /Math\.random\(|Date\.now\(|new Date\(|performance\.now\(|random\(null/;
  const hits = sources(HERE).flatMap((f) =>
    fs
      .readFileSync(f, "utf8")
      .split("\n")
      .flatMap((line, i) => (banned.test(line) ? [`${path.relative(HERE, f)}:${i + 1}`] : [])),
  );
  assert.deepEqual(hits, []);
});
