#!/usr/bin/env node
// GameLong (16:9 long video, Marker style) helper. Media never enters the repo: renders use a public dir
// in the Video folder (<local root>/videos/<slug>/build/public-gl): the fonts plus hard links, under
// gl-media/, to every Video-folder file the props name (gl-media/<path in the Video folder>). The dir is
// only added to, never wiped, so parallel renders of one Video share it safely.
//
//   node gamelong.mjs props   --slug <slug> --out <props.json> [--lang en] [--vo <file>] [--captions <file>]
//                             [--vo-audio <file>] [--audio <file>] [--loose] [--est] [--cues <dir>] [--overlays <dir>]
//                             [--plate-wait 900] [--no-captions] [--no-marks]
//       Props from cues/ch*-<lang>.json (gamelong-chapter/1), the VO clock and each shot's plate
//       (plates/shots/<id>.mp4|.png) and anchors (<plate>.anchors.jsonl, or .anchors.json for a still).
//       --vo (Video-folder path) default: video.json paths.vo.<lang> (else plates/vo-<lang>-draft.json) when it exists,
//       else paths.vo_est (else vo-est-<lang>.json)
//       (then the props are marked provisional). --captions: caption-only word times (same lines/words).
//       --vo-audio: the voice track for waveform quote cards (default audio/vo-<lang>-draft.wav when present).
//       --audio: a voice/mix for Studio preview only (sections are video only). --loose: a plate outside the
//       rate tolerance is a warning, not an error (provisional renders), and a plate that is still being written
//       (unreadable) is drawn as missing; without it props waits up to --plate-wait s for such a plate.
//       --no-captions (or video.json `"captions": false`): the props say showCaptions false and nothing is drawn
//       in the caption band (the caption data stays in the props); quote cards, labels, cards and tags still draw.
//       Prints the chapter frame ranges.
//   node gamelong.mjs ranges  --props <props.json>
//       the chapters' `--frames a-b` ranges as JSON
//   node gamelong.mjs public  --slug <slug> [--props <props.json>]
//       (re)link the public dir (all media the props name)
//   node gamelong.mjs studio  --slug <slug> --props <props.json> [--port 3010]
//   node gamelong.mjs stills  --slug <slug> --props <props.json> --out <dir> --frames name=F,name2=F2 [--scale 1]
//       lossless PNGs of single frames, <dir>/<name>.png
//   node gamelong.mjs section --slug <slug> --props <props.json> --frames a-b [--out <dir>] [--scale 2]
//                             [--concurrency N] [--no-lock] [--lock-wait 7200] [--force] [--bitrate 16M]
//       frames a..b (inclusive) of the composition rendered straight to H.264 (High 5.1, constant 45 Mbit/s, yuv420p,
//       BT.709, fixed closed GOP, video only, the same settings every time: the concat demuxer joins sections
//       with -c copy). Out: <out>/s<aaaaaa>-<bbbbbb>.mp4 plus .json (props hash, clock, provisional), default
//       <video>/renders/sections. --bitrate (drafts, e.g. 16M for a 1080 draft) replaces the style's constant
//       45 Mbit/s; sections joined by -c copy must share it. Only the cues living in a..b are checked. Holds one of two mkdir slots in
//       <video>/build/locks/ (heavy-1, heavy-2) for the render. Stops when free disk is under 4 GB.
//   node gamelong.mjs sample
//       rewrite src/gamelong/sample.json (Studio default) from src/gamelong/fixture.ts
//
// Every external command is bounded.
import { execFileSync, spawnSync } from "node:child_process";
import { createHash } from "node:crypto";
import { copyFileSync, existsSync, linkSync, mkdirSync, readFileSync, readdirSync, renameSync, rmSync, statSync, statfsSync, unlinkSync, writeFileSync } from "node:fs";
import { homedir, hostname, tmpdir } from "node:os";
import { fileURLToPath } from "node:url";
import { basename, dirname, join, resolve } from "node:path";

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
const CONFIG = "--config=remotion.gamelong.config.ts";
const style = JSON.parse(readFileSync(join(here, "../formats/game-mechanics-short/style.json"), "utf8"));
const L = style.long_16x9;

const localRoot = process.env.CF_LOCAL_ROOT || join(homedir(), "Movies/content-factory");
const slug = opt("slug");
const videoDir = () => {
  if (!slug) throw new Error("--slug is required");
  return join(localRoot, "videos", slug);
};
const MEDIA = "gl-media";
const pubPath = (rel) => `${MEDIA}/${rel}`;

const probe = (file, entries, extra = []) => {
  const r = spawnSync("node", [bounded, "120", "--", "ffprobe", "-v", "error", ...extra, "-select_streams", "v:0", "-show_entries", entries, "-of", "json", file]);
  if (r.status !== 0) throw new Error(`ffprobe failed on ${file}: ${r.stderr}`);
  return JSON.parse(String(r.stdout));
};

const freeGB = (p) => {
  const s = statfsSync(p);
  return (s.bavail * s.bsize) / 1e9;
};

/** Link one Video-folder file into the public dir (replaced only when it is a different file). */
const linkInto = (pub, rel) => {
  const from = join(videoDir(), rel);
  const to = join(pub, MEDIA, rel);
  mkdirSync(dirname(to), { recursive: true });
  if (existsSync(to) && statSync(to).ino === statSync(from).ino) return;
  if (existsSync(to)) unlinkSync(to);
  try {
    linkSync(from, to);
  } catch {
    copyFileSync(from, to);
  }
};

const propsMedia = (props) => [
  ...props.shots.filter((s) => s.plate).map((s) => s.plate.src),
  ...props.shots.filter((s) => s.inset).map((s) => s.inset.src),
  ...props.quotes.filter((q) => q.photo).map((q) => q.photo),
  ...props.diagrams.filter((d) => d.kind === "image").map((d) => d.src),
  ...(props.cardMap ? [props.cardMap.src] : []),
  ...(props.audio ? [props.audio] : []),
].map((p) => p.slice(MEDIA.length + 1));

const buildPublic = (props) => {
  const pub = join(videoDir(), "build", "public-gl");
  mkdirSync(join(pub, "fonts"), { recursive: true });
  for (const f of readdirSync(join(here, "public/fonts"))) {
    if (!existsSync(join(pub, "fonts", f))) copyFileSync(join(here, "public/fonts", f), join(pub, "fonts", f));
  }
  if (props) for (const rel of propsMedia(props)) linkInto(pub, rel);
  return pub;
};

if (cmd === "props") {
  const { buildLongProps } = await import("./src/gamelong/build.ts");
  const { parseAnchorRows } = await import("./src/gameshort/anchors.ts");
  const { frameEnvelope } = await import("./src/gameshort/quote.ts");
  const { chapterRanges } = await import("./src/gamelong/geom.ts");
  const v = videoDir();
  const lang = opt("lang", "en");
  // The clock: video.json paths.vo.<lang> (measured) and paths.vo_est when the Video names them, else the v2 names.
  const vj = existsSync(join(v, "video.json")) ? JSON.parse(readFileSync(join(v, "video.json"), "utf8")) : {};
  const measured = vj.paths?.vo?.[lang] ?? `plates/vo-${lang}-draft.json`;
  const estRel = vj.paths?.vo_est ?? `vo-est-${lang}.json`;
  const voRel = opt("vo") ?? (!flag("est") && existsSync(join(v, measured)) ? measured : estRel);
  const provisional = /vo-est/.test(voRel);
  const vo = JSON.parse(readFileSync(join(v, voRel), "utf8"));
  // Chapter files: the writer's (duke-build-long/cues-v2) merged with the motion owners' overlays
  // (cues-motion/chNN-<lang>.<owner>.json, gamelong-overlay/1), or a gamelong-chapter/1 file as is.
  const { fromWriter } = await import("./src/gamelong/writer.ts");
  const cueDir = resolve(v, opt("cues", "cues"));
  const ovDir = resolve(v, opt("overlays", "cues-motion"));
  // The last chapter is the one spoken last (v3 plays 12 before 7), not the highest number.
  const chStart = new Map();
  for (const l of vo.lines) {
    if (!l.words.length) continue;
    const n = Number(/^c(\d+)\./.exec(l.id)?.[1] ?? 0);
    const s0 = Math.min(...l.words.map((w) => w.s));
    if (!(chStart.get(n) <= s0)) chStart.set(n, s0);
  }
  const lastCh = [...chStart.entries()].sort((a, b) => b[1] - a[1])[0][0];
  const chapters = existsSync(cueDir)
    ? readdirSync(cueDir).filter((f) => new RegExp(`^ch\\d+-${lang}\\.json$`).test(f)).sort().map((f) => {
      const c = JSON.parse(readFileSync(join(cueDir, f), "utf8"));
      if (c.schema === "gamelong-chapter/1") return c;
      if (c.schema !== "duke-build-long/cues-v2") throw new Error(`cues/${f}: schema ${c.schema} is neither duke-build-long/cues-v2 nor gamelong-chapter/1`);
      const nn = f.slice(0, 4);
      const ovs = existsSync(ovDir)
        ? readdirSync(ovDir).filter((g) => g.startsWith(`${nn}-${lang}.`) && g.endsWith(".json")).sort().map((g) => JSON.parse(readFileSync(join(ovDir, g), "utf8")))
        : [];
      return fromWriter(c, ovs, c.chapter === lastCh);
    })
    : [];
  // A plate another agent is still writing (no moov atom yet) is not a crash: under --loose it counts as
  // missing (black, with a warning); otherwise props waits for it to become readable, up to --plate-wait s.
  const plateWait = Number(opt("plate-wait", "900")) * 1000;
  const readablePlate = (file, rel) => {
    const t0 = Date.now();
    for (;;) {
      try {
        return probe(file, "stream=nb_frames,width,height,r_frame_rate");
      } catch (e) {
        if (flag("loose")) {
          console.warn(`warning: ${rel} is unreadable (still being written?): drawn as a missing plate`);
          return null;
        }
        if (Date.now() - t0 > plateWait) throw new Error(`${rel} is still unreadable after ${plateWait / 1000} s (--plate-wait): ${e.message}`);
        console.warn(`waiting for ${rel} (unreadable, still being written?)`);
        execFileSync("sleep", ["10"]);
      }
    }
  };
  const plate = (s) => {
    if (!s.plate) return null;
    const file = join(v, s.plate);
    if (!existsSync(file)) return null;
    const still = /\.(png|jpe?g|webp)$/i.test(s.plate);
    let frames = null;
    if (!still) {
      const j = readablePlate(file, s.plate);
      if (!j) return null;
      const st = j.streams[0];
      frames = Number(st.nb_frames);
      if (!(frames > 0)) {
        const c = probe(file, "stream=nb_read_packets", ["-count_packets"]);
        frames = Number(c.streams[0].nb_read_packets);
      }
      if (st.r_frame_rate !== "30/1") console.warn(`warning: ${s.plate} is ${st.r_frame_rate} fps, not 30`);
      if (!((st.width === 3840 && st.height === 2160) || (st.width === 1920 && st.height === 1080))) console.warn(`warning: ${s.plate} is ${st.width}×${st.height}, not 3840×2160 or 1920×1080`);
    }
    return { src: pubPath(s.plate), kind: still ? "image" : "video", frames };
  };
  const anchorRows = (s) => {
    if (!s.plate) return null;
    const stem = join(v, s.plate.replace(/\.[^.]+$/, ""));
    if (existsSync(`${stem}.anchors.jsonl`)) return parseAnchorRows(readFileSync(`${stem}.anchors.jsonl`, "utf8"));
    if (existsSync(`${stem}.anchors.json`)) {
      const j = JSON.parse(readFileSync(`${stem}.anchors.json`, "utf8"));
      return [{ frame: 0, points: j.points, boxes: j.boxes ?? [], space: j.space }];
    }
    return null;
  };
  // The voice track the waveform quote cards follow: --vo-audio, else video.json paths.vo_track.<lang>, else the v2 draft name.
  const voAudioRel = opt("vo-audio") ?? vj.paths?.vo_track?.[lang] ?? (existsSync(join(v, `audio/vo-${lang}-draft.wav`)) ? `audio/vo-${lang}-draft.wav` : null);
  const wave = voAudioRel
    ? (line, from, to) => {
      const r = spawnSync("node", [bounded, "120", "--", "ffmpeg", "-v", "error", "-ss", String(from), "-t", String(to - from), "-i", join(v, voAudioRel),
        "-ac", "1", "-ar", "48000", "-f", "f32le", "-"], { maxBuffer: 1 << 28 });
      if (r.status !== 0) throw new Error(`ffmpeg failed on ${voAudioRel}: ${r.stderr}`);
      const b = r.stdout;
      const n = Math.floor(b.length / 4);
      return frameEnvelope(new Float32Array(b.buffer.slice(b.byteOffset, b.byteOffset + n * 4)), 48000 / 30);
    }
    : undefined;
  const captionsRel = opt("captions");
  // The cards' small trick map: a still plus its pins (<stem>.anchors.json points, layout px of the still).
  const cardMapRel = opt("card-map", "plates/trickmap/card.png");
  let cardMap = null;
  if (existsSync(join(v, cardMapRel))) {
    const j = probe(join(v, cardMapRel), "stream=width,height");
    const pj = join(v, cardMapRel.replace(/\.[^.]+$/, ".anchors.json"));
    const pts = existsSync(pj) ? JSON.parse(readFileSync(pj, "utf8")).points : {};
    cardMap = { src: pubPath(cardMapRel), size: [j.streams[0].width, j.streams[0].height], pins: Object.fromEntries(Object.entries(pts).map(([k, p]) => [k, [p.x, p.y]])) };
  }
  const { props, warnings } = buildLongProps({
    lang,
    fps: L.canvas.fps,
    vo,
    clock: voRel,
    provisional,
    captions: captionsRel ? JSON.parse(readFileSync(join(v, captionsRel), "utf8")) : undefined,
    // video.json `captions: false` (or --no-captions): no burned-in captions, e.g. a Video dubbed as separate audio tracks.
    showCaptions: !flag("no-captions") && vj.captions !== false,
    // video.json `marks: false` (or --no-marks): no REAL/RENDER corner icons; labels stop keeping out of their box.
    showMarks: !flag("no-marks") && vj.marks !== false,
    chapters,
    plate,
    anchorRows,
    wave,
    strictPlates: !flag("loose"),
    tokens: {
      noteFade: style.note.fade_s,
      quotePadBefore: L.quote.pad_before_s,
      quotePadAfter: L.quote.pad_after_s,
      rateTolerance: L.plate.rate_tolerance,
      // video.json `tail_black_s` overrides the style's black tail (0 for a Video that ends on an end screen).
      tailBlack: vj.tail_black_s ?? L.tail.black_s,
      timelineX: L.timeline.x,
      timelineY: L.timeline.axis_y,
      screenAnchors: Object.fromEntries(Object.entries(L.screen_anchors).filter(([k]) => !k.startsWith("$"))),
      quoteFade: L.quote.fade_s ?? style.quote.fade_s,
      cardSlow: L.card.slow,
      // video.json `card_max_s` overrides the longest part card (a Video whose card beats breathe longer).
      cardMax: vj.card_max_s ?? L.card.max_s,
      cta: L.cta ? { cx: L.cta.cx, cy: L.cta.cy, pop_s: L.cta.pop_s, out_s: L.cta.out_s } : undefined,
      bandTop: L.safe.content_y[1] + 10,
      timelineSub: [L.timeline.sub_dy, L.timeline.sub_size],
      blackMax: 1,
      dipS: L.chapter.dip_s,
    },
    cardMap,
  });
  // Quote photos are Video-folder paths in the chapter file; they reach the render as public paths.
  for (const q of props.quotes) {
    if (!q.photo) continue;
    const j = probe(join(v, q.photo), "stream=width,height");
    const size = [j.streams[0].width, j.streams[0].height];
    const box = Math.min(L.quote.max_w / size[0], style.quote.photo_size / size[1]);
    Object.assign(q, { photo: pubPath(q.photo), photoSize: size, photoPixelated: box >= 1.5 });
  }
  for (const d of props.diagrams) {
    if (d.kind !== "image") continue;
    if (!existsSync(join(v, d.src))) throw new Error(`diagram ${d.id}: no ${d.src} in the Video folder`);
    if (d.w === null) {
      const j = probe(join(v, d.src), "stream=width,height");
      d.w = Math.round((d.h * j.streams[0].width) / j.streams[0].height);
    }
    d.src = pubPath(d.src);
  }
  // Insets: a Video-folder clip; its frame count and aspect (the window's height) come from the file.
  for (const sh of props.shots) {
    if (!sh.inset) continue;
    const file = join(v, sh.inset.src);
    if (!existsSync(file)) throw new Error(`shot ${sh.id}: no inset clip ${sh.inset.src} in the Video folder`);
    const st = probe(file, "stream=nb_frames,width,height,r_frame_rate").streams[0];
    if (st.r_frame_rate !== "30/1") console.warn(`warning: inset ${sh.inset.src} is ${st.r_frame_rate} fps, not 30`);
    sh.inset.frames = Number(st.nb_frames);
    sh.inset.box[3] = Math.round((sh.inset.box[2] * st.height) / st.width);
    const need = sh.inset.in_f + (sh.inset.to_f - sh.inset.from_f);
    if (sh.inset.frames < need) console.warn(`warning: shot ${sh.id}: inset ${sh.inset.src} has ${sh.inset.frames} frames, it is on for ${need - sh.inset.in_f} from frame ${sh.inset.in_f} (the last frame holds)`);
    sh.inset.src = pubPath(sh.inset.src);
  }
  if (opt("audio")) props.audio = pubPath(opt("audio"));
  const out = resolve(opt("out"));
  writeFileSync(out, JSON.stringify(props));
  for (const w of warnings) console.warn(`warning: ${w}`);
  const missing = props.shots.filter((s) => !s.plate).map((s) => s.id);
  console.log(JSON.stringify({
    props: out, clock: voRel, provisional, captions: props.showCaptions !== false, frames: props.durationInFrames, chapters: chapterRanges(props.chapters, props.durationInFrames),
    parts: (props.parts ?? []).map((p) => ({ key: p.key, title: p.title, from_f: p.from_f, card_f: p.card_f, at: `${Math.floor(p.from_f / 1800)}:${String(Math.floor((p.from_f % 1800) / 30)).padStart(2, "0")}` })),
    cards: (props.cards ?? []).length, tags: (props.tags ?? []).length, card_map: props.cardMap ? cardMapRel : null,
    shots: props.shots.length, cues: props.cues.length, quotes: props.quotes.length, diagrams: props.diagrams.length, shots_without_plate: missing,
  }, null, 1));
} else if (cmd === "ranges") {
  const { chapterRanges } = await import("./src/gamelong/geom.ts");
  const props = JSON.parse(readFileSync(resolve(opt("props")), "utf8"));
  console.log(JSON.stringify(chapterRanges(props.chapters, props.durationInFrames)));
} else if (cmd === "public") {
  console.log(buildPublic(opt("props") ? JSON.parse(readFileSync(resolve(opt("props")), "utf8")) : null));
} else if (cmd === "studio") {
  const props = resolve(opt("props"));
  const pub = buildPublic(JSON.parse(readFileSync(props, "utf8")));
  run("npx", ["remotion", "studio", "--no-open", `--port=${opt("port", "3010")}`, `--public-dir=${pub}`, `--props=${props}`, CONFIG], 4 * 3600);
} else if (cmd === "stills") {
  const { scaleArgs } = await import("./src/gameshort/render.ts");
  const propsPath = resolve(opt("props"));
  const pub = buildPublic(JSON.parse(readFileSync(propsPath, "utf8")));
  const out = resolve(opt("out"));
  mkdirSync(out, { recursive: true });
  // Each still checks only the notes alive on its own frame (another chapter's open problem does not stop it).
  const tmp = join(tmpdir(), `gl-stills-${process.pid}`);
  mkdirSync(tmp, { recursive: true });
  const props = JSON.parse(readFileSync(propsPath, "utf8"));
  try {
    for (const [name, f] of opt("frames").split(",").map((kv) => kv.split("="))) {
      const p = join(tmp, "props.json");
      writeFileSync(p, JSON.stringify({ ...props, checkRange: [Number(f), Number(f)] }));
      run("npx", ["remotion", "still", "GameLong", join(out, `${name}.png`), CONFIG, `--public-dir=${pub}`, `--frame=${f}`, `--props=${p}`, ...scaleArgs(opt("scale"))], 600);
    }
  } finally {
    rmSync(tmp, { recursive: true, force: true });
  }
} else if (cmd === "section") {
  const { scaleArgs } = await import("./src/gameshort/render.ts");
  const v = videoDir();
  const propsPath = resolve(opt("props"));
  const props = JSON.parse(readFileSync(propsPath, "utf8"));
  const m = /^(\d+)-(\d+)$/.exec(opt("frames") ?? "");
  if (!m) throw new Error("--frames a-b is required");
  const [a, b] = [Number(m[1]), Number(m[2])];
  if (!(a <= b && b < props.durationInFrames)) throw new Error(`--frames ${a}-${b} is outside the composition's 0-${props.durationInFrames - 1}`);
  const outDir = resolve(opt("out", join(v, "renders", "sections")));
  mkdirSync(outDir, { recursive: true });
  const name = `s${String(a).padStart(6, "0")}-${String(b).padStart(6, "0")}`;
  const file = join(outDir, `${name}.mp4`);
  if (existsSync(file) && !flag("force")) throw new Error(`${file} exists (pass --force to replace it)`);
  if (freeGB(outDir) < 4) throw new Error(`only ${freeGB(outDir).toFixed(1)} GB free: stopping (needs 4 GB)`);
  const pub = buildPublic(props);
  // The section's own props: only its cues are checked.
  const tmp = join(tmpdir(), `gl-section-${process.pid}`);
  mkdirSync(tmp, { recursive: true });
  const secProps = join(tmp, "props.json");
  writeFileSync(secProps, JSON.stringify({ ...props, checkRange: [a, b] }));
  // One of two heavy-render slots (mkdir is atomic), held until the render ends.
  const locks = join(v, "build", "locks");
  mkdirSync(locks, { recursive: true });
  let slot = null;
  const release = () => {
    if (slot) rmSync(slot, { recursive: true, force: true });
    slot = null;
  };
  if (!flag("no-lock")) {
    const wait = Number(opt("lock-wait", "7200")) * 1000;
    const t0 = Date.now();
    while (!slot) {
      for (const n of [1, 2]) {
        const d = join(locks, `heavy-${n}`);
        try {
          mkdirSync(d);
          writeFileSync(join(d, "owner.json"), JSON.stringify({ by: "gamelong.mjs section", frames: `${a}-${b}`, pid: process.pid, host: hostname(), since: new Date().toISOString() }));
          slot = d;
          break;
        } catch {
          /* taken */
        }
      }
      if (slot) break;
      if (Date.now() - t0 > wait) throw new Error(`no free render slot in ${locks} after ${wait / 1000} s`);
      await new Promise((r) => setTimeout(r, 15000));
    }
    for (const s of ["SIGINT", "SIGTERM", "SIGHUP"]) process.on(s, () => { release(); process.exit(130); });
    process.on("exit", release);
  }
  const part = join(outDir, `${name}.part.mp4`);
  const { RATE_ENV, sectionRate } = await import("./src/gamelong/rate.ts");
  const S = { ...L.section, ...sectionRate(L.section, opt("bitrate")) };
  if (opt("bitrate")) process.env[RATE_ENV] = opt("bitrate");
  const t0 = Date.now();
  try {
    run("npx", ["remotion", "render", "GameLong", part, CONFIG, `--public-dir=${pub}`, `--props=${secProps}`, `--frames=${a}-${b}`,
      "--codec=h264", "--muted", `--video-bitrate=${S.video_bitrate}`, `--encoding-max-rate=${S.maxrate}`, `--encoding-buffer-size=${S.bufsize}`,
      `--x264-preset=${S.x264_preset}`, "--pixel-format=yuv420p", `--jpeg-quality=${S.jpeg_quality}`, ...scaleArgs(opt("scale", String(L.canvas.scale))),
      ...(opt("concurrency") ? [`--concurrency=${opt("concurrency")}`] : [])], 6 * 3600);
  } finally {
    release();
    rmSync(tmp, { recursive: true, force: true });
  }
  const secs = (Date.now() - t0) / 1000;
  const j = probe(part, "stream=width,height,codec_name,profile,level,pix_fmt,nb_frames,r_frame_rate,color_primaries,color_transfer,color_space,bit_rate");
  const st = j.streams[0];
  const want = b - a + 1;
  if (Number(st.nb_frames) !== want) throw new Error(`${part}: ${st.nb_frames} frames, expected ${want}`);
  renameSync(part, file);
  const hash = createHash("sha256").update(readFileSync(propsPath)).digest("hex").slice(0, 16);
  const meta = { file: basename(file), frames: `${a}-${b}`, count: want, props: propsPath, props_sha: hash, clock: props.clock, provisional: props.provisional, bitrate: S.video_bitrate, render_s: Math.round(secs), s_per_frame: Math.round((secs / want) * 1000) / 1000, stream: st };
  writeFileSync(join(outDir, `${name}.json`), JSON.stringify(meta, null, 1));
  console.log(JSON.stringify(meta));
} else if (cmd === "sample") {
  const { buildLongProps } = await import("./src/gamelong/build.ts");
  const f = await import("./src/gamelong/fixture.ts");
  const { props } = buildLongProps({ lang: "en", fps: 30, vo: f.fixtureVo, clock: "fixture (150 wpm)", provisional: true, chapters: f.fixtureChapters, plate: () => null, anchorRows: () => null, tokens: f.fixtureTokens });
  writeFileSync(join(here, "src/gamelong/sample.json"), JSON.stringify(props, null, 1) + "\n");
  console.log(`src/gamelong/sample.json: ${props.durationInFrames} frames`);
} else {
  console.error("usage: node gamelong.mjs props|ranges|public|studio|stills|section|sample ...  (see the header)");
  process.exit(2);
}
