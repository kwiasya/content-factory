import assert from "node:assert/strict";
import { test } from "node:test";
import type { AnchorRow } from "./anchors.ts";
import { buildProps, cueFrames, withCaptionTimes } from "./props.ts";
import type { Cue } from "./types.ts";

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
  assert.equal(p.music, undefined);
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
