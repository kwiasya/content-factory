import { test } from "node:test";
import assert from "node:assert/strict";
import { fitBuildSub, visiblePrefix } from "./subWords.ts";

const words = [
  { w: "ONE", at_f: 0, end_f: 4 },
  { w: "TWO", at_f: 4, end_f: 10 },
  { w: "THREE.", at_f: 10, end_f: 30 },
];

test("the visible prefix is the words that have started, and the last of them is the key", () => {
  assert.equal(visiblePrefix(words, -1), null);
  assert.equal(visiblePrefix([], 4), null);
  assert.deepEqual(visiblePrefix(words, 0), { words: ["ONE"], key: 0 });
  assert.deepEqual(visiblePrefix(words, 3), { words: ["ONE"], key: 0 });
  assert.deepEqual(visiblePrefix(words, 4), { words: ["ONE", "TWO"], key: 1 });
  assert.deepEqual(visiblePrefix(words, 9), { words: ["ONE", "TWO"], key: 1 });
  const all = visiblePrefix(words, 10);
  assert.deepEqual(all, { words: ["ONE", "TWO", "THREE."], key: 2 });
  assert.equal(all && all.words[all.key], "THREE.");
  assert.deepEqual(visiblePrefix(words, 29), all);
  assert.deepEqual(visiblePrefix([{ w: "ONE", at_f: 8 }, { w: "TWO", at_f: 2 }], 3), { words: ["TWO"], key: 0 });
});


test("built sentences keep glyph positions and size as words appear", async () => {
  const { default: fs } = await import("node:fs");
  const style = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8"));
  const sentence = "ELI HAS ABOUT THIRTY MINUTES TO PREPARE BEFORE THE POWER GRID BECOMES UNRELIABLE".split(" ");
  const band = { width: 1080, band: [1400, 1690] as [number, number], maxW: 880, inkX: [90, 990] as [number, number], rail: null, clear: 0, focus: null };
  const fits = sentence.map((_, i) => fitBuildSub(sentence, i, (w, s) => w.length * s * .48, band, style.deadprint.type.caption)!);
  const glyphs = (fit: typeof fits[number]) => fit.lines.flatMap((l) => l.parts.map((p) => [p.text, p.x + (p.key ? fit.slab.padX : 0), l.top, p.size]));
  const final = glyphs(fits[fits.length - 1]);
  fits.forEach((fit, i) => {
    assert.equal(fit.size, fits[0].size);
    assert.deepEqual(glyphs(fit), final.slice(0, i + 1));
    assert.equal(fit.lines.flatMap((l) => l.parts).filter((p) => p.key).length, 1);
  });
});
