#!/usr/bin/env node
import { spawn } from "node:child_process";
import console from "node:console";
import { createHash } from "node:crypto";
import { once } from "node:events";
import {
  existsSync, linkSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync,
} from "node:fs";
import { constants, homedir } from "node:os";
import { dirname, extname, join, resolve } from "node:path";
import process from "node:process";
import { fileURLToPath, URL } from "node:url";
import { parseArgs } from "node:util";
import { canvasScale, filePath, stageFile } from "./src/rbxshort/assembly.mjs";
import { chapterMetadata, validateOverlays } from "./src/rbxlong/assembly.mjs";

const here = fileURLToPath(new URL(".", import.meta.url));
const readJson = (path) => JSON.parse(readFileSync(path, "utf8"));
const style = readJson(join(here, "../formats/roblox-family-long/style.json"));
const sources = readJson(join(here, "src/rbxshort/font-sources.json"));
const usage = "Usage: node overlays/rbxlong.mjs render <rbxlong.json> --out <video.mp4> [--canvas final|preview]\n"
  + "--canvas final (the default) renders 3840x2160 from 2x Blender frames; preview keeps 1920x1080.";

let activeCommand;

async function run(bin, args, seconds) {
  activeCommand = spawn(process.execPath, [fileURLToPath(new URL("./bounded.mjs", import.meta.url)), String(seconds), "--", bin, ...args], {
    cwd: here, stdio: "inherit",
  });
  try {
    const [code, signal] = await once(activeCommand, "close");
    if (code !== 0) throw new Error(`${bin} exited with ${signal ?? code}`);
  } finally {
    activeCommand = undefined;
  }
}

async function stageFonts(pub) {
  const local = process.env.CF_LOCAL_ROOT || join(homedir(), "Movies/content-factory");
  for (const [key, pin] of Object.entries(sources)) {
    const asset = style.fonts[key === "title" ? style.chapter_card.font : style.chapter_card.emoji_font].file;
    const cache = join(local, "channels/roblox-family/assembler", asset);
    const dest = join(pub, asset);
    if (existsSync(cache)) {
      stageFile(cache, pub, asset);
    } else {
      mkdirSync(dirname(dest), { recursive: true });
      await run("curl", ["-fsSL", pin.url, "-o", dest], 120);
    }
    if (createHash("sha256").update(readFileSync(dest)).digest("hex") !== pin.sha256) {
      throw new Error(`Font does not match its pinned sha256: ${asset}`);
    }
  }
}

function stageFrames(props, dir, pub) {
  const { frames, frame_ext: ext, total_frames: total } = props;
  if (![".webp", ".png"].includes(ext) || !Number.isSafeInteger(total) || total <= 0) {
    throw new Error("Expected frame_ext .webp or .png and a positive total_frames");
  }
  const folder = resolve(dir, frames);
  const files = readdirSync(folder).filter((f) => !f.startsWith(".") && /\.(webp|png)$/i.test(f));
  if (files.length !== total) throw new Error(`Expected ${total} frames in ${folder}, found ${files.length}`);
  for (const file of files) {
    const match = /^(\d+)(\.webp|\.png)$/.exec(file.toLowerCase());
    if (!match || match[2] !== ext || Number(match[1]) >= total) throw new Error(`Unexpected episode frame: ${file}`);
    stageFile(filePath(folder, file, "frame"), pub, `frames/${Number(match[1])}${ext}`);
  }
}

async function stageProps(props, dir, pub) {
  const { fps, frame_ext, total_frames, cards, inserts, pov_cards = [] } = props;
  if (![30, 60].includes(fps)) throw new Error("fps must be 30 or 60");
  validateOverlays(props, style.chapter_card, style.pov_card);
  const staged = inserts.map((insert, i) => {
    if (!insert.image) return insert;
    const path = filePath(dir, insert.image, "insert image");
    return { ...insert, image: stageFile(path, pub, `inserts/${i}${extname(path)}`) };
  });
  stageFrames(props, dir, pub);
  await stageFonts(pub);
  return { fps, frame_ext, total_frames, cards, pov_cards, inserts: staged, staged: true };
}

async function main() {
  const { positionals, values } = parseArgs({
    allowPositionals: true,
    options: { out: { type: "string" }, canvas: { type: "string" }, help: { type: "boolean", short: "h" } },
  });
  if (values.help) return console.log(usage);
  if (positionals.length !== 2 || positionals[0] !== "render" || !values.out) throw new Error(usage);
  const scale = canvasScale(style.canvases, values.canvas, "roblox-family-long");
  const path = resolve(positionals[1]);
  const props = readJson(path);
  const out = resolve(values.out);
  if (existsSync(out)) throw new Error(`Output already exists: ${out}`);
  const audio = props.audio == null ? null : filePath(dirname(path), props.audio, "audio");
  const metadata = chapterMetadata(props);
  mkdirSync(dirname(out), { recursive: true });
  const work = mkdtempSync(join(dirname(out), ".rbxlong-"));
  const cleanup = () => rmSync(work, { recursive: true, force: true });
  const onSignal = (signal) => {
    activeCommand?.kill(signal);
    cleanup();
    process.exit(128 + constants.signals[signal]);
  };
  const signals = ["SIGTERM", "SIGINT", "SIGHUP"];
  for (const signal of signals) process.on(signal, onSignal);
  try {
    const pub = join(work, "public");
    const stagedPath = join(work, "props.json");
    writeFileSync(stagedPath, JSON.stringify(await stageProps(props, dirname(path), pub)));
    const ffmeta = join(work, "chapters.ffmeta");
    writeFileSync(ffmeta, metadata);
    const picture = join(work, "picture.mp4");
    await run(join(here, "node_modules/.bin/remotion"), [
      "render", "src/index.ts", "RbxLong", picture, "--config=remotion.rbxlong.config.ts",
      `--public-dir=${pub}`, `--props=${stagedPath}`, "--codec=h264", "--crf=17", "--pixel-format=yuv420p",
      "--muted", "--image-format=png", "--concurrency=4", `--scale=${scale}`,
    ], 3600);
    const target = join(work, "final.mp4");
    const audioArgs = audio ? ["-i", audio] : [];
    const audioMap = audio ? ["-map", "2:a:0", "-af",
      `aresample=48000,apad,atrim=end_sample=${props.total_frames * (48000 / props.fps)}`,
      "-c:a", "aac", "-b:a", "256k"] : [];
    await run("ffmpeg", [
      "-nostdin", "-hide_banner", "-loglevel", "error", "-i", picture, "-f", "ffmetadata", "-i", ffmeta,
      ...audioArgs, "-map", "0:v:0", ...audioMap, "-map_chapters", "1", "-c:v", "copy", "-movflags", "+faststart", target,
    ], 1800);
    linkSync(target, out);
    console.log(JSON.stringify({ mp4: out, fps: props.fps, frames: props.total_frames, chapters: props.chapters.length }));
  } finally {
    for (const signal of signals) process.off(signal, onSignal);
    cleanup();
  }
}

try {
  await main();
} catch (error) {
  console.error(`rbxlong: ${error.message}`);
  process.exitCode = 1;
}
