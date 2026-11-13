import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { captionBand, captionPieces, fitCaption } from "./captionFit.ts";
import type { FaceBox } from "./faceBoxes.ts";
import { toonTokens } from "./tokens.ts";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const style = JSON.parse(fs.readFileSync(path.join(HERE, "../../../formats/cartoon/style.json"), "utf8"));
const tokens = toonTokens(style);
const caption = tokens.dp.type.caption;
const measure = (text: string, size: number) => text.length * size * 0.5;
const portrait = captionBand(tokens, "9x16", 1080);
const keyed = (lines: string[], key: string) => {
  const text = lines.join(" ");
  const start = Array.from(text.slice(0, text.indexOf(key))).length;
  return captionPieces({ id: "t.c1", text, lines, key_span: [start, start + Array.from(key).length] });
};

test("a short one-line caption fits at the full 92 px", () => {
  const fit = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, portrait, caption, "9x16");
  assert.equal(fit?.size, 92);
});

test("a wide line shrinks to the largest size inside the max width", () => {
  const fit = fitCaption(keyed(["AAAAAAAAAAAAAAAAA", "KEY"], "KEY"), measure, portrait, caption, "9x16");
  assert.equal(fit?.size, 84);
});

test("a line too wide at 72 px throws with the caption id", () => {
  assert.throws(
    () => fitCaption(keyed(["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"], "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"), measure, portrait, caption, "9x16", [], "t.c1"),
    /caption t\.c1 does not fit the 9x16 caption band at the minimum size/,
  );
});

test("ink at or below the rail line stays left of x 850", () => {
  const fit = fitCaption(keyed(["KEY", "BBBBBBBBBBBBBBBB"], "KEY"), measure, portrait, caption, "9x16");
  assert.equal(fit?.size, 74);
  for (const b of fit!.ink) if (b.y1 >= 1150) assert.ok(b.x1 <= 850);
});

test("the key word sits on its own slab part and the rest is plain text", () => {
  const fit = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, portrait, caption, "9x16")!;
  assert.deepEqual(
    fit.lines[0].parts.map((p) => [p.text, p.key]),
    [["WRONG ", false], ["KITCHEN", true]],
  );
});

test("landscape uses its own band and sizes", () => {
  const fit = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, captionBand(tokens, "16x9", 1920), caption, "16x9")!;
  assert.equal(fit.size, 68);
  assert.ok(fit.lines[0].top >= 720 && fit.lines[0].top + fit.lineHeight <= 926);
});

test("the key slab stops before trailing punctuation", () => {
  const pieces = captionPieces({ id: "s05.c1", text: "IT ALSO MAKES TOAST.", lines: ["IT ALSO MAKES", "TOAST."], key_span: [14, 19] });
  assert.deepEqual(pieces, [
    [{ text: "IT ALSO MAKES", key: false }],
    [{ text: "TOAST", key: true }, { text: ".", key: false }],
  ]);
});

test("a key followed by a comma mid-line keeps the comma off the slab", () => {
  const pieces = captionPieces({ id: "s03.c1", text: "WRONG KITCHEN, AGAIN", lines: ["WRONG KITCHEN, AGAIN"], key_span: [6, 13] });
  assert.deepEqual(pieces, [[{ text: "WRONG ", key: false }, { text: "KITCHEN", key: true }, { text: ", AGAIN", key: false }]]);
});

test("key spans count code points in Cyrillic text", () => {
  const pieces = captionPieces({ id: "ru.c1", text: "Я ПОЧИНИЛ ТОСТЕР.", lines: ["Я ПОЧИНИЛ", "ТОСТЕР."], key_span: [10, 16] });
  assert.deepEqual(pieces[1], [{ text: "ТОСТЕР", key: true }, { text: ".", key: false }]);
});

test("a missing, empty or out-of-range key span throws with the caption id", () => {
  const base = { id: "s09.c2", text: "WRONG KITCHEN", lines: ["WRONG KITCHEN"] };
  assert.throws(() => captionPieces({ ...base } as never), /s09\.c2/);
  assert.throws(() => captionPieces({ ...base, key_span: [6, 6] }), /s09\.c2/);
  assert.throws(() => captionPieces({ ...base, key_span: [6, 40] }), /s09\.c2/);
  assert.throws(() => captionPieces({ ...base, key_span: [-1, 3] }), /s09\.c2/);
});

test("a key span that crosses a line break throws with the caption id", () => {
  assert.throws(
    () => captionPieces({ id: "s01.c1", text: "I FIXED THE TOASTER", lines: ["I FIXED THE", "TOASTER"], key_span: [8, 15] }),
    /s01\.c1/,
  );
});

const landscape = captionBand(tokens, "16x9", 1920);
const face = (cast: string, box: [number, number, number, number]): FaceBox => ({ shot: "s05", cast, box });
const inkX = (fit: { ink: { x0: number; x1: number }[] }) => [Math.min(...fit.ink.map((b) => b.x0)), Math.max(...fit.ink.map((b) => b.x1))];

test("a 16:9 caption clear of every face stays centred at full size", () => {
  const fit = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, landscape, caption, "16x9", [face("vex", [1500, 300, 200, 200])])!;
  assert.equal(fit.size, 68);
  const parts = fit.lines[0].parts;
  assert.equal(parts[0].x + parts.reduce((a, p) => a + p.w, 0) / 2, 960);
});

test("a 16:9 caption slides away from a face on the right and stops at the first clear x", () => {
  const free = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, landscape, caption, "16x9")!;
  const right = inkX(free)[1];
  const fit = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, landscape, caption, "16x9", [face("vex", [right - 100, 700, 200, 200])])!;
  assert.equal(fit.size, 68);
  const shift = fit.lines[0].parts[0].x - free.lines[0].parts[0].x;
  assert.ok(shift < 0 && shift % 8 === 0);
  assert.ok(inkX(fit)[1] <= right - 100 - 24);
  assert.ok(inkX(fit)[1] + 8 > right - 100 - 24);
});

test("a 16:9 caption prefers a larger size slid over a smaller size centred", () => {
  const free = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, landscape, caption, "16x9")!;
  const fit = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, landscape, caption, "16x9", [face("vex", [inkX(free)[1] - 40, 700, 300, 200])])!;
  assert.equal(fit.size, 68);
  assert.ok(fit.lines[0].parts[0].x < free.lines[0].parts[0].x);
});

test("a 16:9 caption throws 'move the camera' when the faces fill the band", () => {
  assert.throws(
    () => fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, landscape, caption, "16x9", [face("milo", [0, 750, 900, 200]), face("vex", [1000, 750, 920, 200])], "s05.c1"),
    /caption s05\.c1 \(16x9\): no place in the band clears milo, vex; move the camera so the faces sit higher/,
  );
});

test("a 9:16 caption over a face throws with the cast, the shot and the focus", () => {
  assert.throws(
    () => fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, portrait, caption, "9x16", [face("milo", [440, 900, 200, 200])], "s05.c1"),
    /caption s05\.c1 \(9x16\): covers the face of milo in s05; reframe \(focus_y 760 ± 80\)/,
  );
});

test("the face clearance is inflated by caption_face_clear_px", () => {
  const fit = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, portrait, caption, "9x16")!;
  const top = Math.min(...fit.ink.map((b) => b.y0));
  const above = (gap: number) => face("milo", [440, top - 100 - gap, 200, 100]);
  assert.throws(() => fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, portrait, caption, "9x16", [above(23)], "s05.c1"), /covers the face of milo/);
  assert.doesNotThrow(() => fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, portrait, caption, "9x16", [above(24)], "s05.c1"));
});

test("compiled captions with NFC text from cf.toon compile pass captionPieces", () => {
  const compiled = { id: "s01.c1", text: "I FIXED THE TOASTÉR", lines: ["I FIXED THE", "TOASTÉR"], key_span: [12, 19] as [number, number] };
  assert.equal(compiled.text, compiled.text.normalize("NFC"));
  assert.deepEqual(captionPieces(compiled)[1], [{ text: "TOASTÉR", key: true }]);
  assert.equal(Array.from(compiled.text).slice(12, 19).join(""), "TOASTÉR");
  assert.notEqual(Array.from(compiled.text.normalize("NFD")).slice(12, 19).join(""), "TOASTÉR");
  for (const file of ["../../../tests/fixtures/toon/full/timeline.json", "../../../formats/cartoon/demo/timeline.json"]) {
    const t = JSON.parse(fs.readFileSync(path.join(HERE, file), "utf8"));
    for (const c of t.captions) {
      assert.equal(c.text, c.text.normalize("NFC"));
      assert.doesNotThrow(() => captionPieces(c));
    }
  }
});

test("a 16:9 caption slides the short way: a high face elsewhere does not set the direction", () => {
  const free = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, landscape, caption, "16x9")!;
  const right = inkX(free)[1];
  const fit = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, landscape, caption, "16x9", [face("milo", [100, 100, 200, 200]), face("vex", [right - 100, 700, 200, 200])])!;
  assert.equal(fit.size, 68);
  assert.ok(fit.lines[0].parts[0].x < free.lines[0].parts[0].x);
});

test("a 16:9 caption whose away side is blocked by a second face takes the other side at the same size", () => {
  const free = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, landscape, caption, "16x9")!;
  const [x0, x1] = inkX(free);
  const blocker = face("milo", [96, 700, x0 - 24 - 96 - 1, 200]);
  const hit = face("vex", [x1 - 60, 700, 100, 200]);
  const fit = fitCaption(keyed(["WRONG KITCHEN"], "KITCHEN"), measure, landscape, caption, "16x9", [blocker, hit])!;
  assert.equal(fit.size, 68);
  assert.ok(fit.lines[0].parts[0].x > free.lines[0].parts[0].x);
  assert.ok(inkX(fit)[0] >= x1 - 60 + 100 + 24);
});

for (const key of ["focus_y", "focus_tol", "rail_from_y", "rail_ink_x_max"] as const) {
  test(`a 9:16 caption band with no layout.portrait.${key} token throws naming the token`, () => {
    const bare = JSON.parse(JSON.stringify(style));
    delete bare.deadprint.layout.portrait[key];
    assert.throws(() => captionBand(toonTokens(bare), "9x16", 1080), new RegExp(`cf-toon: no layout\\.portrait\\.${key} for 9x16`));
  });
}
