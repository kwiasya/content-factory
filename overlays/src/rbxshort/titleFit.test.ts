import assert from "node:assert/strict";
import { test } from "node:test";
import { fitTitle } from "./titleFit.ts";

const measure = (text: string, size: number) => [...text].length * size;

test("keeps a readable title and its emoji on one row", () => {
  assert.deepEqual(fitTitle("When Mom finds out 😭", 1200, 60, 48, 2, measure),
    { rows: ["When Mom finds out 😭"], size: 60 });
});

test("picks two balanced rows for the episode title", () => {
  assert.deepEqual(fitTitle("POV: lil bro hides the last burger from big bro 💀", 1500, 60, 48, 2, measure),
    { rows: ["POV: lil bro hides the", "last burger from big bro 💀"], size: 1500 / 26 });
});

test("fits an unbroken title even below the preferred minimum", () => {
  const title = "a".repeat(200);
  assert.deepEqual(fitTitle(title, 1000, 60, 48, 2, measure), { rows: [title], size: 5 });
});
