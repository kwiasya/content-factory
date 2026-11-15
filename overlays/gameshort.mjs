#!/usr/bin/env node
// GameShort (formats/game-mechanics-short) helper. Media never enters the repo: every render
// uses a public dir built inside the Video folder (<local root>/videos/<slug>/build/public:
// the fonts from overlays/public/fonts plus hard links to the Video's assets under
// gs-media/<slug>/, the paths the props name).
//
//   node gameshort.mjs public   --slug <slug>
//       (re)build that public dir
//   node gameshort.mjs coverage --slug <slug> [--video explosion-keyed.mov]
//       write assets/explosion-coverage.json: the keyed explosion's alpha per source frame on a
//       27×48 grid of the 1080×1920 frame (scaled ×1.78, centred), for the title-area rule
//   node gameshort.mjs studio   --slug <slug> [--port 3000]
//       Remotion Studio on that public dir
//   node gameshort.mjs stills   --slug <slug> --props <props.json> --out <dir> --frames hook=50,note=158 [--langs en,ru,de]
//       one composition, only `lang` changes: <dir>/<lang>/<name>.png
//   node gameshort.mjs master   --slug <slug> --props <props.json> --out <dir> --name <base> [--x2] [--edge-fade-ms 5]
//       <out>/<base>-master.mov (lossless: PNG video + PCM 48 kHz), <out>/<base>.mp4 (H.264/AAC) and,
//       with --x2, <out>/<base>-x2.mp4 (the master twice, encoded once: the join is inside one AAC
//       stream). The single MP4 gets a half-sine fade of --edge-fade-ms at both ends of its audio
//       (0 = off) so a player that loops the file with AAC priming or a gap gets a dip, not a click.
//
// Every external command is bounded.
import { execFileSync, spawnSync } from "node:child_process";
import { copyFileSync, linkSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, writeFileSync } from "node:fs";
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
const bounded = join(homedir(), ".claude/scripts/bounded.mjs");
const run = (bin, args, secs = 1800) => execFileSync("node", [bounded, String(secs), "--", bin, ...args], { cwd: here, stdio: "inherit" });
const CONFIG = "--config=remotion.gameshort.config.ts";

const localRoot = process.env.CF_LOCAL_ROOT || join(homedir(), "Movies/content-factory");
const slug = opt("slug");
const videoDir = () => {
  if (!slug) throw new Error("--slug is required");
  return join(localRoot, "videos", slug);
};

const buildPublic = () => {
  const v = videoDir();
  const pub = join(v, "build", "public");
  rmSync(pub, { recursive: true, force: true });
  mkdirSync(join(pub, "fonts"), { recursive: true });
  for (const f of readdirSync(join(here, "public/fonts"))) copyFileSync(join(here, "public/fonts", f), join(pub, "fonts", f));
  const media = join(pub, "gs-media", slug);
  mkdirSync(media, { recursive: true });
  for (const f of readdirSync(join(v, "assets"))) {
    if (f.endsWith(".md")) continue;
    try {
      linkSync(join(v, "assets", f), join(media, f));
    } catch {
      copyFileSync(join(v, "assets", f), join(media, f));
    }
  }
  return pub;
};
const pubFlag = () => `--public-dir=${buildPublic()}`;

if (cmd === "public") {
  console.log(buildPublic());
} else if (cmd === "coverage") {
  const src = join(videoDir(), "assets", opt("video", "explosion-keyed.mov"));
  const gw = 27;
  const gh = 48;
  // The 1080×1920 frame shows the middle 607.5×1080 of the 1920×1080 clip.
  const r = spawnSync("node", [bounded, "300", "--", "ffmpeg", "-v", "error", "-i", src, "-vf",
    `crop=607.5:1080:656.25:0,alphaextract,scale=${gw}:${gh}:flags=area`, "-f", "rawvideo", "-pix_fmt", "gray", "-"],
  { maxBuffer: 1 << 28 });
  if (r.status !== 0) throw new Error(`ffmpeg failed: ${r.stderr}`);
  const buf = r.stdout;
  const n = buf.length / (gw * gh);
  const frames = Array.from({ length: n }, (_, i) => buf.subarray(i * gw * gh, (i + 1) * gw * gh).toString("base64"));
  const out = join(videoDir(), "assets", "explosion-coverage.json");
  writeFileSync(out, JSON.stringify({ format: "gameshort-coverage/1", grid: [gw, gh], canvas: [1080, 1920], frames }));
  console.log(`${out}: ${n} frames`);
} else if (cmd === "studio") {
  run("npx", ["remotion", "studio", "--no-open", `--port=${opt("port", "3000")}`, pubFlag()], 4 * 3600);
} else if (cmd === "stills") {
  const props = JSON.parse(readFileSync(resolve(opt("props")), "utf8"));
  const out = resolve(opt("out"));
  const frames = opt("frames").split(",").map((kv) => kv.split("="));
  const langs = opt("langs", "en").split(",");
  const pub = pubFlag();
  const tmp = join(tmpdir(), `gs-stills-${process.pid}`);
  for (const lang of langs) {
    mkdirSync(join(out, lang), { recursive: true });
    rmSync(tmp, { recursive: true, force: true });
    mkdirSync(tmp, { recursive: true });
    const p = join(tmp, "props.json");
    writeFileSync(p, JSON.stringify({ ...props, lang }));
    run("npx", ["remotion", "render", "GameShort", CONFIG, pub, join(tmp, "f"), "--sequence", "--image-format=png", `--frames=${frames.map((f) => f[1]).join(",")}`, `--props=${p}`]);
    for (const [name, f] of frames) renameSync(join(tmp, "f", `element-${String(f).padStart(3, "0")}.png`), join(out, lang, `${name}.png`));
  }
  rmSync(tmp, { recursive: true, force: true });
} else if (cmd === "master") {
  const propsPath = resolve(opt("props"));
  const props = JSON.parse(readFileSync(propsPath, "utf8"));
  const out = resolve(opt("out"));
  const name = opt("name");
  const fps = 30;
  const fadeMs = Number(opt("edge-fade-ms", "5"));
  const pub = pubFlag();
  const work = join(tmpdir(), `gs-master-${process.pid}`);
  rmSync(work, { recursive: true, force: true });
  mkdirSync(work, { recursive: true });
  mkdirSync(out, { recursive: true });
  run("npx", ["remotion", "render", "GameShort", CONFIG, pub, join(work, "f"), "--sequence", "--image-format=png", "--concurrency=6", `--props=${propsPath}`], 3600);
  run("npx", ["remotion", "render", "GameShort", CONFIG, pub, join(work, "a.wav"), "--codec=wav", `--props=${propsPath}`], 1800);
  const master = join(out, `${name}-master.mov`);
  const dur = props.durationInFrames;
  const secs = dur / fps;
  // The WAV is cut or padded to exactly the video length (sample-exact at 48 kHz).
  const samples = Math.round(secs * 48000);
  run("ffmpeg", ["-v", "error", "-y", "-framerate", String(fps), "-i", join(work, "f", "element-%03d.png"), "-i", join(work, "a.wav"),
    "-map", "0:v", "-map", "1:a", "-c:v", "png", "-pix_fmt", "rgb24",
    "-af", `aresample=48000,apad,atrim=end_sample=${samples}`, "-c:a", "pcm_s24le", "-ar", "48000", master]);
  const enc = (input, file, extra = []) =>
    run("ffmpeg", ["-v", "error", "-y", ...input, ...extra, "-c:v", "libx264", "-preset", "slow", "-crf", "12", "-pix_fmt", "yuv420p",
      "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart",
      "-c:a", "aac", "-b:a", "256k", "-ar", "48000", join(out, file)]);
  const d = fadeMs / 1000;
  enc(["-i", master], `${name}.mp4`, fadeMs > 0 ? ["-af", `afade=t=in:st=0:d=${d}:curve=hsin,afade=t=out:st=${(secs - d).toFixed(6)}:d=${d}:curve=hsin`] : []);
  if (flag("x2")) {
    enc(["-i", master, "-i", master], `${name}-x2.mp4`, ["-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]"]);
  }
  rmSync(work, { recursive: true, force: true });
  console.log(JSON.stringify({ master, mp4: join(out, `${name}.mp4`), x2: flag("x2") ? join(out, `${name}-x2.mp4`) : null }));
} else {
  console.error("usage: node gameshort.mjs public|coverage|studio|stills|master ...  (see the header)");
  process.exit(2);
}
