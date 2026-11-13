import { test } from "node:test";
import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { shotCameraAt } from "./camera.ts";
import { worldAnchor } from "./cardLayout.ts";
import { estimatedMeasures, fitEpisode } from "./episodeFit.ts";
import { contractTimeline } from "./fixtures/contract.ts";
import type { ToonTimeline } from "./timeline.ts";
import { toonTokens } from "./tokens.ts";

const style = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8"));
const tokens = toonTokens(style);
const dp = tokens.dp;

const EPISODES = {
  demo: "../../../formats/cartoon/demo/timeline.json",
  full: "../../../tests/fixtures/toon/full/timeline.json",
  "style-frames": "../../../formats/cartoon/style-frames/timeline.json",
};

for (const [name, rel] of Object.entries(EPISODES)) {
  for (const aspect of ["9x16", "16x9"] as const) {
    test(`every card and caption of the committed ${name} episode fits and clears every face in ${aspect} (estimated advance widths, exact for the mono faces)`, () => {
      const t: ToonTimeline = JSON.parse(fs.readFileSync(new URL(rel, import.meta.url), "utf8"));
      assert.deepEqual(fitEpisode(t, aspect, tokens, estimatedMeasures), []);
    });
  }
}

const craneUp = (t: ToonTimeline) => {
  const s04 = t.shots[3];
  s04.deadpan_from_f = null;
  s04.camera["9x16"]!.keys = [{ at_f: 14, x: 1600, y: 1650, zoom: 2, ease: "linear" }];
  return t;
};

test("a caption that meets a face only at the far end of a camera path fails, named by its id", () => {
  assert.deepEqual(fitEpisode(contractTimeline(), "9x16", tokens, estimatedMeasures), []);
  const got = fitEpisode(craneUp(contractTimeline()), "9x16", tokens, estimatedMeasures);
  assert.equal(got.length, 1, got.join("\n"));
  assert.match(got[0], /^caption s04\.c1: /);
});

test("fit-toon prints the failing id and exits 1, and exits 0 on a timeline that fits", () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "fit-toon-"));
  const cli = new URL("../../fit-toon.mjs", import.meta.url).pathname;
  const run = (t: ToonTimeline) => {
    const file = path.join(dir, "timeline.json");
    fs.writeFileSync(file, JSON.stringify(t));
    try {
      return { code: 0, out: execFileSync("node", [cli, "--timeline", file], { encoding: "utf8", stdio: ["ignore", "pipe", "pipe"] }) };
    } catch (e) {
      const err = e as { status: number; stdout: string };
      return { code: err.status, out: err.stdout };
    }
  };
  try {
    assert.deepEqual(run(contractTimeline()), { code: 0, out: "" });
    const bad = run(craneUp(contractTimeline()));
    assert.equal(bad.code, 1);
    assert.match(bad.out, /^9x16 caption s04\.c1: /m);
  } finally {
    fs.rmSync(dir, { recursive: true, force: true });
  }
});

test("a world-anchored label follows the camera path", () => {
  const t = contractTimeline();
  const s01 = t.shots[0];
  s01.camera["9x16"]!.keys = [{ at_f: 20, x: 1700, y: 1500, zoom: 2, ease: "linear" }];
  const label = s01.cards[1];
  const info = t.aspects["9x16"]!;
  const size = { width: info.reference_width, height: (info.height * info.reference_width) / info.width };
  const at = (f: number) => worldAnchor(label, shotCameraAt(s01, "9x16", info, f, dp), size, t.locations.kitchen.size, dp.planes.stage);
  assert.deepEqual(at(0), [-260, 560]);
  assert.deepEqual(at(20), [-460, 560]);
  assert.deepEqual(at(10), [-360, 560]);
});
