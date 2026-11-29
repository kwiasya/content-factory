#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  existsSync, linkSync, mkdirSync, mkdtempSync, readFileSync, renameSync, rmSync, writeFileSync,
} from "node:fs";
import { homedir, tmpdir } from "node:os";
import { dirname, extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { readInputs, stageFile } from "./src/rbxshort/assembly.mjs";

const here = fileURLToPath(new URL(".", import.meta.url));
const root = resolve(here, "..");
const style = JSON.parse(readFileSync(join(root, "formats/roblox-family/style.json"), "utf8"));
const fontSources = JSON.parse(readFileSync(join(here, "src/rbxshort/font-sources.json"), "utf8"));
const bounded = fileURLToPath(new URL("./bounded.mjs", import.meta.url));
const remotion = join(here, "node_modules/.bin/remotion");
const entry = "src/index.ts";
const composition = "RbxShort";
const config = "--config=remotion.rbxshort.config.ts";
const usage = `Usage
  node overlays/rbxshort.mjs render --props FILE --out DIR [--name NAME] [--frames START-END] [--master] [--canvas test|final]
  node overlays/rbxshort.mjs stills --props FILE --out DIR --frames phone=30,shatter=60 [--canvas test|final]
  node overlays/rbxshort.mjs studio --props FILE [--port 3000] [--no-open]
See overlays/src/rbxshort/README.md for props and examples.`;

function run(bin, args, seconds, { capture = false, env = process.env } = {}) {
  return execFileSync(process.execPath, [bounded, String(seconds), "--", bin, ...args], {
    cwd: here,
    env,
    encoding: "utf8",
    stdio: ["ignore", capture ? "pipe" : "inherit", "inherit"],
  });
}

function canonicalInserts() {
  return JSON.parse(run(process.env.CF_PYTHON || "python3", [
    "-c", "import json; from cf.rbx.episode import INSERTS; print(json.dumps(INSERTS))",
  ], 10, { capture: true, env: { ...process.env, PYTHONPATH: join(root, "src"), PYTHONDONTWRITEBYTECODE: "1" } }));
}

function stageFonts(publicDir) {
  const localRoot = process.env.CF_LOCAL_ROOT || join(homedir(), "Movies/content-factory");
  const fontDir = join(localRoot, "channels/roblox-family/assembler");
  mkdirSync(fontDir, { recursive: true });
  const sha256 = (file) => createHash("sha256").update(readFileSync(file)).digest("hex");
  for (const [key, { url, sha256: expected }] of Object.entries(fontSources)) {
    const asset = style.fonts[key].file;
    const source = join(fontDir, asset);
    if (existsSync(source) && sha256(source) !== expected) throw new Error(`Font cache ${source} does not match its pinned sha256; delete it to refetch`);
    if (!existsSync(source)) {
      mkdirSync(dirname(source), { recursive: true });
      const download = mkdtempSync(join(dirname(source), ".download-"));
      try {
        const temp = join(download, "font");
        run("curl", ["-fsSL", url, "-o", temp], 120);
        if (sha256(temp) !== expected) throw new Error(`Downloaded ${url} does not match its pinned sha256`);
        renameSync(temp, source);
      } finally {
        rmSync(download, { recursive: true, force: true });
      }
    }
    stageFile(source, publicDir, asset);
  }
}

function stageProps(inputs, work, studio) {
  const publicDir = join(work, "public");
  stageFonts(publicDir);
  const frames = inputs.frames.map((source, i) => stageFile(source, publicDir, `frames/${i}.png`));
  const inserts = inputs.inserts.map(({ image, ...insert }, i) => image
    ? { ...insert, image: stageFile(image, publicDir, `inserts/${i}${extname(image).toLowerCase()}`) }
    : insert);
  const audio = studio && inputs.audio ? stageFile(inputs.audio, publicDir, "audio/mix.wav") : null;
  const propsPath = join(work, "props.json");
  const world = inputs.format === "roblox-world" ? { format: inputs.format, bubbles: inputs.bubbles } : {};
  writeFileSync(propsPath, JSON.stringify({ ...world, title: inputs.title, fps: inputs.fps, layout: inputs.layout, frames, inserts, audio, localFonts: true }));
  return { publicDir, flags: [`--props=${propsPath}`, config] };
}

function bundleOnce(publicDir, work) {
  const bundle = join(work, "bundle");
  run(remotion, ["bundle", entry, `--public-dir=${publicDir}`, `--out-dir=${bundle}`, config], 600);
  return bundle;
}

function canvasScale(format, canvas) {
  if (canvas === undefined) return [];
  const { canvases } = JSON.parse(readFileSync(join(root, "formats", format, "style.json"), "utf8"));
  const scale = canvases?.[canvas]?.scale;
  if (!Number.isFinite(scale)) {
    throw new Error(`--canvas ${canvas}: formats/${format}/style.json has canvases ${Object.keys(canvases ?? {}).join(", ") || "none"}`);
  }
  return [`--scale=${scale}`];
}

const safeName = (name) => /^[a-zA-Z0-9][a-zA-Z0-9_-]*$/.test(name);

function renderRange(value, count) {
  if (value === undefined) return [0, count - 1];
  const match = /^(\d+)-(\d+)$/.exec(value);
  if (!match) throw new Error("--frames must be START-END (both inclusive)");
  const [start, end] = match.slice(1).map(Number);
  if (start > end || end >= count) throw new Error(`--frames must be within 0..${count - 1}`);
  return [start, end];
}

function requestedStills(value, count) {
  if (!value) throw new Error("stills requires --frames NAME=FRAME,NAME=FRAME");
  const names = new Set();
  return value.split(",").map((item) => {
    const [name, frame, extra] = item.split("=");
    if (!safeName(name) || !/^\d+$/.test(frame ?? "") || extra !== undefined || Number(frame) >= count) {
      throw new Error(`Invalid still '${item}': expected NAME=FRAME within 0..${count - 1}`);
    }
    if (names.has(name.toLowerCase())) throw new Error(`Duplicate still name: ${name}`);
    names.add(name.toLowerCase());
    return { name: `${name}.png`, frame: Number(frame) };
  });
}

function verifyWav(path) {
  const probe = JSON.parse(run("ffprobe", [
    "-v", "error", "-show_entries", "format=format_name:stream=codec_type", "-of", "json", path,
  ], 15, { capture: true }));
  if (probe.format?.format_name !== "wav" || !probe.streams?.some((stream) => stream.codec_type === "audio")) {
    throw new Error(`audio must be a WAV file: ${path}`);
  }
}

function muxVideo(picture, target, inputs, start, end, videoArgs, audioArgs) {
  const samplesPerFrame = 48000 / inputs.fps;
  const audio = inputs.audio ? ["-map", "1:a:0", "-af",
    `aresample=48000,apad,atrim=start_sample=${start * samplesPerFrame}:end_sample=${(end + 1) * samplesPerFrame},asetpts=PTS-STARTPTS`,
    ...audioArgs] : [];
  run("ffmpeg", [
    "-nostdin", "-hide_banner", "-loglevel", "error", "-i", picture,
    ...(inputs.audio ? ["-i", inputs.audio] : []), "-map", "0:v:0", ...audio, ...videoArgs, target,
  ], 1800);
}

function publish(work, out, names) {
  const published = [];
  try {
    for (const name of names) {
      const file = join(out, name);
      linkSync(join(work, name), file);
      published.push(file);
    }
  } catch (error) {
    published.forEach((file) => rmSync(file));
    throw error;
  }
}

function main() {
  const { positionals, values } = parseArgs({
    allowPositionals: true,
    options: {
      props: { type: "string" }, out: { type: "string" }, name: { type: "string" }, frames: { type: "string" },
      master: { type: "boolean" }, canvas: { type: "string" }, port: { type: "string" }, "no-open": { type: "boolean" },
      help: { type: "boolean", short: "h" },
    },
  });
  if (values.help) {
    console.log(usage);
    return;
  }
  const [command] = positionals;
  if (!["render", "stills", "studio"].includes(command) || positionals.length !== 1 || !values.props) {
    throw new Error(usage);
  }

  const propsPath = resolve(values.props);
  const data = JSON.parse(readFileSync(propsPath, "utf8"));
  const inputs = readInputs(data, dirname(propsPath), canonicalInserts());
  if (inputs.audio) verifyWav(inputs.audio);
  if (!existsSync(remotion)) throw new Error("Run npm ci in overlays/ to install Remotion");

  if (command === "studio") {
    const work = mkdtempSync(join(tmpdir(), "rbxshort-studio-"));
    try {
      const { publicDir, flags } = stageProps(inputs, work, true);
      flags.push(`--public-dir=${publicDir}`);
      if (values.port) flags.push(`--port=${values.port}`);
      if (values["no-open"]) flags.push("--no-open");
      run(remotion, ["studio", entry, "--force-new", ...flags], 3600);
    } finally {
      rmSync(work, { recursive: true, force: true });
    }
    return;
  }

  if (!values.out) throw new Error("--out is required");
  const scale = canvasScale(inputs.format, values.canvas);
  const out = resolve(values.out);
  const name = values.name ?? "rbxshort";
  if (!safeName(name)) throw new Error("--name must use letters, digits, dashes and underscores");

  const stills = command === "stills" ? requestedStills(values.frames, inputs.frames.length) : [];
  const outputNames = command === "stills" ? stills.map((still) => still.name)
    : values.master ? [`${name}.mp4`, `${name}-master.mov`] : [`${name}.mp4`];
  for (const file of outputNames) {
    if (existsSync(join(out, file))) throw new Error(`Output already exists: ${join(out, file)}`);
  }
  const range = command === "render" ? renderRange(values.frames, inputs.frames.length) : null;

  mkdirSync(out, { recursive: true });
  const work = mkdtempSync(join(out, ".rbxshort-"));
  try {
    const { publicDir, flags } = stageProps(inputs, work, false);
    const bundle = bundleOnce(publicDir, work);
    if (command === "stills") {
      for (const still of stills) {
        run(remotion, [
          "still", bundle, composition, join(work, still.name), ...flags,
          `--frame=${still.frame}`, "--image-format=png", ...scale,
        ], 180);
      }
      publish(work, out, outputNames);
      console.log(JSON.stringify({ stills: outputNames.map((file) => join(out, file)) }));
      return;
    }

    const [start, end] = range;
    const keepMaster = Boolean(values.master);
    const codec = keepMaster ? ["--codec=prores", "--prores-profile=hq", "--pixel-format=yuv422p10le"]
      : ["--codec=h264", "--crf=17", "--pixel-format=yuv420p"];
    const picture = join(work, "source", keepMaster ? "picture.mov" : "picture.mp4");
    mkdirSync(dirname(picture));
    run(remotion, [
      "render", bundle, composition, picture, ...flags, ...codec, "--muted",
      "--image-format=png", "--concurrency=4", `--frames=${start}-${end}`, ...scale,
    ], 3600);

    const mp4 = join(work, outputNames[0]);
    const encode = keepMaster ? ["-c:v", "libx264", "-crf", "17", "-preset", "medium", "-pix_fmt", "yuv420p"]
      : ["-c:v", "copy"];
    muxVideo(picture, mp4, inputs, start, end, [
      ...encode, "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart",
    ], ["-c:a", "aac", "-b:a", "256k"]);
    if (keepMaster) {
      muxVideo(picture, join(work, outputNames[1]), inputs, start, end, ["-c:v", "copy"], ["-c:a", "pcm_s24le"]);
    }
    publish(work, out, outputNames);
    console.log(JSON.stringify({
      mp4: join(out, outputNames[0]), master: keepMaster ? join(out, outputNames[1]) : null,
      fps: inputs.fps, frames: end - start + 1,
    }));
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
}

try {
  main();
} catch (error) {
  console.error(`rbxshort: ${error.message}`);
  process.exitCode = 1;
}
