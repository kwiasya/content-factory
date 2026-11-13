import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { renderJobs } from "./renderJobs.ts";

const read = (p: string) => JSON.parse(fs.readFileSync(new URL(p, import.meta.url), "utf8"));
const dp = read("../../../formats/cartoon/style.json").deadprint;

test("render jobs never set the ToonShot debug prop", () => {
  for (const p of ["../../../formats/cartoon/demo/timeline.json", "../../../tests/fixtures/toon/full/timeline.json"]) {
    const jobs = renderJobs(read(p), ["9x16", "16x9"], { outDir: "/tmp/clips", preview: true, engineHash: "sha256:engine", dp });
    assert.ok(jobs.some((j) => j.compositionId === "ToonShot"));
    for (const j of jobs) assert.equal("debug" in j.inputProps, false, `${j.id} sets debug`);
  }
});
