import assert from "node:assert/strict";
import { test } from "node:test";
import { breakLines, fitBlock, pageOpacity, paginate, timePages, wordOpacity, type Measure } from "./captionFit.ts";

const measure: Measure = (text, size) => Array.from(text).length * size * 0.5;
const tok = { size: 58, size_soft_min: 52, size_min: 44, max_w: 696, max_lines: 2 };
const words = (s: string) => s.split(" ");

test("a page never crosses a sentence end", () => {
  const w = words("Now count. The solid field: eighty plants, eighty penalties.");
  const pages = paginate(w, measure, tok);
  assert.deepEqual(pages[0].lines.flat().map((i) => w[i]), ["Now", "count."]);
  assert.equal(pages[1].first, 2);
});

test("long sentences cut at the strongest punctuation", () => {
  const w = words("The solid field: eighty plants, eighty penalties, and nothing grows any faster today.");
  const pages = paginate(w, measure, tok);
  assert.ok(pages.length >= 2);
  assert.match(w[pages[0].last], /[:,]$/);
  for (const p of pages) assert.ok(p.lines.length <= 2 && p.size >= tok.size_soft_min);
});

test("two-line breaks prefer punctuation and avoid a dash at line start", () => {
  const w = words("Rows or one solid field — what do you plant?");
  const lines = breakLines(w, 0, w.length, measure, 64, 900, 2);
  assert.ok(lines);
  assert.notEqual(w[lines[1][0]], "—");
});

test("unpunctuated sentences split into even pages", () => {
  const w = words("В Майнкрафте пшеница растёт медленнее рядом с пшеницей когда рядом растёт пшеница опять");
  const pages = paginate(w, measure, { ...tok, max_w: 500 });
  const sizes = pages.map((p) => p.last - p.first + 1);
  assert.ok(Math.max(...sizes) - Math.min(...sizes) <= 3, String(sizes));
});

test("a word wider than the band at size_min throws", () => {
  assert.throws(() => paginate(["Donaudampfschifffahrtsgesellschaftskapitänsmütze"], measure, tok), /wider than/);
});

test("fitBlock shrinks before failing", () => {
  const b = fitBlock(words("Wheat grows slower next to wheat"), measure, { size: 96, size_min: 72, max_w: 696, max_lines: 3 });
  assert.ok(b.lines.length <= 3);
});

test("page timing, opacity and word ramp", () => {
  const w = words("Now count. The solid field:");
  const times = w.map((_, i) => ({ s: 1 + i * 0.3, e: 1.2 + i * 0.3 }));
  const pages = timePages("l", paginate(w, measure, tok), times, 2.5, null, 0.15, 0.5);
  assert.equal(pages[0].end, pages[1].start);
  assert.equal(pages[1].end, 3.0);
  assert.equal(pageOpacity(pages[0], pages[0].start, 0.13), 0);
  assert.equal(wordOpacity({ s: 2, e: 2.2 }, 1.0, 0.5, 0.1), 0.5);
  assert.equal(wordOpacity({ s: 2, e: 2.2 }, 2.1, 0.5, 0.1), 1);
});

test("three-line blocks are balanced and never leave one glued word alone", () => {
  const w = ["Rows", "or", "one", "solid", "field —", "what", "do", "you", "plant?"];
  const lines = breakLines(w, 0, w.length, measure, 70, 696, 3);
  assert.ok(lines);
  assert.equal(lines.length, 3);
  for (const l of lines) assert.ok(l.length > 1, JSON.stringify(lines));
});
