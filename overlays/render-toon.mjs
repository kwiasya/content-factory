#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { openBrowser, renderFrames, renderMedia, renderStill, selectComposition } from "@remotion/renderer";
import { jobEntry, mergeEntries } from "./src/toon/renderIndex.ts";
import { previewOnlyJob, renderJobs } from "./src/toon/renderJobs.ts";
import { assertTimeline } from "./src/toon/timeline.ts";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "..");
const CALLER_CWD = process.env.INIT_CWD || process.cwd();
process.chdir(HERE);
const LOCK = path.join(os.tmpdir(), "cf-overlays-render.lock");
const CONCURRENCY = 8;
const USAGE =
  "usage: node render-toon.mjs --timeline <video>/toon/timeline.json --out <video>/toon/clips [--aspect 9x16|16x9|both] [--only s01,s03] [--preview] [--concurrency N] [--force]\n" +
  "       node render-toon.mjs --timeline <timeline.json> --out <video>/toon/preview --aspect 9x16|16x9 --preview-only [--frames A:B] [--picture-only|--plate-only] [--stills F1,F2] [--preview-codec h264|png] [--concurrency N] [--gl swangle|angle|egl|swiftshader|vulkan|angle-egl]";

const die = (code, msg) => {
  console.error(`render-toon.mjs: ${msg}`);
  process.exit(code);
};

const parseArgs = (argv) => {
  const a = { aspect: "both", preview: false, force: false, concurrency: CONCURRENCY, only: null, previewOnly: false, frames: null, layers: "all", stills: [], gl: null, previewCodec: "h264" };
  const setLayers = (v) => {
    if (a.layers !== "all") die(2, "--picture-only and --plate-only exclude each other");
    a.layers = v;
  };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    if (k === "--timeline") a.timeline = argv[++i];
    else if (k === "--out") a.out = argv[++i];
    else if (k === "--aspect") a.aspect = argv[++i];
    else if (k === "--only") a.only = String(argv[++i] ?? "").split(",").filter(Boolean);
    else if (k === "--preview") a.preview = true;
    else if (k === "--force") a.force = true;
    else if (k === "--concurrency") a.concurrency = Number(argv[++i]);
    else if (k === "--preview-only") a.previewOnly = true;
    else if (k === "--gl") a.gl = String(argv[++i] ?? "");
    else if (k === "--preview-codec") a.previewCodec = String(argv[++i] ?? "");
    else if (k === "--frames") {
      const m = /^(\d+):(\d+)$/.exec(String(argv[++i] ?? ""));
      if (!m) die(2, "--frames must be A:B (record frames, B exclusive)");
      a.frames = [Number(m[1]), Number(m[2])];
    } else if (k === "--picture-only") setLayers("picture");
    else if (k === "--plate-only") setLayers("plate");
    else if (k === "--stills") {
      const list = String(argv[++i] ?? "").split(",").filter(Boolean);
      if (!list.length || !list.every((x) => /^\d+$/.test(x))) die(2, "--stills must be a comma list of record frames");
      a.stills = list.map(Number);
    }
    else if (k === "-h" || k === "--help") a.help = true;
    else die(2, `unknown argument ${k}\n${USAGE}`);
  }
  return a;
};

const args = parseArgs(process.argv.slice(2));
if (args.help || !args.timeline || !args.out) die(2, USAGE);
if (!["9x16", "16x9", "both"].includes(args.aspect)) die(2, `--aspect must be 9x16, 16x9 or both`);
if (!(Number.isInteger(args.concurrency) && args.concurrency > 0)) die(2, "--concurrency must be a positive integer");
const GL = ["swangle", "angle", "egl", "swiftshader", "vulkan", "angle-egl"];
if (args.gl !== null && !GL.includes(args.gl)) die(2, `--gl must be one of ${GL.join("|")}`);
if (!args.previewOnly && (args.frames || args.layers !== "all" || args.stills.length || args.previewCodec !== "h264"))
  die(2, "--frames, --picture-only, --plate-only, --stills and --preview-codec need --preview-only");
if (!["h264", "png"].includes(args.previewCodec)) die(2, "--preview-codec must be h264 or png");
if (args.previewOnly && (args.aspect === "both" || args.preview || args.only || args.force)) die(2, "--preview-only takes one --aspect and no --preview, --only or --force");

const timelinePath = path.resolve(CALLER_CWD, args.timeline);
const outDir = path.resolve(CALLER_CWD, args.out);
const indexPath = path.join(path.dirname(outDir), "render-index.json");

let timeline;
try {
  timeline = assertTimeline(JSON.parse(fs.readFileSync(timelinePath, "utf8")));
} catch (e) {
  die(2, `bad timeline ${timelinePath}: ${e.message}`);
}
const stylePath = path.join(REPO, "formats/cartoon/style.json");
const styleSha = createHash("sha256").update(fs.readFileSync(stylePath)).digest("hex");
if (timeline.style.sha256 !== styleSha)
  die(2, `${timelinePath} was compiled against another ${path.relative(REPO, stylePath)} (sha256 ${timeline.style.sha256}, now ${styleSha}); recompile it with python -m cf.toon compile`);
const aspects = args.aspect === "both" ? Object.keys(timeline.aspects) : [args.aspect];
for (const a of aspects) if (!timeline.aspects[a]) die(2, `aspect ${a} is not in the timeline`);
if (args.only) {
  const ids = new Set(timeline.shots.map((s) => s.id));
  for (const id of args.only) if (!ids.has(id)) die(2, `--only names an unknown shot ${id}`);
}

const files = (dir) =>
  fs
    .readdirSync(dir, { withFileTypes: true })
    .flatMap((e) => (e.isDirectory() ? files(path.join(dir, e.name)) : [path.join(dir, e.name)]));

const engineHash = (() => {
  const h = createHash("sha256");
  const list = [...files(path.join(HERE, "src/toon")), path.join(HERE, "src/fonts.ts"), path.join(HERE, "package-lock.json"), stylePath]
    .map((f) => [path.relative(REPO, f), f])
    .sort(([a], [b]) => (a < b ? -1 : a > b ? 1 : 0));
  for (const [rel, f] of list) {
    h.update(rel);
    h.update("\0");
    h.update(fs.readFileSync(f));
    h.update("\0");
  }
  return `sha256:${h.digest("hex")}`;
})();

const dp = JSON.parse(fs.readFileSync(stylePath, "utf8")).deadprint;
const jobs = args.previewOnly ? [] : renderJobs(timeline, aspects, { outDir, preview: args.preview, only: args.only ?? undefined, engineHash, dp });
const current = args.previewOnly
  ? new Map()
  : new Map(renderJobs(timeline, Object.keys(timeline.aspects), { outDir, preview: true, engineHash, dp }).map((j) => [j.id, j.hash]));
let previewJob = null;
if (args.previewOnly) {
  try {
    previewJob = previewOnlyJob(timeline, args.aspect, { outDir, layers: args.layers, frames: args.frames, codec: args.previewCodec });
  } catch (e) {
    die(2, e.message);
  }
  for (const f of args.stills) if (f >= timeline.duration_f) die(2, `--stills ${f} is not inside 0:${timeline.duration_f}`);
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const acquireLock = async () => {
  const deadline = Date.now() + 15 * 60 * 1000;
  for (;;) {
    try {
      fs.writeFileSync(LOCK, String(process.pid), { flag: "wx" });
      return;
    } catch {
      const pid = Number(fs.readFileSync(LOCK, "utf8") || 0);
      let alive = false;
      try {
        process.kill(pid, 0);
        alive = true;
      } catch {}
      if (!alive) {
        fs.rmSync(LOCK, { force: true });
        continue;
      }
      if (Date.now() > deadline) die(1, `another render (pid ${pid}) holds ${LOCK}`);
      await sleep(1000);
    }
  }
};
const releaseLock = () => {
  try {
    if (fs.readFileSync(LOCK, "utf8") === String(process.pid)) fs.rmSync(LOCK);
  } catch {}
};

const expectedPix = (job) =>
  ({
    prores_4444: job.alpha ? ["yuva444p10le", "yuva444p12le"] : ["yuv444p10le", "yuv444p12le"],
    png: ["rgba"],
    h264: ["yuv420p"],
  })[job.codec];

const probe = (job) => {
  const out = JSON.parse(
    execFileSync("ffprobe", ["-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,pix_fmt,nb_frames", "-of", "json", job.out], {
      encoding: "utf8",
    }),
  );
  const s = out.streams?.[0];
  if (!s) throw new Error(`${job.id}: ffprobe found no video stream in ${job.out}`);
  const frames = job.codec === "png" ? 1 : Number(s.nb_frames);
  const problems = [];
  if (s.width !== job.width || s.height !== job.height) problems.push(`size ${s.width}x${s.height} != ${job.width}x${job.height}`);
  if (!expectedPix(job).includes(s.pix_fmt)) problems.push(`pix_fmt ${s.pix_fmt} not in ${expectedPix(job).join("|")}`);
  if (frames !== job.frames) problems.push(`frames ${frames} != ${job.frames}`);
  if (problems.length) throw new Error(`${job.id}: ${problems.join("; ")}`);
};

const media = (job) =>
  job.codec === "h264"
    ? { codec: "h264", crf: 16, colorSpace: "bt709" }
    : { codec: "prores", proResProfile: "4444", pixelFormat: job.alpha ? "yuva444p10le" : "yuv444p10le", imageFormat: "png", colorSpace: "bt709" };

const partPath = (out) => {
  const ext = path.extname(out);
  return `${out.slice(0, -ext.length)}.part${ext}`;
};

const started = Date.now();
const verbose = process.env.CF_OVERLAY_VERBOSE === "1";
const logLevel = verbose ? "verbose" : "error";
const summary = args.previewOnly
  ? { preview: null, frames: 0, stills: [], seconds: 0, render_s: 0 }
  : { rendered: 0, cached: 0, failed: 0, seconds: 0, render_s: 0, index: indexPath };
let renderMs = 0;
const timed = async (run) => {
  const t = performance.now();
  try {
    return await run();
  } finally {
    renderMs += performance.now() - t;
  }
};
const entries = [];

const removeBundle = (dir) => {
  if (!dir) return;
  const abs = path.resolve(dir);
  if (path.dirname(abs) === path.resolve(os.tmpdir()) && path.basename(abs).startsWith("remotion-")) fs.rmSync(abs, { recursive: true, force: true });
};

const renderPreviewOnly = async (serveUrl, job) => {
  const t0 = Date.now();
  const composition = await selectComposition({ serveUrl, id: job.compositionId, inputProps: job.inputProps, puppeteerInstance: browser, logLevel });
  if (job.codec === "png") {
    const part = `${job.out}.part`;
    fs.rmSync(part, { recursive: true, force: true });
    fs.mkdirSync(part, { recursive: true });
    await timed(() => renderFrames({
      serveUrl,
      composition,
      inputProps: job.inputProps,
      outputDir: part,
      imageFormat: "png",
      frameRange: job.frameRange,
      concurrency: args.concurrency,
      puppeteerInstance: browser,
      logLevel,
      onStart: () => {},
      onFrameUpdate: () => {},
    }));
    const written = fs.readdirSync(part).filter((f) => f.endsWith(".png")).length;
    if (written !== job.frames) throw new Error(`${job.id}: ${written} PNG frames written, ${job.frames} expected`);
    fs.rmSync(job.out, { recursive: true, force: true });
    fs.renameSync(part, job.out);
  } else {
    const part = partPath(job.out);
    fs.rmSync(part, { force: true });
    await timed(() => renderMedia({
      serveUrl,
      composition,
      inputProps: job.inputProps,
      outputLocation: part,
      concurrency: args.concurrency,
      puppeteerInstance: browser,
      overwrite: true,
      logLevel,
      frameRange: job.frameRange,
      ...media(job),
    }));
    fs.renameSync(part, job.out);
    probe(job);
  }
  summary.preview = job.out;
  summary.frames = job.frames;
  console.error(`render-toon.mjs: rendered ${path.basename(job.out)} (${job.frames} f) in ${((Date.now() - t0) / 1000).toFixed(1)} s`);
  for (const f of args.stills) {
    const still = `${job.out.replace(/\.mp4$/, "")}-f${f}.png`;
    await renderStill({ serveUrl, composition, inputProps: job.inputProps, output: still, frame: f, imageFormat: "png", puppeteerInstance: browser, overwrite: true, logLevel });
    summary.stills.push(still);
  }
};

await acquireLock();
let browser = null;
let serveUrl = null;
let exitCode = 0;
try {
  fs.mkdirSync(outDir, { recursive: true });
  const todo = args.previewOnly ? [previewJob] : jobs.filter((j) => args.force || !fs.existsSync(j.out));
  if (todo.length) {
    console.error(`render-toon.mjs: bundling (rspack) for ${todo.length} job(s)`);
    serveUrl = await bundle({ entryPoint: path.join(HERE, "src/index.ts"), rspack: true, onProgress: () => {} });
    browser = await openBrowser("chrome", { logLevel, ...(args.gl ? { chromiumOptions: { gl: args.gl } } : {}) });
  }
  if (args.previewOnly) await renderPreviewOnly(serveUrl, previewJob);
  for (const job of jobs) {
    const fresh = todo.includes(job);
    try {
      if (fresh) {
        const t0 = Date.now();
        const part = partPath(job.out);
        fs.rmSync(part, { force: true });
        const composition = await selectComposition({ serveUrl, id: job.compositionId, inputProps: job.inputProps, puppeteerInstance: browser, logLevel });
        if (job.codec === "png") {
          await timed(() => renderStill({ serveUrl, composition, inputProps: job.inputProps, output: part, frame: 0, imageFormat: "png", puppeteerInstance: browser, overwrite: true, logLevel }));
        } else {
          await timed(() => renderMedia({
            serveUrl,
            composition,
            inputProps: job.inputProps,
            outputLocation: part,
            concurrency: args.concurrency,
            puppeteerInstance: browser,
            overwrite: true,
            logLevel,
            ...media(job),
          }));
        }
        fs.renameSync(part, job.out);
        console.error(`render-toon.mjs: rendered ${job.id} in ${((Date.now() - t0) / 1000).toFixed(1)} s`);
      }
      probe(job);
      if (fresh) summary.rendered++;
      else summary.cached++;
      entries.push(jobEntry(job, fresh ? "rendered" : "cached"));
    } catch (e) {
      summary.failed++;
      exitCode = 1;
      console.error(`render-toon.mjs: ${job.id} failed: ${e.message}`);
    }
  }
  if (!exitCode && !args.previewOnly) {
    let previous = [];
    try {
      const old = JSON.parse(fs.readFileSync(indexPath, "utf8"));
      if (old.schema === "cf-toon-render-index/1" && old.timeline === timelinePath && Array.isArray(old.entries)) previous = old.entries;
    } catch {}
    const merged = mergeEntries(previous, entries, current, (f) => fs.existsSync(f));
    const index = { schema: "cf-toon-render-index/1", timeline: timelinePath, source_hash: timeline.source_hash, engine_hash: engineHash, entries: merged };
    fs.writeFileSync(indexPath, JSON.stringify(index, null, 2) + "\n");
  }
} catch (e) {
  exitCode = 1;
  console.error(`render-toon.mjs: ${e.stack ?? e.message}`);
} finally {
  if (browser) await browser.close({ silent: true });
  removeBundle(serveUrl);
  releaseLock();
}
summary.seconds = Math.round((Date.now() - started) / 100) / 10;
summary.render_s = Math.round(renderMs / 10) / 100;
console.log(JSON.stringify(summary));
process.exit(exitCode);
