import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { captionBand, captionPieces, fitCaption } from "./captionFit.ts";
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

test("a line too wide at 72 px does not fit", () => {
  assert.equal(fitCaption(keyed(["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"], "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"), measure, portrait, caption, "9x16"), null);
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
