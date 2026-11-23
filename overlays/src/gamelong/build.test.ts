import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { test } from "node:test";
import { buildLongProps } from "./build.ts";
import { fixtureChapters, fixtureTokens, fixtureVo } from "./fixture.ts";
import { blackAt, chapterRanges, moveAt, onScreen, plateFrameAt } from "./geom.ts";
import { camCss, countAt, diagramCam, dimAt, fmtNum, growAt, pulseAt, staggerProg, subpaths } from "./motion.ts";
import { staticSpans } from "./lint.ts";
import { estVo } from "./fixture.ts";
import type { ChapterFile } from "./types.ts";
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
  assert.equal(w.warnings.filter((x) => /plate has/.test(x)).length, 1);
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

// ---------- v3: parts in spoken order, plain cuts, cards over slowed frames, corner tags ----------

// Spoken order 1 → 12 → 7 (the recap before the mirror), every boundary a plain cut, 12 and 7 open on cards.
const vo3 = estVo([
  { id: "c01.l01", text: "Six lies hide in this one level and here they are.", gap: 0 },
  { id: "c12.l01", text: "Walls rooms floors look-up and paint are done, one left.", gap: 2.5 },
  { id: "c07.l01", text: "Lie number six: the mirror is a hole in the wall.", gap: 2.5 },
  { id: "c07.l02", text: "Duke is drawn twice.", gap: 0.4 },
]);
const ix3 = indexVo(vo3);
const ch3 = (): ChapterFile[] => [
  { schema: "gamelong-chapter/1", chapter: 1, dip: null, part: { key: "intro" }, shots: [{ id: "ch01-a", from: "c01.l01", plate: "p/a.mp4" }] },
  {
    schema: "gamelong-chapter/1", chapter: 12, dip: null, part: { key: "recap", title: "recap" },
    shots: [{ id: "ch12-a", from: "c12.l01-0.25", plate: "p/b.mp4", anchors: { PIN_6: { x: 900, y: 400 } } }],
    cues: [{ id: "one", kind: "figure", anchor: "PIN_6", at: "c12.l01@one", until: "c07.l01-0.6", label: { en: "one left" } }],
  },
  {
    schema: "gamelong-chapter/1", chapter: 7, dip: null, part: { key: "lie6", title: "the mirror", order: 8 },
    card: { text: { en: "lie 6/6" }, title: { en: "the mirror" }, from: "c07.l01-1.9", until: "c07.l01-0.4", pin: "PIN_6" },
    corner_tag: { text: { en: "6/6 the mirror" }, from: "c07.l01-0.4", until: "c07.l01+3.6" },
    shots: [{ id: "ch07-a", from: "c07.l01-0.4", plate: "p/c.mp4" }, { id: "ch07-b", from: "c07.l02-0.25", plate: "p/d.mp4" }],
    quotes: [],
  },
];
const b3 = (over: Partial<Parameters<typeof buildLongProps>[0]> = {}) =>
  buildLongProps({ lang: "en", fps: 30, vo: vo3, clock: "t", provisional: true, chapters: ch3(), anchorRows: () => null, tokens: { ...fixtureTokens, cardSlow: 0.25, quoteFade: 0.25 },
    plate: () => ({ src: "x.mp4", kind: "video", frames: 0 }), strictPlates: false, ...over });

test("v3: chapters follow the spoken order, not their numbers; dip null is a plain cut on the first shot", () => {
  const { props } = b3();
  assert.deepEqual(props.chapters.map((c) => c.n), [1, 12, 7]);
  assert.deepEqual(props.dips, []);
  assert.equal(props.chapters[1].from_f, Math.round(resolveKey("c12.l01-0.25", ix3) * 30));
  assert.equal(props.chapters[2].from_f, Math.round(resolveKey("c07.l01-0.4", ix3) * 30));
  assert.equal(props.shots.find((s) => s.id === "ch12-a")!.to_f, props.chapters[2].from_f);
  assert.deepEqual(props.parts!.map((p) => p.key), ["intro", "recap", "lie6"]);
  assert.equal(props.parts![2].card_f, Math.round(resolveKey("c07.l01-1.9", ix3) * 30));
});

test("v3: a card slows the shot under it; plate frames and anchors follow the slowed clock", () => {
  const pre = b3().props.shots.find((s) => s.id === "ch12-a")!;
  const L = pre.to_f - pre.from_f;
  const rows = Array.from({ length: L }, (_, i) => ({ frame: i, points: { P: { x: i, y: 100 } } }));
  const ch = ch3();
  ch[1].cues = [{ id: "p", kind: "figure", anchor: "P", at: "c12.l01@one", until: "c07.l01-0.6", label: { en: "p" } }];
  const { props } = b3({ chapters: ch, plate: (s) => ({ src: s.plate!, kind: "video", frames: L }), anchorRows: (s) => (s.id === "ch12-a" ? rows : null), cardMap: { src: "m.png", size: [1920, 1080], pins: { PIN_6: [900, 400] } } });
  const sh = props.shots.find((s) => s.id === "ch12-a")!;
  const cardF = Math.round(resolveKey("c07.l01-1.9", ix3) * 30);
  assert.deepEqual(sh.slow, { from_f: cardF, k: 0.25 });
  assert.equal(plateFrameAt(sh, cardF - 1), cardF - 1 - sh.from_f);
  assert.equal(plateFrameAt(sh, cardF + 8), cardF - sh.from_f + 2);
  const a = props.anchors["ch12-a/P"];
  assert.ok("keys" in a);
  for (const k of a.keys) assert.equal(k[1], plateFrameAt(sh, k[0]));
  assert.equal(props.cards!.length, 1);
  // ch12-a is the trick map itself (its anchors carry PIN_6): the card skips the small map
  assert.equal(props.cards![0].pin, null);
  // ...and lights the plate's own pin itself (diagrams fade under a card)
  assert.deepEqual(props.cards![0].pinAt, { x: 900, y: 400 });
  const ch2 = ch3();
  ch2[1].shots[0].anchors = {};
  const c2 = b3({ chapters: ch2, cardMap: { src: "m.png", size: [1920, 1080], pins: { PIN_6: [900, 400] } } }).props.cards![0];
  assert.equal(c2.pin, "PIN_6");
  assert.equal(c2.pinAt, null);
  assert.equal(props.tags![0].until, resolveKey("c07.l01+3.6", ix3));
  assert.throws(() => b3({ cardMap: { src: "m.png", size: [1, 1], pins: {} } }), /no pin PIN_6/);
});

test("v3: a card longer than 2 s is refused", () => {
  const ch = ch3();
  ch[2].card!.from = "c07.l01-2.6";
  assert.throws(() => b3({ chapters: ch }), /longer than 2 s/);
});

test("v3: a quote whose fade ends just past a cut ends before it (N6)", () => {
  const vo = estVo([
    { id: "c01.l01", text: "One two three four five six seven eight.", gap: 0 },
    { id: "c01.q01", text: "A quote of some eight words or so here.", gap: 0.3 },
    { id: "c01.l02", text: "Next shot starts right here.", gap: 0.3 },
  ]);
  const chapters: ChapterFile[] = [{ schema: "gamelong-chapter/1", chapter: 1, shots: [{ id: "a", from: "c01.l01", plate: null }, { id: "b", from: "c01.l02-0.2", plate: null }], quotes: [{ line: "c01.q01", name: { en: "X" }, photo: null }] }];
  const { props, warnings } = buildLongProps({ lang: "en", fps: 30, vo, clock: "t", provisional: true, chapters, plate: () => null, anchorRows: () => null, tokens: { ...fixtureTokens, quoteFade: 0.25 } });
  const cut = props.shots[1].from_f / 30;
  assert.ok(props.quotes[0].to + 0.25 <= cut + 1e-9);
  assert.ok(warnings.some((w) => /quote c01.q01: ends/.test(w)));
});

test("v3: cuts inside a plate (shot cuts and anchor rows) count for the label rule (N10)", () => {
  const ch = ch3();
  ch[1].shots[0].cuts = ["c12.l01@floors"];
  ch[1].cues = [{ id: "x", kind: "figure", anchor: "PIN_6", at: "c12.l01@walls", until: "c12.l01@paint", label: { en: "x" } }];
  assert.throws(() => b3({ chapters: ch, strictPlates: true, plate: () => null }), /across the cut/);
  const ch2 = ch3();
  ch2[1].cues = ch[1].cues;
  const pre = b3().props.shots.find((s) => s.id === "ch12-a")!;
  const L = pre.to_f - pre.from_f;
  const mid = Math.round(resolveKey("c12.l01@floors", ix3) * 30) - pre.from_f;
  const rows = Array.from({ length: L }, (_, i) => ({ frame: i, points: {}, ...(i === mid ? { cut: true } : {}) }));
  const r = b3({ chapters: ch2, plate: (s) => ({ src: s.plate!, kind: "video", frames: L }), anchorRows: (s) => (s.id === "ch12-a" ? rows : null) });
  assert.ok(r.props.cuts!.some((t) => Math.abs(t - (pre.from_f + mid) / 30) < 1e-6));
  assert.ok(r.warnings.some((w) => /label rules: .*x is on across the cut/.test(w)));
});

test("v3: diagrams keep out of the caption band; plain black over 1 s is reported (N1, N3)", () => {
  const ch = ch3();
  ch[2].diagrams = [{ kind: "path", id: "low", from: "c07.l02", until: "c07.l02$", points: [[100, 500], [400, 905]] }];
  assert.throws(() => b3({ chapters: ch, strictPlates: true, plate: () => null }), /caption band/);
  // no captions drawn: the band is free, the path may reach into it
  assert.ok(b3({ chapters: ch, strictPlates: true, plate: () => null, showCaptions: false }).props.diagrams.some((d) => d.id === "low"));
  const { warnings } = b3({ plate: () => null });
  assert.ok(warnings.some((w) => /^black: frames/.test(w)));
});

test("showCaptions: on by default, off when asked; the caption data (vo) stays", () => {
  assert.equal(b3().props.showCaptions, true);
  const off = b3({ showCaptions: false }).props;
  assert.equal(off.showCaptions, false);
  assert.ok(off.vo.lines.length > 0);
});

test("badge: thumb from, pill and fade keys resolve; a box too small throws; the box bottom counts for the band", () => {
  const ch = ch3();
  ch[2].diagrams = [{ kind: "badge", id: "ask", from: "c07.l02", pill: "c07.l02@[2]", until: "c07.l02$", box: [1464, 72, 1824, 232], text: { en: "subscribe" } }];
  const d = b3({ chapters: ch }).props.diagrams.find((x) => x.id === "ask")!;
  assert.equal(d.kind, "badge");
  if (d.kind !== "badge") return;
  assert.ok(d.from < d.pill && d.pill < d.until);
  assert.equal(d.write_s, 0.35);
  assert.equal(d.fade_s, 0.25);
  ch[2].diagrams = [{ kind: "badge", id: "tiny", from: "c07.l02", pill: "c07.l02", until: "c07.l02$", box: [0, 0, 100, 50], text: { en: "x" } }];
  assert.throws(() => b3({ chapters: ch }), /too small/);
  ch[2].diagrams = [{ kind: "badge", id: "low", from: "c07.l02", pill: "c07.l02", until: "c07.l02$", box: [1464, 800, 1824, 960], text: { en: "x" } }];
  assert.throws(() => b3({ chapters: ch, strictPlates: true, plate: () => null }), /caption band/);
});

test("tail: tailBlack 0 ends the video on the last chapter's end", () => {
  const { props } = buildLongProps({ ...base, tokens: { ...fixtureTokens, tailBlack: 0 } });
  assert.equal(props.durationInFrames, props.blackFrom_f);
});

test("cta: the ask's clicks resolve on their words, bell after subscribe, out before until; its events go to the props", () => {
  const ch = ch3();
  ch[2].diagrams = [{ kind: "cta", id: "ask", from: "c07.l01", like: "c07.l01@number", sub: "c07.l01@mirror", until: "c07.l02-0.3" }];
  const { props } = b3({ chapters: ch, tokens: { ...fixtureTokens, cta: { cx: 960, cy: 775, pop_s: 0.1, out_s: 0.35 } } });
  const d = props.diagrams.find((x) => x.id === "ask")!;
  assert.equal(d.kind, "cta");
  if (d.kind !== "cta") return;
  assert.ok(d.from < d.like && d.like < d.sub && d.sub < d.bell && d.bell < d.out && d.out < d.until);
  assert.deepEqual(props.events!.map((e) => e.name), ["pop", "like_click", "sub_click", "bell", "out"]);
  assert.equal(props.events![1].t, d.like);
  ch[2].diagrams = [{ kind: "cta", id: "bad", from: "c07.l01@mirror", like: "c07.l01@number", sub: "c07.l01@mirror", until: "c07.l02-0.3" }];
  assert.throws(() => b3({ chapters: ch }), /needs from/);
});

test("build: a shot's honesty mark and its framed inset resolve to frames inside the shot", () => {
  const chapters = fixtureChapters.map((c, i) => (i ? c : { ...c, shots: c.shots.map((s, j) => (j === 1 ? { ...s, mark: "render" as const, inset: { src: "plates/real/x.mp4", box: [960, 440, 1160] as [number, number, number], from: "c10.l03", in_s: 0.5 } } : s)) }));
  const { props } = buildLongProps({ ...base, chapters });
  const sh = props.shots[1];
  assert.equal(sh.mark, "render");
  assert.equal(props.shots[0].mark, null);
  assert.deepEqual(sh.inset, { src: "plates/real/x.mp4", box: [960, 440, 1160, 653], from_f: sh.from_f, to_f: sh.to_f, in_f: 15, frames: null, push: 1.06, mark: "real" });
  const bad = fixtureChapters.map((c, i) => (i ? c : { ...c, shots: c.shots.map((s, j) => (j === 1 ? { ...s, inset: { src: "x.mp4", box: [960, 440, 1160] as [number, number, number], from: "c10.l01" } } : s)) }));
  assert.throws(() => buildLongProps({ ...base, chapters: bad }), /inset frames .* lie outside the shot/);
});

test("a plate slowed under a part card blends the next frame in instead of repeating one", async () => {
  const { plateFrameAt, plateBlendAt } = await import("./geom.ts");
  const sh = { from_f: 0, plate: { src: "p.mp4", kind: "video" as const, frames: 100, rate: 1 }, slow: { from_f: 10, k: 0.25 } };
  assert.equal(plateBlendAt(sh, 5), null);
  const seen = new Set<string>();
  for (let f = 10; f < 30; f++) {
    const a = plateFrameAt(sh, f), b = plateBlendAt(sh, f);
    const key = `${a}:${b ? b.w : 0}`;
    assert.ok(!seen.has(key), `frame ${f} repeats ${key}`);
    seen.add(key);
    if (b) { assert.equal(b.next, a + 1); assert.ok(b.w > 0 && b.w < 1); }
  }
  assert.equal(plateBlendAt({ ...sh, plate: { ...sh.plate, frames: 12 } }, 60), null);
});

test("writer chapters: shot mark and dim, quote words and year, writer diagrams and end reach the props", async () => {
  const { fromWriter } = await import("./writer.ts");
  const c10 = fromWriter({
    schema: "duke-build-long/cues-v2", chapter: 10, dip_in: null,
    shots: [
      { id: "w1", from: "c10.l01", to: "c10.l02$", plate: null, mark: "real" },
      { id: "w2", from: "c10.l03", to: "c10.l03$", plate: null, mark: null, dim: 0.5 },
    ],
    quotes: [{ line: "c10.q01", name: { en: "Ken Silverman" }, photo: null, waveform: false, words: false, year: 1996 }],
    cues: [],
    diagrams: [{ kind: "cta", id: "cta", shot: "w1", from: "c10.l02", like: "c10.l02@shortened", sub: "c10.l02@Build", until: "c10.l02$+1.6" }],
  }, [{ schema: "gamelong-overlay/1", chapter: 10, owner: "MG", shots: { w2: { dim: 0.6 } }, diagrams: [{ kind: "path", id: "p", from: "c10.l03", until: "c10.l03$", points: [[100, 100], [200, 200]] }] }], false);
  const c11 = fromWriter({ schema: "duke-build-long/cues-v2", chapter: 11, dip_in: null, shots: [{ id: "w3", from: "c11.l01", to: "c11.l01$", plate: null, mark: "render" }], quotes: [], cues: [], end: "c11.l02$+0.8" }, [], true);
  assert.deepEqual(c10.shots.map((s) => [s.id, s.mark, s.dim]), [["w1", "real", undefined], ["w2", null, 0.6]]);
  assert.deepEqual(c10.diagrams!.map((d) => d.id), ["cta", "p"]);
  assert.equal(c11.end, "c11.l02$+0.8");
  const { props } = buildLongProps({ ...base, chapters: [c10, c11] });
  assert.deepEqual(props.shots.map((s) => s.mark), ["real", null, "render"]);
  const q = props.quotes[0];
  assert.equal(q.words, false);
  assert.equal(q.year, 1996);
  assert.deepEqual(props.diagrams.map((d) => d.kind).sort(), ["cta", "path"]);
  assert.ok((props.events ?? []).length > 0, "the cta's events reach the props");
});

test("a flat image diagram keeps flat and its declared bottom passes the caption-band check", () => {
  const ch: ChapterFile = {
    schema: "gamelong-chapter/1", chapter: 10,
    shots: [{ id: "f1", from: "c10.l01", plate: null }],
    diagrams: [{ kind: "image", id: "ov", from: "c10.l01@Ken", until: "c10.l02$", src: "plates/diagrams/x-ov.png", x: 960, y: 540, h: 1080, w: 1920, flat: true, bottom: 820 }],
  };
  const { props } = buildLongProps({ ...base, chapters: [ch, { schema: "gamelong-chapter/1", chapter: 11, shots: [{ id: "f2", from: "c11.l01", plate: null }] }], strictPlates: true });
  const d = props.diagrams[0] as { flat?: boolean; bottom?: number | null };
  assert.equal(d.flat, true);
  assert.equal(d.bottom, 820);
  assert.throws(() => buildLongProps({ ...base, chapters: [{ ...ch, diagrams: [{ ...ch.diagrams![0], bottom: undefined } as never] }], strictPlates: true }), /caption band/);
});

test("an overlay retimes or drops a writer diagram by id, and names only diagrams that exist", async () => {
  const { fromWriter } = await import("./writer.ts");
  const w = { schema: "duke-build-long/cues-v2" as const, chapter: 10, dip_in: null, shots: [{ id: "w1", from: "c10.l01", to: "c10.l03$", plate: null }], quotes: [], cues: [],
    diagrams: [{ kind: "path" as const, id: "p1", from: "c10.l01", until: "c10.l02$", points: [[1, 2], [3, 4]] as [number, number][] }, { kind: "path" as const, id: "p2", from: "c10.l01", until: "c10.l02$", points: [[1, 2], [3, 4]] as [number, number][] }] };
  const c = fromWriter(w, [{ schema: "gamelong-overlay/1", chapter: 10, owner: "MG", diagram_patches: { p1: { until: "c10.l02$-0.2" }, p2: { drop: true } } }], false);
  assert.deepEqual(c.diagrams!.map((d) => [d.id, d.until]), [["p1", "c10.l02$-0.2"]]);
  assert.throws(() => fromWriter(w, [{ schema: "gamelong-overlay/1", chapter: 10, diagram_patches: { nope: { drop: true } } }], false), /no writer diagram nope/);
});

// ---------- v2 rework: marks off, moves on video plates, diagrams on the move, motion primitives, static lint ----------

test("marks: on by default; showMarks false drops every corner icon (shots and insets) and says so", () => {
  const ch = ch3();
  ch[0].shots[0].mark = "real";
  assert.equal(b3({ chapters: ch }).props.shots[0].mark, "real");
  assert.equal(b3({ chapters: ch }).props.showMarks, true);
  const off = b3({ chapters: ch, showMarks: false }).props;
  assert.equal(off.showMarks, false);
  assert.ok(off.shots.every((s) => s.mark === null && (!s.inset || s.inset.mark === null)));
});

test("move: a video plate takes centre/zoom keys too, and its per-frame anchors ride the camera", () => {
  const pre = b3().props.shots.find((s) => s.id === "ch12-a")!;
  const L = pre.to_f - pre.from_f;
  const rows = Array.from({ length: L }, (_, i) => ({ frame: i, points: { P: { x: 800, y: 300 } } }));
  const ch = ch3();
  ch[1].shots[0].move = [{ at: "c12.l01" }, { at: "c12.l01$", x: 800, y: 300, zoom: 1.25 }];
  ch[1].cues = [{ id: "p", kind: "figure", anchor: "P", at: "c12.l01@one", until: "c12.l01$", label: { en: "p" } }];
  const { props } = b3({ chapters: ch, plate: (s) => ({ src: s.plate!, kind: "video", frames: L }), anchorRows: (s) => (s.id === "ch12-a" ? rows : null) });
  const sh = props.shots.find((s) => s.id === "ch12-a")!;
  assert.equal(sh.plate!.kind, "video");
  assert.ok(sh.move && sh.move.length === 2 && sh.move[1][3] === 1.25);
  const a = props.anchors["ch12-a/P"];
  assert.ok("keys" in a);
  const [f, x, y] = a.keys[Math.floor(a.keys.length / 2)];
  const exp = onScreen({ x: 800, y: 300 }, moveAt(sh.move, f));
  assert.ok(Math.abs(x - exp.x) < 0.01 && Math.abs(y - exp.y) < 0.01);
});

test("diagrams on a moving shot carry the shot and follow its camera; fixed ones stay on screen", () => {
  const ch = ch3();
  ch[1].shots[0].move = [{ at: "c12.l01" }, { at: "c12.l01$", x: 700, y: 400, zoom: 1.5 }];
  ch[1].diagrams = [
    { kind: "path", id: "on", from: "c12.l01", until: "c12.l01$", d: "M100 100 L200 200" },
    { kind: "path", id: "pinned", from: "c12.l01", until: "c12.l01$", d: "M100 100 L200 200", fixed: true },
  ];
  const { props } = b3({ chapters: ch });
  const on = props.diagrams.find((d) => d.id === "on")!;
  const pinned = props.diagrams.find((d) => d.id === "pinned")!;
  assert.equal(on.shot, "ch12-a");
  const sh = props.shots.find((s) => s.id === "ch12-a")!;
  const f = Math.round(((on.from + on.until) / 2) * 30);
  assert.deepEqual(diagramCam(props.shots, on, f), moveAt(sh.move, f));
  assert.equal(diagramCam(props.shots, pinned, f), null);
  assert.deepEqual(camCss(moveAt(sh.move, f)), { transformOrigin: "0 0", translate: `${960 - moveAt(sh.move, f).x * moveAt(sh.move, f).zoom}px ${540 - moveAt(sh.move, f).y * moveAt(sh.move, f).zoom}px`, scale: String(moveAt(sh.move, f).zoom) });
});

test("motion primitives: numbers with commas, eased counts, bar growth, pulses, staggered path reveal", () => {
  assert.equal(fmtNum(1028), "1,028");
  assert.equal(fmtNum(6633), "6,633");
  assert.equal(fmtNum(200000), "200,000");
  assert.equal(fmtNum(42), "42");
  assert.equal(countAt(0, 1, 0.8, 6633), 0);
  assert.equal(countAt(1.8, 1, 0.8, 6633), 6633);
  const mid = countAt(1.4, 1, 0.8, 6633);
  assert.ok(mid > 0 && mid < 6633 && Number.isInteger(mid));
  assert.equal(growAt(0.5, 1, 0.8), 0);
  assert.equal(growAt(2, 1, 0.8), 1);
  assert.ok(growAt(1.4, 1, 0.8) > 0.4 && growAt(1.4, 1, 0.8) < 0.6);
  assert.deepEqual(pulseAt(0.5, [1], 0.6), null);
  const p = pulseAt(1.3, [1], 0.6)!;
  assert.ok(p.scale > 1 && p.alpha > 0 && p.alpha < 1);
  assert.equal(pulseAt(2, [1], 0.6), null);
  assert.ok(pulseAt(2.1, [1, 2], 0.6)!.alpha > 0);
  assert.deepEqual(subpaths("M0 0 L1 1 M5 5 L6 6 m1 1 l2 2"), ["M0 0 L1 1", "M5 5 L6 6 m1 1 l2 2"]);
  const st = staggerProg(1.3, 1, 0.4, 0.2, 3);
  assert.equal(st.length, 3);
  assert.ok(st[0] > st[1] && st[1] > st[2] && st[2] === 0);
  assert.deepEqual(staggerProg(9, 1, 0.4, 0.2, 3), [1, 1, 1]);
});

test("bars, counter and pulse diagrams resolve their keys; bars scale to the largest value", () => {
  const ch = ch3();
  ch[2].diagrams = [
    { kind: "bars", id: "b", from: "c07.l02", until: "c07.l02$", x: 300, y: 300, w: 1200, h: 300, bars: [{ at: "c07.l02", value: 1028, label: { en: "through" } }, { at: "c07.l02@twice", value: 6633, label: { en: "in the wall" }, color: "white" }] },
    { kind: "counter", id: "n", from: "c07.l02", until: "c07.l02$", x: 960, y: 500, value: 1055 },
    { kind: "pulse", id: "p", from: "c07.l02", until: "c07.l02$", x: 400, y: 400, every_s: 0.8 },
  ];
  const ds = b3({ chapters: ch }).props.diagrams;
  const b = ds.find((d) => d.id === "b")!;
  assert.equal(b.kind, "bars");
  if (b.kind !== "bars") return;
  assert.equal(b.max, 6633);
  assert.equal(b.grow_s, 0.8);
  assert.ok(b.bars[1].at > b.bars[0].at);
  assert.equal(b.bars[0].color, "marker");
  const n = ds.find((d) => d.id === "n")!;
  assert.ok(n.kind === "counter" && n.count_s === 0.8 && n.start === 0);
  const pl = ds.find((d) => d.id === "p")!;
  assert.ok(pl.kind === "pulse" && pl.keys.length > 1 && pl.keys[0] === pl.from);
  ch[2].diagrams = [{ kind: "bars", id: "neg", from: "c07.l02", until: "c07.l02$", x: 0, y: 0, w: 10, h: 10, bars: [{ at: "c07.l02", value: -1 }] }];
  assert.throws(() => b3({ chapters: ch }), /bar values/);
});

test("static lint: a span with no change over 3.5 s is reported (a still without a move is not: liveliness comes from content, author 11-23); quotes and the end screen are exempt", () => {
  const vo = estVo([
    { id: "c01.l01", text: "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen", gap: 0 },
    { id: "c01.l02", text: "a b c d e f g h i j k l m n o p q", gap: 0.2 },
  ]);
  const chs: ChapterFile[] = [{ schema: "gamelong-chapter/1", chapter: 1, dip: null, shots: [
    { id: "still", from: "c01.l01", plate: "p/a.png" },
    { id: "video", from: "c01.l02", plate: "p/b.mp4" },
    { id: "end", from: "c01.l02@m", plate: "p/c.png" },
  ] }];
  const r = buildLongProps({ lang: "en", fps: 30, vo, clock: "t", provisional: true, chapters: chs, anchorRows: () => null, tokens: fixtureTokens, strictPlates: false,
    plate: (s) => (s.plate!.endsWith(".png") ? { src: s.plate!, kind: "image", frames: null } : { src: s.plate!, kind: "video", frames: 0 }) });
  const st = r.warnings.filter((w) => w.startsWith("static:"));
  assert.ok(!st.some((w) => /without a move/.test(w)), "a still is not a warning by itself");
  assert.ok(st.some((w) => /no change for/.test(w)));
  const spans = staticSpans(r.props, { gapS: 3.5 });
  assert.ok(spans.length >= 1);
  const vid = r.props.shots.find((s) => s.id === "video")!;
  assert.ok(spans.every((s) => s.to_f <= vid.from_f + 1 || s.from_f >= vid.to_f), "a video plate is change");
});

test("a card over a moving trick-map plate lights the pin where the camera has put it", () => {
  const ch = ch3();
  ch[1].shots[0].move = [{ at: "c12.l01" }, { at: "c07.l01-1.9", x: 900, y: 400, zoom: 1.2 }];
  const { props } = b3({ chapters: ch, cardMap: { src: "m.png", size: [1920, 1080], pins: { PIN_6: [900, 400] } } });
  const sh = props.shots.find((s) => s.id === "ch12-a")!;
  const c = props.cards![0];
  const exp = onScreen({ x: 900, y: 400 }, moveAt(sh.move, Math.round(c.from * 30)));
  assert.ok(c.pinAt && Math.abs(c.pinAt.x - exp.x) < 0.01 && Math.abs(c.pinAt.y - exp.y) < 0.01);
  assert.ok(Math.abs(c.pinAt.x - 960) < 0.01, "the camera centred the pin");
});

test("an image or pulse diagram with an anchor rides the plate's per-frame point; x, y are the offset from it", () => {
  const ch = structuredClone(fixtureChapters);
  ch[1].shots[0] = { id: "c11s01", from: "c11.l01", plate: "plates/shots/c11s01.mp4" };
  const sh = buildLongProps(base).props.shots[2];
  const L = sh.to_f - sh.from_f;
  const rows = Array.from({ length: L }, (_, i) => ({ frame: i, space: [3840, 2160], points: { CAM: { x: 2 * i, y: 100 } } }));
  ch[1].diagrams = [
    { kind: "image", id: "skull", from: "c11.l01", until: "c11.l01$", src: "i.png", x: 10, y: -20, h: 60, anchor: "CAM" },
    { kind: "pulse", id: "dot", from: "c11.l01", until: "c11.l01$", x: 0, y: 0, anchor: "CAM" },
  ];
  const { props } = buildLongProps({ ...base, chapters: ch, plate: () => ({ src: "x.mp4", kind: "video", frames: L }), anchorRows: () => rows });
  for (const id of ["skull", "dot"]) {
    const d = props.diagrams.find((x) => x.id === id)!;
    assert.ok((d.kind === "image" || d.kind === "pulse") && d.anchor === "c11s01/CAM");
  }
  const a = props.anchors["c11s01/CAM"];
  assert.ok("keys" in a && a.keys.length > 10);
  if ("keys" in a) for (const k of a.keys) assert.deepEqual(k, [k[0], k[0] - sh.from_f, 50]);
  ch[1].diagrams = [{ kind: "image", id: "bad", from: "c11.l01", until: "c11.l01$", src: "i.png", x: 0, y: 0, h: 60, anchor: "NOPE" }];
  assert.throws(() => buildLongProps({ ...base, chapters: ch, plate: () => ({ src: "x.mp4", kind: "video", frames: L }), anchorRows: () => rows }), /NOPE/);
});

test("an image diagram carries pop and drift through to the props (scale-in on enter, a slow slide over its life)", () => {
  const ch = ch3();
  ch[2].diagrams = [
    { kind: "image", id: "card", from: "c07.l02", until: "c07.l02$", src: "c.png", x: 960, y: 500, w: 660, h: 470, pop: true, drift: [24, -12] },
    { kind: "image", id: "plain", from: "c07.l02", until: "c07.l02$", src: "c.png", x: 960, y: 500, h: 100 },
  ];
  const ds = b3({ chapters: ch }).props.diagrams;
  const c = ds.find((d) => d.id === "card")!;
  assert.ok(c.kind === "image" && c.pop === true && c.drift?.[0] === 24 && c.drift?.[1] === -12);
  const p = ds.find((d) => d.id === "plain")!;
  assert.ok(p.kind === "image" && !p.pop && !p.drift);
});

test("a shot's dim_ramp eases its dim in-out from the key and holds; a ramp outside the shot throws", () => {
  const ch = (r: { at: string; to: number; over_s?: number }): ChapterFile => ({
    schema: "gamelong-chapter/1", chapter: 10, shots: [{ id: "e1", from: "c10.l01", plate: null, dim: 0.1, dim_ramp: r }],
  });
  const tail: ChapterFile = { schema: "gamelong-chapter/1", chapter: 11, shots: [{ id: "e2", from: "c11.l01", plate: null }] };
  const { props } = buildLongProps({ ...base, chapters: [ch({ at: "c10.l02", to: 0.35 }), tail] });
  const sh = props.shots[0], r = sh.dimRamp!;
  assert.equal(r.to_f - r.from_f, 30);
  assert.equal(dimAt(sh, r.from_f - 5), 0.1);
  assert.ok(Math.abs(dimAt(sh, r.from_f + 15) - 0.225) < 1e-9, "half way at the ramp's middle");
  assert.ok(dimAt(sh, r.from_f + 1) - 0.1 < 0.002, "eases in: no visible step on the first frame");
  assert.equal(dimAt(sh, r.to_f + 40), 0.35);
  assert.equal(dimAt({ dim: 0.2, dimRamp: null }, 99), 0.2);
  assert.throws(() => buildLongProps({ ...base, chapters: [ch({ at: "c11.l01", to: 0.35 }), tail] }), /dim_ramp starts/);
});
