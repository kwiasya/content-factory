#!/usr/bin/env node
// GameShort (formats/game-mechanics-short) helper.
//
//   node gameshort.mjs stage  --slug minecraft-wheat
//       copy ~/Movies/content-factory/videos/<slug>/assets/* into public/gs-media/<slug>/ (ignored by git)
//   node gameshort.mjs stills --props <props.json> --out <dir> --frames hook=50,note=158 [--langs en,ru,de]
//       one composition, only `lang` changes: <dir>/<lang>/<name>.png
//   node gameshort.mjs master --props <props.json> --out <dir> --name <base> [--master-dir <dir>] [--x2]
//       lossless master (<base>-master.mov in --master-dir, default --out: PNG video + PCM 48 kHz, ~1 GB per 12 s) from a PNG sequence and a WAV,
//       the H.264/AAC delivery <base>.mp4 and, with --x2, <base>-x2.mp4 (the master played twice,
//       encoded once so the join is inside one AAC stream)
//
// Rendering runs Remotion's CLI from this folder; every external command is bounded.
import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { join, resolve } from "node:path";

const here = new URL(".", import.meta.url).pathname;
const argv = process.argv.slice(2);
const cmd = argv[0];
const opt = (k, d) => {
  const i = argv.indexOf(`--${k}`);
  return i < 0 ? d : argv[i + 1];
};
const flag = (k) => argv.includes(`--${k}`);
const CONFIG = "--config=remotion.gameshort.config.ts";
const run = (bin, args, secs = 1800) =>
  execFileSync("node", [join(homedir(), ".claude/scripts/bounded.mjs"), String(secs), "--", bin, ...args], { cwd: here, stdio: "inherit" });

const localRoot = process.env.CF_LOCAL_ROOT || join(homedir(), "Movies/content-factory");

if (cmd === "stage") {
  const slug = opt("slug");
  if (!slug) throw new Error("--slug is required");
  const from = join(localRoot, "videos", slug, "assets");
  const to = join(here, "public/gs-media", slug);
  mkdirSync(to, { recursive: true });
  for (const f of readdirSync(from)) if (!f.endsWith(".md")) copyFileSync(join(from, f), join(to, f));
  console.log(`staged ${from} -> ${to}`);
} else if (cmd === "stills") {
  const props = JSON.parse(readFileSync(resolve(opt("props")), "utf8"));
  const out = resolve(opt("out"));
  const frames = opt("frames").split(",").map((kv) => kv.split("="));
  const langs = opt("langs", "en").split(",");
  const tmp = join(tmpdir(), `gs-stills-${process.pid}`);
  for (const lang of langs) {
    mkdirSync(join(out, lang), { recursive: true });
    rmSync(tmp, { recursive: true, force: true });
    mkdirSync(tmp, { recursive: true });
    const p = join(tmp, "props.json");
    writeFileSync(p, JSON.stringify({ ...props, lang }));
    run("npx", ["remotion", "render", "GameShort", CONFIG, join(tmp, "f"), "--sequence", "--image-format=png", `--frames=${frames.map((f) => f[1]).join(",")}`, `--props=${p}`]);
    for (const [name, f] of frames) renameSync(join(tmp, "f", `element-${String(f).padStart(3, "0")}.png`), join(out, lang, `${name}.png`));
  }
  rmSync(tmp, { recursive: true, force: true });
} else if (cmd === "master") {
  const propsPath = resolve(opt("props"));
  const props = JSON.parse(readFileSync(propsPath, "utf8"));
  const out = resolve(opt("out"));
  const name = opt("name");
  const fps = 30;
  const work = join(tmpdir(), `gs-master-${process.pid}`);
  rmSync(work, { recursive: true, force: true });
  mkdirSync(work, { recursive: true });
  mkdirSync(out, { recursive: true });
  run("npx", ["remotion", "render", "GameShort", CONFIG, join(work, "f"), "--sequence", "--image-format=png", "--concurrency=6", `--props=${propsPath}`], 3600);
  run("npx", ["remotion", "render", "GameShort", CONFIG, join(work, "a.wav"), "--codec=wav", `--props=${propsPath}`], 1800);
  const masterDir = resolve(opt("master-dir", out));
  mkdirSync(masterDir, { recursive: true });
  const master = join(masterDir, `${name}-master.mov`);
  const dur = props.durationInFrames;
  // The WAV is cut or padded to exactly the video length (sample-exact at 48 kHz).
  const samples = Math.round((dur / fps) * 48000);
  run("ffmpeg", ["-v", "error", "-y", "-framerate", String(fps), "-i", join(work, "f", "element-%03d.png"), "-i", join(work, "a.wav"),
    "-map", "0:v", "-map", "1:a", "-c:v", "png", "-pix_fmt", "rgb24",
    "-af", `aresample=48000,apad,atrim=end_sample=${samples}`, "-c:a", "pcm_s24le", "-ar", "48000", master]);
  const enc = (input, file, extra = []) =>
    run("ffmpeg", ["-v", "error", "-y", ...input, ...extra, "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-pix_fmt", "yuv420p",
      "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart",
      "-c:a", "aac", "-b:a", "256k", "-ar", "48000", join(out, file)]);
  enc(["-i", master], `${name}.mp4`);
  if (flag("x2")) {
    enc(["-i", master, "-i", master], `${name}-x2.mp4`, ["-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]"]);
  }
  rmSync(work, { recursive: true, force: true });
  console.log(JSON.stringify({ master, mp4: join(out, `${name}.mp4`), x2: flag("x2") ? join(out, `${name}-x2.mp4`) : null }));
} else {
  console.error("usage: node gameshort.mjs stage|stills|master ...  (see the header)");
  process.exit(2);
}
