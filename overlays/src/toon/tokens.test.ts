import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { mixHex, toonTokens } from "./tokens.ts";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const style = JSON.parse(fs.readFileSync(path.join(HERE, "../../../formats/cartoon/style.json"), "utf8"));

const sources = (dir: string): string[] =>
  fs.readdirSync(dir, { withFileTypes: true }).flatMap((e) => {
    const p = path.join(dir, e.name);
    if (e.isDirectory()) return e.name === "fixtures" ? [] : sources(p);
    return /\.tsx?$/.test(e.name) && !/\.test\.tsx?$/.test(e.name) ? [p] : [];
  });

test("no hex colour literal in the engine sources outside fixtures and tests", () => {
  const hits = sources(HERE).flatMap((f) =>
    fs
      .readFileSync(f, "utf8")
      .split("\n")
      .flatMap((line, i) => (/#[0-9A-Fa-f]{3,8}\b/.test(line) ? [`${path.relative(HERE, f)}:${i + 1}`] : [])),
  );
  assert.deepEqual(hits, []);
});

test("tokenColor resolves neutrals, semantic inks and the eye white from style.json", () => {
  const t = toonTokens(style);
  assert.equal(t.color("paper"), "#F4ECDD");
  assert.equal(t.color("ink"), "#1B1730");
  assert.equal(t.color("key"), "#FFD60A");
  assert.equal(t.color("eye_white"), "#FAF5EA");
  assert.throws(() => t.color("chartreuse"), /chartreuse/);
});

test("preset gives each aspect its layout and safe zone", () => {
  const t = toonTokens(style);
  assert.deepEqual(t.layout("9x16").caption_band, [980, 1150]);
  assert.equal(t.safeZone("16x9").left, 96);
  assert.equal(t.safeZone("9x16").left, 130);
});

test("mixHex blends two colours channel by channel", () => {
  assert.equal(mixHex("#000000", "#FFFFFF", 0.5), "#808080");
  assert.equal(mixHex("#102030", "#FFFFFF", 0), "#102030");
  assert.equal(mixHex("#102030", "#405060", 1), "#405060");
});
