import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { test } from "node:test";
import { buildLongProps } from "./build.ts";
import { fixtureChapters, fixtureTokens, fixtureVo } from "./fixture.ts";
import { blackAt, chapterRanges, moveAt, onScreen } from "./geom.ts";
import { indexVo, parseKey, resolveKey } from "./keys.ts";

const ix = indexVo(fixtureVo);
const base = { lang: "en" as const, fps: 30, vo: fixtureVo, clock: "fixture", provisional: true, chapters: fixtureChapters, plate: () => null, anchorRows: () => null, tokens: fixtureTokens };

test("keys: string forms", () => {
  assert.deepEqual(parseKey("c03.l02"), { line: "c03.l02" });
  assert.deepEqual(parseKey("c03.l02$"), { line: "c03.l02", at: "end" });
  assert.deepEqual(parseKey("c03.l02@Real#2~e+0.3"), { line: "c03.l02", word: "Real", nth: 2, edge: "e", dt: 0.3 });
  assert.deepEqual(parseKey("c03.l02@[3]-0.2"), { line: "c03.l02", word: 3, dt: -0.2 });
  assert.deepEqual(parseKey("c03.l02@1993"), { line: "c03.l02", word: "1993" });
  assert.deepEqual(parseKey("c03.l02@re-measured"), { line: "c03.l02", word: "re-measured" });
  assert.deepEqual(parseKey("c03.l02$+1.2"), { line: "c03.l02", at: "end", dt: 1.2 });
});

test("keys: resolve against the VO, punctuation and case ignored", () => {
  const l1 = fixtureVo.lines[0];
  assert.equal(resolveKey("c10.l01", ix), l1.words[0].s);
  assert.equal(resolveKey("c10.l01$", ix), l1.words[l1.words.length - 1].e);
  assert.equal(resolveKey("c10.l01@CONSTRUCTION", ix), l1.words[9].s);
  assert.equal(resolveKey("c10.l01@construction~e", ix), l1.words[9].e);
  assert.equal(resolveKey({ line: "c10.l01", word: 2, dt: 0.1 }, ix), Math.round((l1.words[2].s + 0.1) * 1000) / 1000);
  assert.throws(() => resolveKey("c10.l01@missing", ix), /occurs 0×/);
  assert.throws(() => resolveKey("c99.l01", ix), /no line c99.l01/);
});

test("build: chapters, dips, shots, tail", () => {
  const { props } = buildLongProps(base);
  assert.deepEqual(props.chapters.map((c) => c.n), [10, 11]);
  assert.equal(props.dips.length, 1);
  const c10end = Math.max(...fixtureVo.lines.filter((l) => l.id.startsWith("c10.")).map((l) => l.end));
  const c11start = fixtureVo.lines.find((l) => l.id === "c11.l01")!.start;
  assert.equal(props.dips[0], Math.round(((c10end + c11start) / 2) * 30));
  assert.equal(props.shots[0].from_f, 0);
  assert.equal(props.shots[1].from_f, Math.round(resolveKey("c10.l03", ix) * 30));
  assert.equal(props.shots[1].to_f, props.dips[0]);
  assert.equal(props.shots[2].to_f, props.blackFrom_f);
  assert.equal(props.blackFrom_f, Math.round((resolveKey("c11.l02$", ix) + 0.8) * 30));
  assert.equal(props.durationInFrames, props.blackFrom_f + 60);
  assert.deepEqual(chapterRanges(props.chapters, props.durationInFrames).map((r) => r.frames), [`0-${props.dips[0] - 1}`, `${props.dips[0]}-${props.durationInFrames - 1}`]);
});

test("build: cues get seconds and shot-scoped anchors; quotes the line plus pads", () => {
  const { props } = buildLongProps(base);
  const ken = props.cues.find((c) => c.id === "ken")!;
  assert.equal(ken.anchor, "c10s01/KEN");
  assert.deepEqual(props.anchors["c10s01/KEN"], { x: 960, y: 300 });
  assert.equal(ken.at, resolveKey("c10.l01@Ken", ix));
  const q = props.quotes[0];
  assert.equal(q.from, Math.round((resolveKey("c10.q01", ix) - 0.3) * 1000) / 1000);
  assert.equal(props.diagrams.length, 3);
  const tl = props.diagrams[0];
  assert.ok(tl.kind === "timeline" && Math.abs(tl.ticks[0].x - (220 + (2 / 6) * 1480)) < 1e-6);
});

test("build: a label across a cut is refused", () => {
  const ch = structuredClone(fixtureChapters);
  ch[0].cues![0].until = "c10.l03$";
  assert.throws(() => buildLongProps({ ...base, chapters: ch }), /across the cut/);
  // A loose build only warns (the composition re-checks the rule over its own frames).
  const w = buildLongProps({ ...base, strictPlates: false, chapters: ch });
  assert.ok(w.warnings.some((x) => /label rules: .*across the cut/.test(x)));
});

test("build: a video plate fits by rate within the tolerance, else it is refused (or warned)", () => {
  const ch = structuredClone(fixtureChapters);
  ch[1].shots[0].plate = "plates/shots/c11s01.mp4";
  const len = (n: number) => buildLongProps({ ...base, chapters: ch, plate: () => ({ src: "x.mp4", kind: "video", frames: n }), anchorRows: () => [{ frame: 0, points: { CAM: { x: 1, y: 2 } } }] });
  const sh = buildLongProps(base).props.shots[2];
  const L = sh.to_f - sh.from_f;
  assert.ok(Math.abs(len(Math.round(L * 1.05)).props.shots[2].plate!.rate! - 1.05) < 0.01);
  assert.throws(() => len(Math.round(L * 1.2)), /re-render the plate/);
  const w = buildLongProps({ ...base, strictPlates: false, chapters: ch, plate: () => ({ src: "x.mp4", kind: "video", frames: L * 2 }), anchorRows: () => null });
  assert.equal(w.warnings.length, 1);
});

test("build: anchors from plate rows follow the plate frame", () => {
  const ch = structuredClone(fixtureChapters);
  ch[1].shots[0] = { id: "c11s01", from: "c11.l01", plate: "plates/shots/c11s01.mp4" };
  const sh = buildLongProps(base).props.shots[2];
  const L = sh.to_f - sh.from_f;
  const rows = Array.from({ length: L }, (_, i) => ({ frame: i, space: [3840, 2160], points: { CAM: { x: 2 * i, y: 100 } } }));
  const { props } = buildLongProps({ ...base, chapters: ch, plate: () => ({ src: "x.mp4", kind: "video", frames: L }), anchorRows: () => rows });
  const a = props.anchors["c11s01/CAM"];
  assert.ok("keys" in a);
  assert.ok(a.keys.length > 10);
  for (const k of a.keys) assert.deepEqual(k, [k[0], k[0] - sh.from_f, 50]);
});

test("geom: still camera, dips and tail", () => {
  const mv: [number, number, number, number][] = [[0, 960, 540, 1], [30, 960, 540, 2]];
  assert.equal(moveAt(mv, 15).zoom, 1.5);
  assert.deepEqual(onScreen({ x: 1060, y: 540 }, moveAt(mv, 30)), { x: 1160, y: 540 });
  assert.equal(blackAt(99, [100], 15, 1000), 1);
  assert.equal(blackAt(100, [100], 15, 1000), 1);
  assert.equal(blackAt(80, [100], 15, 1000), 0);
  assert.equal(blackAt(1000, [], 15, 1000), 1);
});

test("no hex colour literal in src/gamelong outside tests", () => {
  const dir = new URL(".", import.meta.url).pathname;
  for (const f of readdirSync(dir)) {
    if (!/\.(ts|tsx|json)$/.test(f) || f.endsWith(".test.ts")) continue;
    assert.doesNotMatch(readFileSync(dir + f, "utf8"), /#[0-9a-fA-F]{3,8}\b(?!["\w])/, f);
  }
});
