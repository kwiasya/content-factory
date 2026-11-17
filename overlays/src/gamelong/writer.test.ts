import assert from "node:assert/strict";
import { test } from "node:test";
import { buildLongProps } from "./build.ts";
import { fixtureTokens, fixtureVo } from "./fixture.ts";
import { fromWriter, type Overlay, type WriterChapter } from "./writer.ts";

const w = (n: number, first: string): WriterChapter => ({
  schema: "duke-build-long/cues-v2",
  chapter: n,
  dip_in: n === 10 ? null : { centre: { line: first, at: "start", dt: -0.6 }, length_s: 0.5 },
  shots: [{ id: `ch${n}-s01`, from: { line: first, at: "start", dt: -0.6 }, to: { line: first, at: "end", dt: 0.5 }, plate: null, render: "D" }],
  quotes: n === 10 ? [{ line: "c10.q01", name: { en: "Ken Silverman" }, photo: null, waveform: false, from: { line: "c10.q01", at: "start", dt: -0.2 }, to: { line: "c10.q01", at: "end", dt: 0.3 }, text: "I wrote it." }] : [],
  cues: n === 10
    ? [
      { id: "c10-a", shot: "ch10-s01", kind: "label", anchor: "TL_1", at: { line: "c10.l01", word: "ken" }, until: { line: "c10.l01", at: "end" }, color: "white", label: { en: "Ken" } },
      { id: "c10-b", shot: "ch10-s01", kind: "stroke", anchor: "CENTER", at: { line: "c10.l02", word: "build" }, until: { line: "c10.l02", at: "end" }, color: "red" },
      { id: "c10-f", shot: "ch10-s01", kind: "flash", anchor: null, at: { line: "c10.l03", word: "never" }, until: { line: "c10.l03", word: "never", dt: 0.1 }, color: "white" },
      { id: "c10-p", shot: "ch10-s01", kind: "fill", anchor: "X", at: { line: "c10.l03", word: "never" }, until: { line: "c10.l03", at: "end" }, color: "red" },
    ]
    : [],
});

const ov: Overlay = {
  schema: "gamelong-overlay/1", chapter: 10, owner: "M0",
  shots: { "ch10-s01": { anchors: { TL_1: { x: 300, y: 500 } } } },
  cues: { "c10-b": { rx: 200 } },
  diagrams: [{ kind: "strike", id: "s", from: "c10.l03@raycaster", strike: "c10.l03@raycaster~e", until: "c10.l03$", x: 960, y: 500, text: { en: "raycaster" } }],
};

test("writer chapters: kinds, overlays, flashes, plate-drawn marks, dip and end keys", () => {
  const c10 = fromWriter(w(10, "c10.l01"), [ov], false);
  const c11 = fromWriter(w(11, "c11.l01"), [], true);
  assert.deepEqual(c10.cues!.map((c) => [c.id, c.kind, c.color]), [["c10-a", "figure", "white"], ["c10-b", "loop", "marker"]]);
  assert.equal(c10.cues![1].rx, 200);
  assert.deepEqual(c10.plateDrawn, ["c10-p"]);
  assert.equal(c10.flashes!.length, 1);
  assert.equal(c10.diagrams!.length, 1);
  assert.deepEqual(c11.dip, { line: "c11.l01", at: "start", dt: -0.6 });
  assert.deepEqual(c11.end, { line: "c11.l01", at: "end", dt: 0.5 });
  const { props } = buildLongProps({ lang: "en", fps: 30, vo: fixtureVo, clock: "t", provisional: true, chapters: [c10, c11], plate: () => null, anchorRows: () => null, tokens: { ...fixtureTokens, screenAnchors: { CENTER: [960, 420] } } });
  const l11 = fixtureVo.lines.find((l) => l.id === "c11.l01")!;
  assert.equal(props.dips[0], Math.round((l11.start - 0.6) * 30));
  assert.deepEqual(props.anchors["ch10-s01/TL_1"], { x: 300, y: 500 });
  assert.deepEqual(props.anchors["ch10-s01/CENTER"], { x: 960, y: 420 });
  assert.equal(props.flashes.length, 1);
  assert.equal((props.quotes[0] as { text?: string }).text, "I wrote it.");
});
