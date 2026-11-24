import assert from "node:assert/strict";
import { mkdtempSync, mkdirSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { basename, join } from "node:path";
import { test } from "node:test";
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
