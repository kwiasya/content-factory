import assert from "node:assert/strict";
import test from "node:test";
import { chunks, diskShortfall, frameRange, levelFor, masterCodec, masterPlan, masterVideoArgs, rateArgs, scaleArgs } from "./render.ts";

test("scaleArgs passes a whole factor 2–4 to Remotion and nothing for 1 or no flag", () => {
  assert.deepEqual(scaleArgs(undefined), []);
  assert.deepEqual(scaleArgs("1"), []);
  assert.deepEqual(scaleArgs("2"), ["--scale=2"]);
  assert.throws(() => scaleArgs("1.5"), /--scale/);
  assert.throws(() => scaleArgs("8"), /--scale/);
});

test("rateArgs is a CRF by default and a capped average bitrate with --upload-bitrate", () => {
  assert.deepEqual(rateArgs({}), ["-crf", "12"]);
  assert.deepEqual(rateArgs({ crf: "18" }), ["-crf", "18"]);
  assert.deepEqual(rateArgs({ crf: "18", bitrate: "40" }), ["-b:v", "40M", "-maxrate", "50M", "-bufsize", "80M"]);
  assert.throws(() => rateArgs({ bitrate: "fast" }), /--upload-bitrate/);
});

test("levelFor picks 5.1 for a 4K vertical frame and 4.2 for 1080", () => {
  assert.equal(levelFor(2160, 3840), "5.1");
  assert.equal(levelFor(1080, 1920), "4.2");
});

test("chunks covers every frame once in ranges of at most n", () => {
  assert.deepEqual(chunks(10, 4), [[0, 3], [4, 7], [8, 9]]);
  assert.deepEqual(chunks(4, 4), [[0, 3]]);
  assert.throws(() => chunks(4, 0), /chunk/);
});

test("masterCodec defaults to png and accepts prores_hq only", () => {
  assert.equal(masterCodec(undefined), "png");
  assert.equal(masterCodec("prores_hq"), "prores_hq");
  assert.throws(() => masterCodec("h264"), /--master-codec/);
});

test("masterVideoArgs keeps the PNG master and makes the ProRes one 10-bit 4:2:2 BT.709", () => {
  assert.deepEqual(masterVideoArgs("png"), ["-c:v", "png", "-pix_fmt", "rgb24"]);
  const a = masterVideoArgs("prores_hq");
  assert.equal(a[a.indexOf("-c:v") + 1], "prores_ks");
  assert.equal(a[a.indexOf("-profile:v") + 1], "3");
  assert.equal(a[a.indexOf("-pix_fmt") + 1], "yuv422p10le");
  for (const k of ["-color_primaries", "-color_trc", "-colorspace"]) assert.equal(a[a.indexOf(k) + 1], "bt709");
  assert.match(a[a.indexOf("-vf") + 1], /out_color_matrix=bt709:out_range=tv:flags=accurate_rnd/);
  assert.match(a[a.indexOf("-vf") + 1], /setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709/);
});

test("masterPlan and diskShortfall: a 4K PNG master of 2796 frames does not fit in 19 GiB, ProRes does", () => {
  const base = { w: 2160, h: 3840, frames: 2796, fps: 30, chunk: 300, upload: true, uploadBitrate: 40 };
  const png = masterPlan({ codec: "png", ...base }), pr = masterPlan({ codec: "prores_hq", ...base });
  assert.ok(png.master > 24e9 && png.master < 27e9);
  assert.ok(pr.master < png.master / 2);
  const free = 19 * 2 ** 30;
  assert.match(diskShortfall(png, free, free, true, "png") ?? "", /--master-codec prores_hq/);
  assert.equal(diskShortfall(pr, free, free, true, "prores_hq"), null);
  const noChunk = masterPlan({ codec: "prores_hq", ...base, chunk: undefined });
  assert.ok(noChunk.temp > png.master * 0.9);
  assert.match(diskShortfall(noChunk, 1e12, 1e9, false, "prores_hq") ?? "", /temp folder/);
});

test("frameRange is every frame by default and a checked inclusive a-b otherwise", () => {
  assert.deepEqual(frameRange(undefined, 2796), [0, 2795]);
  assert.deepEqual(frameRange("0-89", 2796), [0, 89]);
  assert.throws(() => frameRange("0-2796", 2796), /--frames/);
  assert.throws(() => frameRange("90-10", 2796), /--frames/);
  assert.throws(() => frameRange("5", 2796), /--frames/);
});
