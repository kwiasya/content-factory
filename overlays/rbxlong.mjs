#!/usr/bin/env node
import { execFileSync } from "node:child_process";
import { createHash } from "node:crypto";
import {
  existsSync, linkSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync,
} from "node:fs";
import { homedir } from "node:os";
import { dirname, extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { parseArgs } from "node:util";
import { filePath, stageFile } from "./src/rbxshort/assembly.mjs";

const here = fileURLToPath(new URL(".", import.meta.url));
const readJson = (path) => JSON.parse(readFileSync(path, "utf8"));
const style = readJson(join(here, "../formats/roblox-family-long/style.json"));
const sources = readJson(join(here, "src/rbxshort/font-sources.json"));
const usage = "Usage: node overlays/rbxlong.mjs render <rbxlong.json> --out <video.mp4>";

function run(bin, args, seconds) {
  execFileSync(process.execPath, [join(homedir(), ".claude/scripts/bounded.mjs"), String(seconds), "--", bin, ...args], {
    cwd: here, stdio: "inherit",
  });
}

function stageFonts(pub) {
  const local = process.env.CF_LOCAL_ROOT || join(homedir(), "Movies/content-factory");
  for (const [key, pin] of Object.entries(sources)) {
    const asset = style.fonts[key === "title" ? style.chapter_card.font : style.chapter_card.emoji_font].file;
    const cache = join(local, "channels/roblox-family/assembler", asset);
    const dest = join(pub, asset);
    if (existsSync(cache)) {
      stageFile(cache, pub, asset);
    } else {
      mkdirSync(dirname(dest), { recursive: true });
      run("curl", ["-fsSL", pin.url, "-o", dest], 120);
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
    // Exclusive staging catches a duplicate index even when padding differs.
    stageFile(filePath(folder, file, "frame"), pub, `frames/${Number(match[1])}${ext}`);
  }
}

function checkSpan({ at, frames }, total) {
  if (!Number.isSafeInteger(at) || at < 0 || !Number.isSafeInteger(frames) || frames < 1 || at + frames > total) {
    throw new Error(`Insert at ${at} for ${frames} frames exceeds the episode timeline`);
  }
}

function stageProps(props, dir, pub) {
  const { fps, frame_ext, total_frames, cards, inserts } = props;
  if (![30, 60].includes(fps)) throw new Error("fps must be 30 or 60");
  for (const card of cards) {
    checkSpan(card, total_frames);
    const words = card.text.trim().split(/\s+/u);
    if (card.frames !== style.chapter_card.frames || !style.chapter_card.emoji.includes(words.pop())
      || words.length < 1 || words.length > style.chapter_card.max_words) {
      throw new Error(`Invalid chapter card at frame ${card.at}: ${card.text}`);
    }
  }
  const staged = inserts.map((insert, i) => {
    checkSpan(insert, total_frames);
    if (!["phone_screen", "time_card", "day_night", "shatter_card"].includes(insert.type)) {
      throw new Error(`Unknown insert type: ${insert.type}`);
    }
    if (!insert.image) return insert;
    const path = filePath(dir, insert.image, "insert image");
    return { ...insert, image: stageFile(path, pub, `inserts/${i}${extname(path)}`) };
  });
  stageFrames(props, dir, pub);
  stageFonts(pub);
  return { fps, frame_ext, total_frames, cards, inserts: staged, staged: true };
}

function chapterMetadata({ chapters, total_frames, fps }) {
  const lines = [";FFMETADATA1"];
  for (const [i, { title, start_frame: start }] of chapters.entries()) {
    const end = chapters[i + 1]?.start_frame ?? total_frames;
    if (typeof title !== "string" || !title.trim() || !Number.isSafeInteger(start) || (i === 0 && start !== 0)
      || end <= start || end > total_frames) throw new Error(`Invalid chapter at index ${i}`);
    const escaped = title.replace(/\r\n?/g, "\n").replace(/[\\=;#\n]/g, (char) => "\\" + char);
    lines.push("[CHAPTER]", `TIMEBASE=1/${fps}`, `START=${start}`, `END=${end}`, `title=${escaped}`);
  }
  return lines.join("\n") + "\n";
}

function main() {
  const { positionals, values } = parseArgs({
    allowPositionals: true, options: { out: { type: "string" }, help: { type: "boolean", short: "h" } },
  });
  if (values.help) return console.log(usage);
  if (positionals.length !== 2 || positionals[0] !== "render" || !values.out) throw new Error(usage);
  const path = resolve(positionals[1]);
  const props = readJson(path);
  const out = resolve(values.out);
  if (existsSync(out)) throw new Error(`Output already exists: ${out}`);
  const audio = props.audio == null ? null : filePath(dirname(path), props.audio, "audio");
  const metadata = chapterMetadata(props);
  mkdirSync(dirname(out), { recursive: true });
  const work = mkdtempSync(join(dirname(out), ".rbxlong-"));
  try {
    const pub = join(work, "public");
    const stagedPath = join(work, "props.json");
    writeFileSync(stagedPath, JSON.stringify(stageProps(props, dirname(path), pub)));
    const ffmeta = join(work, "chapters.ffmeta");
    writeFileSync(ffmeta, metadata);
    const picture = join(work, "picture.mp4");
    run(join(here, "node_modules/.bin/remotion"), [
      "render", "src/index.ts", "RbxLong", picture, "--config=remotion.rbxlong.config.ts",
      `--public-dir=${pub}`, `--props=${stagedPath}`, "--codec=h264", "--crf=17", "--pixel-format=yuv420p",
      "--muted", "--image-format=png", "--concurrency=4",
    ], 3600);
    const target = join(work, "final.mp4");
    const audioArgs = audio ? ["-i", audio] : [];
    const audioMap = audio ? ["-map", "2:a:0", "-af",
      `aresample=48000,apad,atrim=end_sample=${props.total_frames * (48000 / props.fps)}`,
      "-c:a", "aac", "-b:a", "256k"] : [];
    run("ffmpeg", [
      "-nostdin", "-hide_banner", "-loglevel", "error", "-i", picture, "-f", "ffmetadata", "-i", ffmeta,
      ...audioArgs, "-map", "0:v:0", ...audioMap, "-map_chapters", "1", "-c:v", "copy", "-movflags", "+faststart", target,
    ], 1800);
    linkSync(target, out);
    console.log(JSON.stringify({ mp4: out, fps: props.fps, frames: props.total_frames, chapters: props.chapters.length }));
  } finally {
    rmSync(work, { recursive: true, force: true });
  }
}

try {
  main();
} catch (error) {
  console.error(`rbxlong: ${error.message}`);
  process.exitCode = 1;
}
