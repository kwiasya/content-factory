import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { assertRenderIndex, assertTimeline } from "./timeline.ts";

const load = () => JSON.parse(fs.readFileSync(new URL("./fixtures/demo.timeline.json", import.meta.url), "utf8"));

test("assertTimeline accepts the demo fixture", () => {
  const t = assertTimeline(load());
  assert.equal(t.shots.length, 5);
});

test("assertTimeline accepts the compiled demo in formats/cartoon/demo", () => {
  const real = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/demo/timeline.json", import.meta.url), "utf8"));
  assert.equal(assertTimeline(real).episode, "demo");
});

test("assertTimeline rejects a wrong schema string naming the field", () => {
  const t = load();
  t.schema = "cf-toon-timeline/2";
  assert.throws(() => assertTimeline(t), /schema/);
});

test("assertTimeline names the path of a missing nested field", () => {
  const t = load();
  delete t.shots[2].dur_f;
  assert.throws(() => assertTimeline(t), /shots\[2\]\.dur_f/);
});

test("assertTimeline rejects a shot whose camera lacks an aspect", () => {
  const t = load();
  delete t.shots[0].camera["16x9"];
  assert.throws(() => assertTimeline(t), /shots\[0\]\.camera\.16x9/);
});

test("assertRenderIndex accepts a minimal index and rejects a bad entry kind", () => {
  const idx = {
    schema: "cf-toon-render-index/1",
    timeline: "/x/timeline.json",
    source_hash: "sha256:a",
    engine_hash: "sha256:b",
    entries: [
      { id: "preview.9x16", kind: "preview", aspect: "9x16", file: "/x/p.mp4", frames: 10, width: 1080, height: 1920, codec: "h264", alpha: false, hash: "0123456789abcdef", status: "rendered" },
    ],
  };
  assert.equal(assertRenderIndex(idx).entries.length, 1);
  idx.entries[0].kind = "poster";
  assert.throws(() => assertRenderIndex(idx), /entries\[0\]\.kind/);
});
