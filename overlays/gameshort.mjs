#!/usr/bin/env node
// GameShort (formats/game-mechanics-short) helper. Media never enters the repo: every render
// uses a public dir built inside the Video folder (<local root>/videos/<slug>/build/public:
// the fonts from overlays/public/fonts plus hard links to the Video's assets under
// gs-media/<slug>/, the paths the props name).
//
//   node gameshort.mjs public   --slug <slug>
//       (re)build that public dir
//   node gameshort.mjs props    --slug <slug> --out <props.json> [--lang en] [--audio <public path>] [--boom] [--cuts 28.08,64.2] [--captions <file>] [--plate <file>] [--vo <file>] [--no-captions]
//       full GameShort props from video.json, cues-<lang>.json, the vo and the plate's per-frame
//       anchors (each note's anchor keyed on every frame it is drawn, src/gameshort/props.ts).
//       The plate and the audio must be in assets/ (hard links) so they reach gs-media/<slug>/.
//       --audio sets vo.<lang>.audio (default: none); explosion.audio is added only with --boom
//       (leave it out when --audio is a final mix that already carries the boom); --cuts lists
//       the scene's cuts (s), see cues.ts (default: video.json "cuts"); --captions (relative to the
//       Video folder; default: video.json paths.captions[lang]) gives caption-only word times; --vo (relative
//       to the Video folder) replaces paths.vo[lang], e.g. a caption file with the written words when the vo
//       holds the spoken forms.
//   node gameshort.mjs coverage --slug <slug> [--video explosion-keyed.mov]
//       write assets/explosion-coverage.json: the keyed explosion's alpha per source frame on a
//       27×48 grid of the 1080×1920 frame (scaled ×1.78, centred), for the title-area rule
//   node gameshort.mjs studio   --slug <slug> [--port 3000]
//       Remotion Studio on that public dir
//   node gameshort.mjs stills   --slug <slug> --props <props.json> --out <dir> --frames hook=50,note=158 [--langs en,ru,de] [--scale 2]
//       one composition, only `lang` changes: <dir>/<lang>/<name>.png
//   node gameshort.mjs master   --slug <slug> --props <props.json> --out <dir> --name <base> [--x2] [--edge-fade-ms 5]
//       [--scale 2] [--chunk 300] [--upload-bitrate 40] [--master-codec png|prores_hq] [--frames a-b]
//       --scale 2 renders the same 1080×1920 layout at 2160×3840 (build the props with a 4K --plate);
//       --chunk N renders N frames at a time straight into the master (a 4K PNG sequence would not fit
//       twice on disk); --upload-bitrate M encodes the upload file at M Mbit/s average instead of a CRF.
//       --master-codec prores_hq writes the master as ProRes 422 HQ (yuv422p10le, BT.709 tagged, about 0.4 of
//       the PNG size: 3.6 MB a 4K frame) instead of the default lossless PNG. Before rendering, the job's disk need (master, MP4s,
//       temp frames, 2 GiB spare) is estimated against the free space and the run stops at once if it does not
//       fit; a failed run removes its partial -master.mov. --frames a-b renders only frames a..b (inclusive) of the
//       full props, with their audio, as a short test master (the props keep their length, so the loop rules hold).
//       <out>/<base>-master.mov (default lossless: PNG video + PCM 48 kHz), <out>/<base>.mp4 (H.264/AAC) and,
//       with --x2, <out>/<base>-x2.mp4 (the master twice, encoded once: the join is inside one AAC
//       stream). The single MP4 gets a half-sine fade of --edge-fade-ms at both ends of its audio
//       (0 = off) so a player that loops the file with AAC priming or a gap gets a dip, not a click.
//       Refuses to overwrite an existing output without --force.
//       --upload [crf] also writes <out>/<base>-upload.mp4: the same as <base>.mp4 (edge fade included)
//       at H.264 High CRF 18 (or the given CRF) instead of 12, small enough to upload.
//
// Every external command is bounded.
import { execFileSync, spawn, spawnSync } from "node:child_process";
import { copyFileSync, existsSync, linkSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, statSync, statfsSync, writeFileSync } from "node:fs";
import { homedir, tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import { join, resolve } from "node:path";

const here = new URL(".", import.meta.url).pathname;
const argv = process.argv.slice(2);
const cmd = argv[0];
const opt = (k, d) => {
  const i = argv.indexOf(`--${k}`);
  return i < 0 ? d : argv[i + 1];
};
const flag = (k) => argv.includes(`--${k}`);
const bounded = fileURLToPath(new URL("./bounded.mjs", import.meta.url));
const run = (bin, args, secs = 1800) => execFileSync("node", [bounded, String(secs), "--", bin, ...args], { cwd: here, stdio: "inherit" });
const CONFIG = "--config=remotion.gameshort.config.ts";
// Remotion names sequence frames with as many digits as the largest frame it renders has.
const frameDigits = (lastFrame) => String(lastFrame).length;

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
    // Only files reach the public dir (a folder of source images stays behind).
    if (f.endsWith(".md") || !statSync(join(v, "assets", f)).isFile()) continue;
    try {
      linkSync(join(v, "assets", f), join(media, f));
    } catch {
      copyFileSync(join(v, "assets", f), join(media, f));
    }
  }
  return pub;
};
const pubFlag = () => `--public-dir=${buildPublic()}`;

if (cmd === "props") {
  const { buildProps } = await import("./src/gameshort/props.ts");
  const { parseAnchorRows } = await import("./src/gameshort/anchors.ts");
  const { frameEnvelope } = await import("./src/gameshort/quote.ts");
  const style = JSON.parse(readFileSync(join(here, "../formats/game-mechanics-short/style.json"), "utf8"));
  const v = videoDir();
  const lang = opt("lang", "en");
  const video = JSON.parse(readFileSync(join(v, "video.json"), "utf8"));
  const P = video.paths;
  // A file reaches the public dir only through assets/: find its hard link there by inode
  // (names may differ, e.g. plates-v3/scene-en.mp4 -> assets/scene-en-v3.mp4).
  const media = (rel) => {
    const ino = statSync(join(v, rel)).ino;
    const f = readdirSync(join(v, "assets")).find((n) => statSync(join(v, "assets", n)).isFile() && statSync(join(v, "assets", n)).ino === ino);
    if (!f) throw new Error(`${rel} has no hard link in ${join(v, "assets")} (ln it there)`);
    return `gs-media/${slug}/${f}`;
  };
  // --vo <file in the Video folder> replaces paths.vo.<lang>: e.g. the caption file when the vo carries spoken forms
  // ("three D") and the captions the written ones ("3D"); same line ids, its own word times.
  const vo = JSON.parse(readFileSync(join(v, opt("vo") ?? P.vo[lang]), "utf8"));
  const audio = opt("audio");
  if (audio) vo.audio = audio;
  const ex = P.explosion;
  // Quote photos are Video-folder paths in the cue fragment; they reach the render as public paths.
  const fragment = JSON.parse(readFileSync(join(v, P.cues[lang]), "utf8"));
  // The photo's pixel size (the card keeps its aspect); a small image blown up 1.5x or more is scaled pixelated.
  const pxSize = (rel) => {
    const r = spawnSync("node", [bounded, "60", "--", "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height", "-of", "csv=p=0", join(v, rel)]);
    if (r.status !== 0) throw new Error(`ffprobe failed on ${rel}: ${r.stderr}`);
    const [w, h] = String(r.stdout).trim().split(",").map(Number);
    return [w, h];
  };
  // waveform: true -> the quote line's loudness per frame from the voice track (paths.vo_track, else --audio's file)
  const waveEnv = (q) => {
    const rel = P.vo_track?.[lang] ?? (opt("audio") ? join("assets", opt("audio").split("/").pop()) : null);
    if (!rel) throw new Error(`quote ${q.line}: waveform needs paths.vo_track.${lang} or --audio`);
    const r = spawnSync("node", [bounded, "120", "--", "ffmpeg", "-v", "error", "-ss", String(q.from), "-t", String(q.to - q.from), "-i", join(v, rel),
      "-ac", "1", "-ar", "48000", "-f", "f32le", "-"], { maxBuffer: 1 << 28 });
    if (r.status !== 0) throw new Error(`ffmpeg failed on ${rel}: ${r.stderr}`);
    const b = r.stdout;
    const n = Math.floor(b.length / 4);
    return frameEnvelope(new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + n * 4)), 48000 / video.fps);
  };
  const withPhoto = (q) => {
    if (q && q.waveform === true) return { ...q, photo: null, photoSize: null, waveform: { env: waveEnv(q) } };
    if (!q || !q.photo) return q;
    const size = pxSize(q.photo);
    const box = Math.min(style.quote.max_w / size[0], style.quote.photo_size / size[1]);
    return { ...q, photo: media(q.photo), photoSize: size, photoPixelated: box >= 1.5 };
  };
  fragment.quote = withPhoto(fragment.quote);
  if (fragment.quotes) fragment.quotes = fragment.quotes.map(withPhoto);
  const props = buildProps({
    lang,
    fps: video.fps,
    durationInFrames: video.duration_frames,
    fragment,
    vo,
    rows: parseAnchorRows(readFileSync(join(v, P.anchors[lang]), "utf8")),
    noteFade: style.note.fade_s,
    // --plate <file in the Video folder> replaces paths.plate.<lang> (e.g. the 2160×3840 plate for a --scale 2 master)
    plate: { src: media(opt("plate") ?? P.plate[lang]), kind: "video" },
    explosion: ex
      ? { video: media(ex.video), coverage: media(ex.coverage), seamFrame: ex.seam_frame, loop: ex.loop ?? null, pixelated: ex.pixelated ?? null,
          ...(flag("boom") ? { audio: media(ex.audio), audioPadFrames: ex.audio_pad_frames } : {}) }
      : undefined,
    cuts: opt("cuts") ? opt("cuts").split(",").map(Number) : (video.cuts?.[lang] ?? []),
    captions: (() => {
      const c = opt("captions") ?? P.captions?.[lang];
      return c ? JSON.parse(readFileSync(resolve(v, c), "utf8")) : undefined;
    })(),
    // video.json `"captions": false` (or --no-captions): no burned-in captions, e.g. a Video dubbed as separate audio tracks
    showCaptions: !flag("no-captions") && video.captions !== false,
  });
  const out = resolve(opt("out"));
  writeFileSync(out, JSON.stringify(props));
  console.log(`${out}: ${props.cues.length} notes, captions ${props.showCaptions ? "on" : "off"}, anchors ${Object.keys(props.anchors).join(", ")}`);
} else if (cmd === "public") {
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
  const { scaleArgs } = await import("./src/gameshort/render.ts");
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
    run("npx", ["remotion", "render", "GameShort", CONFIG, pub, join(tmp, "f"), "--sequence", "--image-format=png", `--frames=${frames.map((f) => f[1]).join(",")}`, `--props=${p}`, ...scaleArgs(opt("scale"))]);
    for (const [name, f] of frames) renameSync(join(tmp, "f", `element-${String(f).padStart(frameDigits(Math.max(...frames.map((x) => Number(x[1])))), "0")}.png`), join(out, lang, `${name}.png`));
  }
  rmSync(tmp, { recursive: true, force: true });
} else if (cmd === "master") {
  const { chunks, diskShortfall, frameRange, levelFor, masterCodec, masterPlan, masterVideoArgs, rateArgs, scaleArgs } = await import("./src/gameshort/render.ts");
  const codec = masterCodec(opt("master-codec"));
  const vArgs = masterVideoArgs(codec);
  const scale = scaleArgs(opt("scale"));
  const k = Number(opt("scale", "1"));
  const propsPath = resolve(opt("props"));
  const props = JSON.parse(readFileSync(propsPath, "utf8"));
  const out = resolve(opt("out"));
  const name = opt("name");
  const fps = 30;
  const fadeMs = Number(opt("edge-fade-ms", "5"));
  const [f0, f1] = frameRange(opt("frames"), props.durationInFrames);
  // Renders are versioned by name; an existing one is never overwritten (new version, new name).
  const outs = [`${name}-master.mov`, `${name}.mp4`, ...(flag("x2") ? [`${name}-x2.mp4`] : []), ...(flag("upload") ? [`${name}-upload.mp4`] : [])];
  const taken = outs.filter((f) => existsSync(join(out, f)));
  if (taken.length && !flag("force")) throw new Error(`${taken.join(", ")} already in ${out}: pick a new --name (or --force)`);
  // Disk pre-check: stop before rendering anything when the outputs and temp frames would not fit.
  {
    mkdirSync(out, { recursive: true });
    const free = (d) => { const f = statfsSync(d); return f.bavail * f.bsize; };
    const ub = opt("upload-bitrate");
    const plan = masterPlan({ codec, w: 1080 * k, h: 1920 * k, frames: f1 - f0 + 1, fps, chunk: opt("chunk") ? Number(opt("chunk")) : undefined,
      x2: flag("x2"), upload: flag("upload"), uploadBitrate: ub ? Number(ub) : undefined });
    const short = diskShortfall(plan, free(out), free(tmpdir()), statSync(out).dev === statSync(tmpdir()).dev, codec);
    if (short) { console.error(`gameshort master: ${short}`); process.exit(3); }
    console.log(`gameshort master: ${codec} master about ${(plan.master / 2 ** 30).toFixed(1)} GiB, all outputs ${(plan.out / 2 ** 30).toFixed(1)} GiB, temp ${(plan.temp / 2 ** 30).toFixed(1)} GiB; fits`);
  }
  const pub = pubFlag();
  const work = join(tmpdir(), `gs-master-${process.pid}`);
  rmSync(work, { recursive: true, force: true });
  mkdirSync(work, { recursive: true });
  mkdirSync(out, { recursive: true });
  const master = join(out, `${name}-master.mov`);
  const dur = f1 - f0 + 1;
  const secs = dur / fps;
  // The WAV is cut or padded to exactly the video length (sample-exact at 48 kHz); --frames starts it at frame f0.
  const samples = Math.round(secs * 48000);
  const skip = f0 > 0 ? `atrim=start_sample=${Math.round((f0 / fps) * 48000)},asetpts=PTS-STARTPTS,` : "";
  const audioOut = ["-af", `aresample=48000,${skip}apad,atrim=end_sample=${samples}`, "-c:a", "pcm_s24le", "-ar", "48000"];
  const chunk = opt("chunk");
  // A timeout (bounded.mjs sends TERM) or Ctrl-C mid-render also leaves no partial -master.mov behind.
  const onSignal = (sig) => { rmSync(master, { force: true }); rmSync(work, { recursive: true, force: true }); process.exit(sig === "SIGINT" ? 130 : 143); };
  for (const sig of ["SIGTERM", "SIGINT", "SIGHUP"]) process.on(sig, onSignal);
  try {
    run("npx", ["remotion", "render", "GameShort", CONFIG, pub, join(work, "a.wav"), "--codec=wav", `--props=${propsPath}`], 1800);
    if (!chunk) {
      const part = opt("frames") ? [`--frames=${f0}-${f1}`] : [];
      run("npx", ["remotion", "render", "GameShort", CONFIG, pub, join(work, "f"), "--sequence", "--image-format=png", "--concurrency=6", ...part, `--props=${propsPath}`, ...scale], 3600);
      run("ffmpeg", ["-v", "error", "-y", "-framerate", String(fps), "-start_number", String(f0), "-i", join(work, "f", `element-%0${frameDigits(opt("frames") ? f1 : props.durationInFrames - 1)}d.png`), "-i", join(work, "a.wav"),
        "-map", "0:v", "-map", "1:a", ...vArgs, ...audioOut, master]);
    } else {
      // --chunk N: render N frames at a time and stream them into the master, so at most N PNG frames sit on disk
      // (a 2160×3840 sequence would need the master's size again in the temp folder).
      const ff = spawn("ffmpeg", ["-v", "error", "-y", "-f", "image2pipe", "-framerate", String(fps), "-c:v", "png", "-i", "-", "-i", join(work, "a.wav"),
        "-map", "0:v", "-map", "1:a", ...vArgs, ...audioOut, master], { stdio: ["pipe", "inherit", "inherit"] });
      const limit = setTimeout(() => ff.kill("SIGKILL"), 4 * 3600 * 1000);
      const exited = new Promise((ok, no) => ff.on("exit", (c) => (c === 0 ? ok() : no(new Error(`ffmpeg (master) exit ${c}`)))));
      for (const [a, b] of chunks(dur, Number(chunk)).map(([a, b]) => [a + f0, b + f0])) {
        const fdir = join(work, "f");
        rmSync(fdir, { recursive: true, force: true });
        run("npx", ["remotion", "render", "GameShort", CONFIG, pub, fdir, "--sequence", "--image-format=png", "--concurrency=6", `--frames=${a}-${b}`, `--props=${propsPath}`, ...scale], 3600);
        const files = readdirSync(fdir).filter((f) => f.endsWith(".png")).sort((x, y) => Number(x.match(/(\d+)\.png$/)[1]) - Number(y.match(/(\d+)\.png$/)[1]));
        if (files.length !== b - a + 1) throw new Error(`chunk ${a}-${b}: ${files.length} frames rendered`);
        for (const f of files) if (!ff.stdin.write(readFileSync(join(fdir, f)))) await new Promise((r) => ff.stdin.once("drain", r));
      }
      rmSync(join(work, "f"), { recursive: true, force: true });
      ff.stdin.end();
      await exited;
      clearTimeout(limit);
    }
  } catch (e) {
    // a failed master render leaves no partial or 0-byte -master.mov behind
    rmSync(master, { force: true });
    rmSync(work, { recursive: true, force: true });
    throw e;
  }
  for (const sig of ["SIGTERM", "SIGINT", "SIGHUP"]) process.off(sig, onSignal);
  // A frame larger than 1080×1920 (--scale) needs H.264 level 5.1; 1080 encodes stay as they were.
  const level = k > 1 ? ["-level:v", levelFor(1080 * k, 1920 * k)] : [];
  const enc = (input, file, extra = [], crf = "12", bitrate) =>
    run("ffmpeg", ["-v", "error", "-y", ...input, ...extra, "-c:v", "libx264", "-preset", "slow", "-profile:v", "high", ...level, ...rateArgs({ crf, bitrate }), "-pix_fmt", "yuv420p", "-r", String(fps),
      "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-movflags", "+faststart",
      "-c:a", "aac", "-b:a", "256k", "-ar", "48000", join(out, file)]);
  const d = fadeMs / 1000;
  const fade = fadeMs > 0 ? ["-af", `afade=t=in:st=0:d=${d}:curve=hsin,afade=t=out:st=${(secs - d).toFixed(6)}:d=${d}:curve=hsin`] : [];
  enc(["-i", master], `${name}.mp4`, fade);
  const up = opt("upload");
  // --upload-bitrate M: the upload file at an average M Mbit/s (capped 1.25×) instead of the CRF, e.g. 40 for 4K
  if (flag("upload")) enc(["-i", master], `${name}-upload.mp4`, fade, up && !up.startsWith("--") ? up : "18", opt("upload-bitrate"));
  if (flag("x2")) {
    enc(["-i", master, "-i", master], `${name}-x2.mp4`, ["-filter_complex", "[0:v][0:a][1:v][1:a]concat=n=2:v=1:a=1[v][a]", "-map", "[v]", "-map", "[a]"]);
  }
  rmSync(work, { recursive: true, force: true });
  console.log(JSON.stringify({ master, mp4: join(out, `${name}.mp4`), x2: flag("x2") ? join(out, `${name}-x2.mp4`) : null, upload: flag("upload") ? join(out, `${name}-upload.mp4`) : null }));
} else {
  console.error("usage: node gameshort.mjs props|public|coverage|studio|stills|master ...  (see the header)");
  process.exit(2);
}
