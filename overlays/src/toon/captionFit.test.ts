import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { captionBand, fitCaption } from "./captionFit.ts";
import { toonTokens } from "./tokens.ts";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const style = JSON.parse(fs.readFileSync(path.join(HERE, "../../../formats/cartoon/style.json"), "utf8"));
const tokens = toonTokens(style);
const caption = tokens.dp.type.caption;
const measure = (text: string, size: number) => text.length * size * 0.5;
const portrait = captionBand(tokens, "9x16", 1080);

test("a short one-line caption fits at the full 92 px", () => {
  const fit = fitCaption(["WRONG KITCHEN"], "KITCHEN", measure, portrait, caption, "9x16");
  assert.equal(fit?.size, 92);
});

test("a wide line shrinks to the largest size inside the max width", () => {
  const fit = fitCaption(["AAAAAAAAAAAAAAAAA", "KEY"], "KEY", measure, portrait, caption, "9x16");
  assert.equal(fit?.size, 84);
});

test("a line too wide at 72 px does not fit", () => {
  assert.equal(fitCaption(["AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"], "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAA", measure, portrait, caption, "9x16"), null);
});

test("ink at or below the rail line stays left of x 850", () => {
  const fit = fitCaption(["KEY", "BBBBBBBBBBBBBBBB"], "KEY", measure, portrait, caption, "9x16");
  assert.equal(fit?.size, 74);
  for (const b of fit!.ink) if (b.y1 >= 1150) assert.ok(b.x1 <= 850);
});

test("the key word sits on its own slab part and the rest is plain text", () => {
  const fit = fitCaption(["WRONG KITCHEN"], "KITCHEN", measure, portrait, caption, "9x16")!;
  assert.deepEqual(
    fit.lines[0].parts.map((p) => [p.text, p.key]),
    [["WRONG ", false], ["KITCHEN", true]],
  );
});

test("landscape uses its own band and sizes", () => {
  const fit = fitCaption(["WRONG KITCHEN"], "KITCHEN", measure, captionBand(tokens, "16x9", 1920), caption, "16x9")!;
  assert.equal(fit.size, 68);
  assert.ok(fit.lines[0].top >= 720 && fit.lines[0].top + fit.lineHeight <= 926);
});
