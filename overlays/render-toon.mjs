#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { bundle } from "@remotion/bundler";
import { openBrowser, renderMedia, renderStill, selectComposition } from "@remotion/renderer";
import { jobEntry, mergeEntries } from "./src/toon/renderIndex.ts";
import { renderJobs } from "./src/toon/renderJobs.ts";
import { assertTimeline } from "./src/toon/timeline.ts";

const HERE = path.dirname(fileURLToPath(import.meta.url));
const REPO = path.resolve(HERE, "..");
const CALLER_CWD = process.env.INIT_CWD || process.cwd();
process.chdir(HERE);
const LOCK = path.join(os.tmpdir(), "cf-overlays-render.lock");
const USAGE =
  "usage: node render-toon.mjs --timeline <video>/toon/timeline.json --out <video>/toon/clips [--aspect 9x16|16x9|both] [--only s01,s03] [--preview] [--concurrency N] [--force]";

const die = (code, msg) => {
  console.error(`render-toon.mjs: ${msg}`);
  process.exit(code);
};

const parseArgs = (argv) => {
  const a = { aspect: "both", preview: false, force: false, concurrency: 2, only: null };
  for (let i = 0; i < argv.length; i++) {
    const k = argv[i];
    if (k === "--timeline") a.timeline = argv[++i];
    else if (k === "--out") a.out = argv[++i];
    else if (k === "--aspect") a.aspect = argv[++i];
    else if (k === "--only") a.only = String(argv[++i] ?? "").split(",").filter(Boolean);
    else if (k === "--preview") a.preview = true;
    else if (k === "--force") a.force = true;
    else if (k === "--concurrency") a.concurrency = Number(argv[++i]);
    else if (k === "-h" || k === "--help") a.help = true;
    else die(2, `unknown argument ${k}\n${USAGE}`);
  }
  return a;
};

const args = parseArgs(process.argv.slice(2));
if (args.help || !args.timeline || !args.out) die(2, USAGE);
if (!["9x16", "16x9", "both"].includes(args.aspect)) die(2, `--aspect must be 9x16, 16x9 or both`);
if (!(Number.isInteger(args.concurrency) && args.concurrency > 0)) die(2, "--concurrency must be a positive integer");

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
const jobs = renderJobs(timeline, aspects, { outDir, preview: args.preview, only: args.only ?? undefined, engineHash, dp });
const current = new Map(renderJobs(timeline, Object.keys(timeline.aspects), { outDir, preview: true, engineHash, dp }).map((j) => [j.id, j.hash]));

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
const summary = { rendered: 0, cached: 0, failed: 0, seconds: 0, index: indexPath };
const entries = [];

await acquireLock();
let browser = null;
let exitCode = 0;
try {
  fs.mkdirSync(outDir, { recursive: true });
  const todo = jobs.filter((j) => args.force || !fs.existsSync(j.out));
  let serveUrl = null;
  if (todo.length) {
    console.error(`render-toon.mjs: bundling (rspack) for ${todo.length} job(s)`);
    serveUrl = await bundle({ entryPoint: path.join(HERE, "src/index.ts"), rspack: true, onProgress: () => {} });
    browser = await openBrowser("chrome", { logLevel });
  }
  for (const job of jobs) {
    const fresh = todo.includes(job);
    try {
      if (fresh) {
        const t0 = Date.now();
        const part = partPath(job.out);
        fs.rmSync(part, { force: true });
        const composition = await selectComposition({ serveUrl, id: job.compositionId, inputProps: job.inputProps, puppeteerInstance: browser, logLevel });
        if (job.codec === "png") {
          await renderStill({ serveUrl, composition, inputProps: job.inputProps, output: part, frame: 0, imageFormat: "png", puppeteerInstance: browser, overwrite: true, logLevel });
        } else {
          await renderMedia({
            serveUrl,
            composition,
            inputProps: job.inputProps,
            outputLocation: part,
            concurrency: args.concurrency,
            puppeteerInstance: browser,
            overwrite: true,
            logLevel,
            ...media(job),
          });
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
  if (!exitCode) {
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
  releaseLock();
}
summary.seconds = Math.round((Date.now() - started) / 100) / 10;
console.log(JSON.stringify(summary));
process.exit(exitCode);
