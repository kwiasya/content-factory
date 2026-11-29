import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join } from "node:path";
import { test } from "node:test";
import { URL } from "node:url";
import { listFrames, readInputs } from "./assembly.mjs";

function fixture(t, names) {
  const dir = mkdtempSync(join(tmpdir(), "rbx-assembly-test-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  mkdirSync(join(dir, "frames"));
  for (const name of names) writeFileSync(join(dir, "frames", name), "");
  return dir;
}

test("sorts frame numbers across digit boundaries and ignores sidecars", (t) => {
  const dir = fixture(t, ["frame10.png", "frame9.png", "frame11.png", "manifest.json"]);
  assert.deepEqual(listFrames(join(dir, "frames")).map((frame) => basename(frame)),
    ["frame9.png", "frame10.png", "frame11.png"]);
});

test("refuses holes and duplicate frame numbers", (t) => {
  const dir = fixture(t, ["0001.png", "0003.png"]);
  assert.throws(() => listFrames(join(dir, "frames")), /Expected frame number 2/);
  writeFileSync(join(dir, "frames", "001.png"), "");
  assert.throws(() => listFrames(join(dir, "frames")), /Expected frame number 2/);
});

test("validates half-open episode ranges and resolves optional phone media", (t) => {
  const dir = fixture(t, ["1.png", "2.png", "3.png"]);
  writeFileSync(join(dir, "photo #1.png"), "");
  const insert = { type: "phone_screen", at: 1, frames: 2, image: "photo #1.png" };
  const props = { title: "When Mom finds out 😭", frames: "frames", fps: 60, audio: null, inserts: [insert] };
  assert.equal(readInputs(props, dir, ["phone_screen"]).inserts[0].image, join(dir, insert.image));
  assert.throws(() => readInputs({ ...props, inserts: [{ ...insert, at: 2 }] }, dir, ["phone_screen"]), /within 0\.\.2/);
  assert.throws(() => readInputs(props, dir, ["time_card"]), /must be one of time_card/);
});

test("reads the layout and treats old props without one as letterbox", (t) => {
  const dir = fixture(t, ["1.png"]);
  const props = { title: "When Mom finds out 😭", frames: "frames", fps: 30, audio: null, inserts: [] };
  assert.equal(readInputs(props, dir, []).layout, "letterbox");
  assert.equal(readInputs({ ...props, layout: "full" }, dir, []).layout, "full");
  assert.equal(readInputs({ ...props, layout: "letterbox" }, dir, []).layout, "letterbox");
  assert.throws(() => readInputs({ ...props, layout: "wide" }, dir, []), /layout must be letterbox or full/);
});

test("roblox-world props carry no title and bubbles with a head box per frame", (t) => {
  const dir = fixture(t, ["0.png", "1.png", "2.png"]);
  const bubble = { at: 1, frames: 2, shot: "s01", role: "kid_a", emoji: ["❓"], head: [null, [10, 20, 30, 40]] };
  const props = { format: "roblox-world", title: null, frames: "frames", fps: 30, audio: null, inserts: [], layout: "full", bubbles: [bubble] };
  const inputs = readInputs(props, dir, []);
  assert.equal(inputs.title, null);
  assert.equal(inputs.format, "roblox-world");
  assert.deepEqual(inputs.bubbles, [bubble]);
  assert.throws(() => readInputs({ ...props, title: "POV" }, dir, []), /roblox-world burns no title/);
  assert.throws(() => readInputs({ ...props, bubbles: [{ ...bubble, at: 2 }] }, dir, []), /within 0\.\.2/);
  assert.throws(() => readInputs({ ...props, bubbles: [{ ...bubble, head: [null] }] }, dir, []), /one head box or null per frame/);
  assert.throws(() => readInputs({ ...props, bubbles: [{ ...bubble, head: [null, null] }] }, dir, []), /no head on any frame/);
  assert.throws(() => readInputs({ ...props, bubbles: [{ ...bubble, emoji: [] }] }, dir, []), /emoji/);
  assert.throws(() => readInputs({ ...props, bubbles: [{ ...bubble, role: "" }] }, dir, []), /role must name/);
  assert.throws(() => readInputs({ ...props, bubbles: [{ ...bubble, shot: undefined }] }, dir, []), /shot must name/);
});

test("old roblox-family props read as before and take no bubbles", (t) => {
  const dir = fixture(t, ["0.png"]);
  const props = { title: "When Mom finds out 😭", frames: "frames", fps: 30, audio: null, inserts: [] };
  const inputs = readInputs(props, dir, []);
  assert.equal(inputs.format, "roblox-family");
  assert.deepEqual(inputs.bubbles, []);
  assert.throws(() => readInputs({ ...props, title: null }, dir, []), /title must be non-empty/);
  assert.throws(() => readInputs({ ...props, bubbles: [] }, dir, []), /bubbles are only for roblox-world/);
});

test("canvasScale defaults to the final canvas and names the ones a style has", async () => {
  const { canvasScale, FINAL_CANVAS } = await import("./assembly.mjs");
  const canvases = { preview: { scale: 1 }, final: { scale: 2 } };
  assert.equal(FINAL_CANVAS, "final");
  assert.equal(canvasScale(canvases, undefined, "roblox-family"), 2);
  assert.equal(canvasScale(canvases, "final", "roblox-family"), 2);
  assert.equal(canvasScale(canvases, "preview", "roblox-family"), 1);
  assert.throws(() => canvasScale(canvases, "4k", "roblox-family"), /--canvas 4k: formats\/roblox-family\/style.json has canvases preview, final/);
  assert.throws(() => canvasScale(undefined, undefined, "x"), /has canvases none/);
});

test("every Roblox Format style has a 1080 preview and a 2x final canvas", async () => {
  const { readFileSync } = await import("node:fs");
  const { canvasScale } = await import("./assembly.mjs");
  for (const format of ["roblox-family", "roblox-family-long", "roblox-world"]) {
    const { canvases } = JSON.parse(readFileSync(new URL(`../../../formats/${format}/style.json`, import.meta.url), "utf8"));
    assert.equal(canvasScale(canvases, "preview", format), 1, format);
    assert.equal(canvasScale(canvases, undefined, format), 2, format);
  }
});
