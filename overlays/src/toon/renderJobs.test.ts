import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { renderJobs } from "./renderJobs.ts";
import { fileName, jobHash } from "./hash.ts";

const load = () => JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/demo/timeline.json", import.meta.url), "utf8"));
const opts = { outDir: "/tmp/clips", preview: true, engineHash: "sha256:engine" };

test("the demo gives pictures, cards, transitions, captions and previews per aspect", () => {
  const jobs = renderJobs(load(), ["9x16", "16x9"], opts);
  const byAspect = (a: string) => jobs.filter((j) => j.aspect === a).map((j) => [j.id, j.kind, j.frames]);
  assert.deepEqual(byAspect("9x16"), [
    ["s01.picture.9x16", "picture", 75],
    ["s02.picture.9x16", "picture", 108],
    ["s03.picture.9x16", "picture", 66],
    ["s04.picture.9x16", "picture", 54],
    ["s05.picture.9x16", "picture", 90],
    ["s02.cards.9x16", "cards", 108],
    ["t-s03.9x16", "transition", 6],
    ["s01.c1.9x16", "caption", 1],
    ["s03.c1.9x16", "caption", 1],
    ["s05.c1.9x16", "caption", 1],
    ["preview.9x16", "preview", 243],
  ]);
  const landscape = byAspect("16x9").map((j) => j[0]);
  assert.ok(!landscape.includes("s01.c1.16x9"));
  assert.ok(landscape.includes("s03.c1.16x9"));
  assert.equal(landscape.length, 10);
});

test("jobs carry their composition, canvas, codec and hashed file name", () => {
  const [pic] = renderJobs(load(), ["16x9"], opts);
  assert.equal(pic.compositionId, "ToonShot");
  assert.deepEqual([pic.width, pic.height, pic.codec, pic.alpha], [1920, 1080, "prores_4444", false]);
  assert.deepEqual(pic.inputProps.pass, "picture");
  assert.match(pic.hash, /^[0-9a-f]{16}$/);
  assert.equal(pic.out, `/tmp/clips/s01-picture-16x9-${pic.hash.slice(0, 8)}.mov`);
  const jobs = renderJobs(load(), ["16x9"], opts);
  const kinds = (k: string) => jobs.filter((j) => j.kind === k).map((j) => [j.codec, j.alpha]);
  assert.deepEqual(kinds("cards"), [["prores_4444", true]]);
  assert.deepEqual(kinds("transition"), [["prores_4444", false]]);
  const cap = jobs.find((j) => j.kind === "caption")!;
  assert.deepEqual([cap.compositionId, cap.codec, cap.alpha], ["ToonCaption", "png", true]);
  assert.match(cap.out, /s03-c1-16x9-[0-9a-f]{8}\.png$/);
});

test("an out-of-slice shot gives no jobs", () => {
  const t = load();
  t.shots[1].in_slice = false;
  const ids = renderJobs(t, ["9x16"], opts).map((j) => j.id);
  assert.ok(!ids.some((id) => id.startsWith("s02.")));
  assert.ok(!ids.includes("t-s03.9x16"));
});

test("previews only with the preview option, and only lists the shots asked for", () => {
  const ids = renderJobs(load(), ["9x16"], { ...opts, preview: false, only: ["s03"] }).map((j) => j.id);
  assert.deepEqual(ids, ["s03.picture.9x16", "t-s03.9x16", "s03.c1.9x16"]);
});

test("hashes are stable and change only for the moved actor's shot and the preview", () => {
  const a = renderJobs(load(), ["9x16"], opts);
  assert.deepEqual(a.map((j) => j.hash), renderJobs(load(), ["9x16"], opts).map((j) => j.hash));
  const t = load();
  t.shots[0].actors[0].x += 10;
  const b = renderJobs(t, ["9x16"], opts);
  const changed = a.filter((j, i) => j.hash !== b[i].hash).map((j) => j.id);
  assert.deepEqual(changed, ["s01.picture.9x16", "preview.9x16"]);
  const c = renderJobs(load(), ["9x16"], { ...opts, engineHash: "sha256:other" });
  assert.ok(c.every((j, i) => j.hash !== a[i].hash));
});

test("jobHash is canonical over key order and fileName swaps dots for dashes", () => {
  assert.equal(jobHash({ a: 1, b: [1, { c: 2, d: 3 }] }, "e"), jobHash({ b: [1, { d: 3, c: 2 }], a: 1 }, "e"));
  assert.equal(fileName("s01.c1.9x16", "0123456789abcdef", "png"), "s01-c1-9x16-01234567.png");
});

const hashes = (t: ReturnType<typeof load>, aspects: ("9x16" | "16x9")[] = ["9x16", "16x9"]) =>
  Object.fromEntries(renderJobs(t, aspects, opts).map((j) => [j.id, j.hash]));
const changedIds = (a: Record<string, string>, b: Record<string, string>) => Object.keys(a).filter((k) => a[k] !== b[k]);

test("shifting every record frame by 30 keeps every clip hash", () => {
  const t = load();
  for (const s of t.shots) s.record_f += 30;
  for (const tr of t.transitions) {
    tr.record_f += 30;
    tr.cut_f += 30;
    tr.from_f = tr.from_f.map((f: number) => f + 30);
    tr.to_f = tr.to_f.map((f: number) => f + 30);
  }
  for (const c of t.captions) c.record_f += 30;
  t.duration_f += 30;
  assert.deepEqual(changedIds(hashes(load()), hashes(t)), ["preview.9x16", "preview.16x9"]);
});

test("editing shot notes and shot indexes changes no hash", () => {
  const t = load();
  for (const s of t.shots) {
    s.notes = "rewritten";
    s.index += 10;
  }
  assert.deepEqual(changedIds(hashes(load()), hashes(t)), []);
});

test("a 16x9 camera edit leaves every 9x16 hash alone", () => {
  const t = load();
  t.shots[0].camera["16x9"].x += 50;
  assert.deepEqual(changedIds(hashes(load()), hashes(t)), ["s01.picture.16x9", "preview.16x9"]);
});

test("a card edit re-renders the cards pass only", () => {
  const t = load();
  t.shots[1].cards[0].body = "Now with two portals.";
  assert.deepEqual(changedIds(hashes(load()), hashes(t)), ["s02.cards.9x16", "preview.9x16", "s02.cards.16x9", "preview.16x9"]);
});

test("a caption ink edit re-renders that caption only", () => {
  const t = load();
  t.captions[1].ink = "#FFD60A";
  assert.deepEqual(changedIds(hashes(load()), hashes(t)), ["s03.c1.9x16", "preview.9x16", "s03.c1.16x9", "preview.16x9"]);
});

test("an actor edit in the to-shot re-renders its picture and the transition into it", () => {
  const t = load();
  t.shots[2].actors[0].x += 40;
  assert.deepEqual(changedIds(hashes(load(), ["9x16"]), hashes(t, ["9x16"])), ["s03.picture.9x16", "t-s03.9x16", "preview.9x16"]);
});
