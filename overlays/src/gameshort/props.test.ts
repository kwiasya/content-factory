import assert from "node:assert/strict";
import { test } from "node:test";
import type { AnchorRow } from "./anchors.ts";
import { buildProps, cueFrames, keepOutFrom, mergeSwaps, withCaptionTimes } from "./props.ts";
import { OPTIONAL_PROPS, type Cue } from "./types.ts";

const rows: AnchorRow[] = Array.from({ length: 300 }, (_, f) => ({ frame: f, points: { CA: { x: 400 + f, y: 700, ok: true } } }));
const cue: Cue = { id: "n", kind: "figure", anchor: "CA", at: 2.0, until: 3.0, label: { en: "×½" } };
const vo = { lines: [{ id: "l1", text: "Hi there.", start: 1, end: 2, words: [{ w: "Hi", s: 1, e: 1.3 }, { w: "there.", s: 1.4, e: 2 }] }], audio: "gs-media/x/mix.wav" };

test("cueFrames covers the note from its first drawn frame to the end of its fade", () => {
  assert.deepEqual(cueFrames(cue, 30, 0.2, 299), { from: 59, to: 97 });
});

test("buildProps keys the cue's anchor over its life and carries the rest through", () => {
  const p = buildProps({
    lang: "en", fps: 30, durationInFrames: 300, fragment: { cues: [cue], title: { from: 0.5, to: 2, text: { en: "T" } } },
    vo, rows, noteFade: 0.2, plate: { src: "gs-media/x/scene.mp4", kind: "video" }, cuts: [8, 4],
  });
  const a = p.anchors.CA;
  assert.ok("keys" in a);
  assert.equal(a.keys.length, 97 - 59 + 1);
  assert.deepEqual(a.keys[0], [59, 459, 700]);
  assert.deepEqual(p.cuts, [4, 8]);
  assert.equal(p.vo.en?.audio, "gs-media/x/mix.wav");
  assert.equal(p.title?.text.en, "T");
  assert.equal(p.music, null);
  // every optional field is present, so the Studio's defaults can never fill one in
  for (const k of OPTIONAL_PROPS) assert.ok(k in p, k);
  assert.equal(p.question, null);
});

test("buildProps refuses anchors of another length", () => {
  assert.throws(() => buildProps({ lang: "en", fps: 30, durationInFrames: 299, fragment: { cues: [] }, vo, rows, noteFade: 0.2, plate: { src: "s", kind: "video" } }), /300 rows/);
});

test("caption times replace word s/e only and must match the vo word for word", () => {
  const cap = { lines: [{ ...vo.lines[0], words: [{ w: "Hi", s: 0.95, e: 1.25 }, { w: "there.", s: 1.36, e: 1.9 }] }] };
  const out = withCaptionTimes(vo, cap);
  assert.deepEqual(out.lines[0].words, cap.lines[0].words);
  assert.equal(out.lines[0].end, 2);
  assert.equal(out.audio, vo.audio);
  assert.equal(vo.lines[0].words[0].s, 1);
  const p = buildProps({ lang: "en", fps: 30, durationInFrames: 300, fragment: { cues: [] }, vo, captions: cap, rows, noteFade: 0.2, plate: { src: "s", kind: "video" } });
  assert.equal(p.vo.en?.lines[0].words[1].s, 1.36);
  const wrong = { lines: [{ ...vo.lines[0], words: [{ w: "Hello", s: 1, e: 1.2 }, { w: "there.", s: 1.4, e: 2 }] }] };
  assert.throws(() => withCaptionTimes(vo, wrong), /word 0 is "Hi", its caption time is for "Hello"/);
  assert.throws(() => withCaptionTimes(vo, { lines: [{ ...vo.lines[0], id: "l9" }] }), /no line l1/);
});

test("touching cues on one anchor become one label whose text steps in place", () => {
  const base = { kind: "figure" as const, anchor: "PLOT", label_dx: -240, label_dy: -190, seed: 9 };
  const cues: Cue[] = [
    { ...base, id: "plot-odds-2", at: 69.106, until: 71.474, label: { en: "1 in 6" } },
    { ...base, id: "plot-odds-1", at: 62.2, until: 69.106, label: { en: "1 in 3" } },
    { ...base, id: "plot-odds-3", at: 71.474, until: 72.054, label: { en: "1 in 3" } },
    { id: "other", kind: "figure", anchor: "CA", at: 70, until: 71, label: { en: "x" } },
  ];
  const m = mergeSwaps(cues);
  assert.equal(m.length, 2);
  const plot = m.find((c) => c.anchor === "PLOT")!;
  assert.equal(plot.id, "plot-odds");
  assert.equal(plot.at, 62.2);
  assert.equal(plot.until, 72.054);
  assert.equal(plot.label?.en, "1 in 3");
  assert.deepEqual(plot.steps, [{ at: 69.106, label: { en: "1 in 6" } }, { at: 71.474, label: { en: "1 in 3" } }]);
  // a gap, another placement or another anchor keeps cues apart
  assert.equal(mergeSwaps([{ ...base, id: "a", at: 1, until: 2, label: { en: "a" } }, { ...base, id: "b", at: 2.5, until: 3, label: { en: "b" } }]).length, 2);
  assert.equal(mergeSwaps([{ ...base, id: "a", at: 1, until: 2, label: { en: "a" } }, { ...base, label_dx: 0, id: "b", at: 2, until: 3, label: { en: "b" } }]).length, 2);
});

test("keep-out boxes come from the anchors' boxes as runs of frames", () => {
  const box = { cls: "counter", r: [120, 300, 888, 472] as [number, number, number, number] };
  const rs: AnchorRow[] = Array.from({ length: 10 }, (_, f) => ({ frame: f, points: {}, boxes: f >= 2 && f <= 4 || f >= 7 ? [box] : [] }));
  assert.deepEqual(keepOutFrom(rs), [
    { what: "counter", from_f: 2, to_f: 4, box: [120, 300, 888, 472] },
    { what: "counter", from_f: 7, to_f: 9, box: [120, 300, 888, 472] },
  ]);
});

test("buildProps carries several quote cards and their photos, null when there are none", () => {
  const quotes = [
    { from: 3, to: 5, line: "q1", name: { en: "A" }, photo: "gs-media/x/a.png" },
    { from: 8, to: 9, line: "q2", name: { en: "B" } },
  ];
  const base = { lang: "en" as const, fps: 30, durationInFrames: 300, vo, rows, noteFade: 0.2, plate: { src: "s", kind: "video" as const } };
  const p = buildProps({ ...base, fragment: { cues: [], quotes } });
  assert.deepEqual(p.quotes, quotes);
  assert.equal(p.quote, null);
  assert.equal(buildProps({ ...base, fragment: { cues: [], quotes: [] } }).quotes, null);
  assert.equal(buildProps({ ...base, fragment: { cues: [] } }).quotes, null);
});

test("showCaptions: on by default, off when asked; the caption data (vo) stays", () => {
  const vo = { lines: [{ id: "l01", text: "a b", start: 0, end: 1, words: [{ w: "a", s: 0, e: 0.5 }, { w: "b", s: 0.5, e: 1 }] }] } as never;
  const rows = Array.from({ length: 30 }, () => ({}) as AnchorRow);
  const base = { lang: "en" as const, fps: 30, durationInFrames: 30, fragment: { cues: [] } as never, vo, rows, noteFade: 0.2, plate: { src: "s", kind: "video" as const } };
  assert.equal(buildProps(base).showCaptions, true);
  const off = buildProps({ ...base, showCaptions: false });
  assert.equal(off.showCaptions, false);
  assert.equal(off.vo.en?.lines.length, 1);
});
