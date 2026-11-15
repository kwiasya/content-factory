// GameShort: the game-mechanics short in the Marker style (formats/game-mechanics-short).
// Layers, bottom to top: plate → text (title, quote, notes, captions, question) →
// keyed explosion → flat smoke plate. Every value is a function of the frame.
import React, { useEffect, useMemo, useState } from "react";
import {
  AbsoluteFill,
  Audio,
  cancelRender,
  continueRender,
  delayRender,
  Img,
  OffthreadVideo,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
  type CalculateMetadataFunction,
} from "remotion";
import { fitBlock, pageOpacity, paginate, timePages, wordOpacity, type Block, type Measure, type TimedPage } from "./captionFit";
import { css, loadGsFonts, measureWith } from "./fonts";
import { arrowPaths, boxExit, clampBox, loopPoints, nearest, smoothPath, underlinePath, type Pt } from "./marker";
import { boomParts, checkLoop, endLen, seamAt, startLen, type Box, type CoverageMap } from "./seam";
import { dbToGain, gs } from "./tokens";
import { pick, type Anchor, type Cue, type GameShortProps, type Lang, type Vo, type VoLine } from "./types";

const clamp01 = (v: number): number => (v < 0 ? 0 : v > 1 ? 1 : v);
const ramp = (t: number, a: number, len: number): number => clamp01((t - a) / len);
const easeOut = (v: number): number => 1 - Math.pow(1 - v, 3);
const easeInOut = (v: number): number => (1 - Math.cos(Math.PI * v)) / 2;

const src = (p: string): string => (/^(https?:|data:|blob:)/.test(p) ? p : staticFile(p));

const anchorAt = (a: Anchor | undefined, name: string, f: number): Pt => {
  if (!a) throw new Error(`gameshort: no anchor "${name}"`);
  if ("x" in a) return { x: a.x, y: a.y };
  const k = a.keys;
  if (!k.length) throw new Error(`gameshort: anchor "${name}" has no keys`);
  if (f <= k[0][0]) return { x: k[0][1], y: k[0][2] };
  for (let i = 1; i < k.length; i++) {
    if (f <= k[i][0]) {
      const u = (f - k[i - 1][0]) / (k[i][0] - k[i - 1][0]);
      return { x: k[i - 1][1] + (k[i][1] - k[i - 1][1]) * u, y: k[i - 1][2] + (k[i][2] - k[i - 1][2]) * u };
    }
  }
  const last = k[k.length - 1];
  return { x: last[1], y: last[2] };
};

const QUOTES: Record<Lang, [string, string]> = { en: ["“", "”"], ru: ["«", "»"], de: ["„", "“"] };

const capFont = (size: number, lh: number): React.CSSProperties => ({
  fontFamily: css("caption"),
  fontWeight: gs.fonts.caption.weight,
  fontSize: size,
  lineHeight: `${size * lh}px`,
  color: gs.color.ink,
  textShadow: gs.caption.shadow,
  whiteSpace: "pre",
  textAlign: "center",
});

const HAND = gs.hand_text;
const handFont = (size: number): React.CSSProperties => ({
  fontFamily: css("hand"),
  fontWeight: gs.fonts.hand.weight,
  fontSize: size,
  lineHeight: `${size * 1.1}px`,
  color: gs.color[HAND.fill as keyof typeof gs.color],
  // Outline outside the glyph: the stroke is painted first, the fill over it.
  WebkitTextStroke: `${HAND.stroke_px}px ${gs.color[HAND.stroke as keyof typeof gs.color]}`,
  paintOrder: "stroke fill",
  textShadow: HAND.shadow,
  whiteSpace: "pre",
});

/** Lines of a block, each centred on cx, stacked from top. */
const BlockLines: React.FC<{
  words: string[];
  block: Block;
  lh: number;
  cx: number;
  top: number;
  width: number;
  wordStyle: (i: number) => React.CSSProperties;
  font: (size: number, lh: number) => React.CSSProperties;
}> = ({ words, block, lh, cx, top, width, wordStyle, font }) => (
  <>
    {block.lines.map((line, li) => (
      <div
        key={li}
        style={{ position: "absolute", left: cx - width / 2, width, top: top + li * block.size * lh, ...font(block.size, lh) }}
      >
        {line.map((wi, j) => (
          <React.Fragment key={wi}>
            {j > 0 ? " " : ""}
            <span style={{ display: "inline-block", ...wordStyle(wi) }}>{words[wi]}</span>
          </React.Fragment>
        ))}
      </div>
    ))}
  </>
);

type Layout = {
  pages: (TimedPage & { words: string[]; times: { s: number; e: number }[] })[];
  title: { words: string[]; block: Block } | null;
  question: { words: string[]; block: Block } | null;
  quote: { words: string[]; block: Block; times: { s: number; e: number }[] | null; name: string; nameW: number } | null;
  labels: Record<string, { text: string; w: number; h: number }>;
};

/** Split display text into words; a lone dash sticks to the word before it. */
const tokens = (text: string): string[] =>
  text.split(/\s+/).filter(Boolean).reduce<string[]>((acc, w) => {
    if (/^[—–-]$/.test(w) && acc.length) acc[acc.length - 1] += `\u00a0${w}`;
    else acc.push(w);
    return acc;
  }, []);

const buildLayout = (p: GameShortProps, vo: Vo | undefined, measureCap: Measure, measureHand: Measure): Layout => {
  const lang = p.lang;
  const lines = (vo?.lines ?? []).slice().sort((a, b) => a.start - b.start);
  const skip = new Set([...(p.noCaption ?? []), ...(p.quote ? [p.quote.line] : [])]);
  const shown = lines.filter((l) => !skip.has(l.id));
  const pages: Layout["pages"] = [];
  shown.forEach((l, n) => {
    const words = l.words.map((w) => w.w);
    const pg = paginate(words, measureCap, gs.caption, `${lang}/${l.id}`);
    const next = shown[n + 1];
    const nextStart = next ? Math.min(...next.words.map((w) => w.s)) : null;
    for (const tp of timePages(l.id, pg, l.words, l.end, nextStart, gs.caption.lead_s, gs.caption.hold_s))
      pages.push({ ...tp, words, times: l.words });
  });
  const title = p.title ? (() => {
    const words = tokens(pick(p.title.text, lang, "title"));
    return { words, block: fitBlock(words, measureCap, gs.title) };
  })() : null;
  const question = p.question ? (() => {
    const words = tokens(pick(p.question.text, lang, "question"));
    return { words, block: fitBlock(words, measureHand, gs.question) };
  })() : null;
  const quote = p.quote ? (() => {
    const q = p.quote;
    const line: VoLine | undefined = lines.find((l) => l.id === q.line);
    const raw = line ? line.words.map((w) => w.w) : [];
    if (!raw.length) throw new Error(`gameshort: quote line "${q.line}" is not in the ${lang} voice-over`);
    const [o, c] = QUOTES[lang];
    const words = raw.map((w, i) => (i === 0 ? o : "") + w + (i === raw.length - 1 ? c : ""));
    const name = pick(q.name, lang, "quote name");
    return { words, block: fitBlock(words, measureCap, gs.quote), times: line ? line.words : null, name, nameW: measureHand(name, gs.quote.name_size) };
  })() : null;
  const labels: Layout["labels"] = {};
  for (const c of p.cues) {
    if (!c.label) continue;
    const text = pick(c.label, lang, `cue ${c.id} label`);
    labels[c.id] = { text, w: measureHand(text, gs.note.label_size), h: gs.note.label_size * 1.1 };
  }
  return { pages, title, question, quote, labels };
};

/** Load a gameshort-coverage/1 file (see gameshort.mjs coverage). */
const loadCoverage = async (url: string): Promise<CoverageMap> => {
  const j = (await (await fetch(url)).json()) as { format: string; grid: [number, number]; canvas: [number, number]; frames: string[] };
  if (j.format !== "gameshort-coverage/1") throw new Error(`gameshort: ${url} is not a gameshort-coverage/1 file`);
  const frames = j.frames.map((b64) => Uint8Array.from(atob(b64), (c) => c.charCodeAt(0)));
  return { grid: j.grid, canvas: j.canvas, frames };
};

/** The hook title's ink box at rest (lines, outline and the rise distance included). */
const titleBox = (l: NonNullable<Layout["title"]>, measure: Measure): Box => {
  const T = gs.title;
  const lh = l.block.size * T.line_height;
  const h = l.block.lines.length * lh;
  const w = Math.max(...l.block.lines.map((line) => measure(line.map((i) => l.words[i]).join(" "), l.block.size)));
  const pad = 16;
  return { x0: gs.caption.center_x - w / 2 - pad, x1: gs.caption.center_x + w / 2 + pad, y0: T.center_y - h / 2 - pad, y1: T.center_y + h / 2 + pad + T.rise_px };
};

const Title: React.FC<{ t: number; p: GameShortProps; l: NonNullable<Layout["title"]> }> = ({ t, p, l }) => {
  const T = gs.title;
  const from = p.title!.from;
  const out = 1 - ramp(t, p.title!.to, T.fade_s);
  const h = l.block.lines.length * l.block.size * T.line_height;
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <BlockLines
        words={l.words}
        block={l.block}
        lh={T.line_height}
        cx={gs.caption.center_x}
        top={T.center_y - h / 2}
        width={T.max_w + 80}
        font={capFont}
        wordStyle={(i) => {
          const v = easeOut(ramp(t, from + i * T.word_stagger_s, T.word_in_s));
          return { opacity: v, translate: `0px ${(1 - v) * T.rise_px}px` };
        }}
      />
    </AbsoluteFill>
  );
};

const Captions: React.FC<{ t: number; l: Layout }> = ({ t, l }) => {
  const C = gs.caption;
  return (
    <>
      {l.pages.map((pg, n) => {
        const op = pageOpacity(pg, t, C.fade_s);
        if (op <= 0) return null;
        const h = pg.lines.length * pg.size * C.line_height;
        return (
          <AbsoluteFill key={n} style={{ opacity: op }}>
            <BlockLines
              words={pg.words}
              block={pg}
              lh={C.line_height}
              cx={C.center_x}
              top={C.center_y - h / 2}
              width={C.max_w + 80}
              font={capFont}
              wordStyle={(i) => ({ opacity: wordOpacity(pg.times[i], t, C.dim_opacity, C.word_ramp_s) })}
            />
          </AbsoluteFill>
        );
      })}
    </>
  );
};

const Quote: React.FC<{ t: number; p: GameShortProps; l: NonNullable<Layout["quote"]> }> = ({ t, p, l }) => {
  const Q = gs.quote;
  const q = p.quote!;
  const op = Math.min(ramp(t, q.from, Q.fade_s), 1 - ramp(t, q.to, Q.fade_s));
  if (op <= 0) return null;
  const h = l.block.lines.length * l.block.size * Q.line_height;
  const nameTop = Q.top_y + h + Q.name_gap_px;
  const write = ramp(t, q.from + 0.1, gs.note.label_write_s);
  return (
    <AbsoluteFill style={{ opacity: op }}>
      <BlockLines
        words={l.words}
        block={l.block}
        lh={Q.line_height}
        cx={gs.caption.center_x}
        top={Q.top_y}
        width={Q.max_w + 80}
        font={capFont}
        wordStyle={(i) => ({ opacity: l.times ? wordOpacity(l.times[i], t, gs.caption.dim_opacity, gs.caption.word_ramp_s) : 1 })}
      />
      <div
        style={{
          position: "absolute",
          left: gs.caption.center_x - l.nameW / 2 - 24,
          top: nameTop,
          padding: "0 24px",
          ...handFont(Q.name_size),
          clipPath: `inset(0 ${(1 - write) * 100}% 0 0)`,
        }}
      >
        {l.name}
      </div>
    </AbsoluteFill>
  );
};

const Note: React.FC<{ t: number; f: number; cue: Cue; p: GameShortProps; label?: Layout["labels"][string] }> = ({ t, f, cue, p, label }) => {
  const N = gs.note;
  const out = 1 - ramp(t, cue.until, N.fade_s);
  if (t < cue.at || out <= 0) return null;
  const a = anchorAt(p.anchors[cue.anchor], cue.anchor, f);
  const seed = cue.seed ?? 7;
  let shape = "";
  let shapeDraw = N.loop_draw_s;
  let pts: Pt[] = [];
  if (cue.kind === "loop") {
    pts = loopPoints(a, cue.rx ?? 200, cue.ry ?? 120, cue.rot ?? 0, seed);
    shape = smoothPath(pts);
  } else if (cue.kind === "underline") {
    shape = underlinePath(a, cue.rx ?? 160, seed);
  } else {
    shapeDraw = 0;
  }
  // Ease in and out like a pen: the visible draw spans the whole loop_draw_s.
  const pShape = shapeDraw > 0 ? easeInOut(ramp(t, cue.at, shapeDraw)) : 1;
  const tLabel = cue.at + shapeDraw;
  const safeX = gs.safe.content_x as [number, number];
  const safeY = gs.safe.content_y as [number, number];
  let lc: Pt | null = null;
  let arrow: { shaft: string; head: string } | null = null;
  if (label) {
    // The label box as drawn: padded for glyph overhang, then tilted.
    const tilt = (Math.abs(N.label_tilt_deg) * Math.PI) / 180;
    const bw = (label.w + 48) * Math.cos(tilt) + label.h * Math.sin(tilt);
    const bh = (label.w + 48) * Math.sin(tilt) + label.h * Math.cos(tilt);
    lc = clampBox({ x: a.x + (cue.label_dx ?? 0), y: a.y + (cue.label_dy ?? 0) }, bw, bh, safeX, safeY);
    if (cue.kind === "loop" || cue.kind === "arrow") {
      const hit = cue.kind === "loop" ? nearest(pts, lc) : a;
      const dx = lc.x - hit.x;
      const dy = lc.y - hit.y;
      const len = Math.hypot(dx, dy) || 1;
      const tip = { x: hit.x + (dx / len) * N.arrow_gap_px, y: hit.y + (dy / len) * N.arrow_gap_px };
      arrow = arrowPaths(boxExit(lc, label.w * 0.9, label.h * 0.8, tip, N.arrow_gap_px), tip, N.arrow_head_px);
    }
  }
  const tArrow = tLabel;
  const pShaft = arrow ? ramp(t, tArrow, N.arrow_draw_s * 0.7) : 1;
  const pHead = arrow ? ramp(t, tArrow + N.arrow_draw_s * 0.7, N.arrow_draw_s * 0.3) : 1;
  const tWrite = arrow ? tArrow + N.arrow_draw_s : tLabel;
  const pWrite = ramp(t, tWrite, N.label_write_s);
  const stroke = {
    fill: "none",
    stroke: gs.color.marker,
    strokeWidth: N.stroke_px,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <svg width={gs.canvas.width} height={gs.canvas.height} style={{ position: "absolute", left: 0, top: 0 }}>
        {shape ? <path d={shape} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - pShape} {...stroke} /> : null}
        {arrow && pShaft > 0 ? <path d={arrow.shaft} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - pShaft} {...stroke} /> : null}
        {arrow && pHead > 0 ? <path d={arrow.head} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - pHead} {...stroke} /> : null}
      </svg>
      {label && lc && pWrite > 0 ? (
        <div
          style={{
            position: "absolute",
            left: lc.x - label.w / 2 - 24,
            top: lc.y - label.h / 2,
            padding: "0 24px",
            rotate: `${N.label_tilt_deg}deg`,
            ...handFont(N.label_size),
            clipPath: `inset(-20% ${(1 - pWrite) * 100}% -20% 0)`,
          }}
        >
          {label.text}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

const Question: React.FC<{ t: number; p: GameShortProps; l: NonNullable<Layout["question"]> }> = ({ t, p, l }) => {
  const Q = gs.question;
  const q = p.question!;
  const out = 1 - ramp(t, q.to, Q.fade_s);
  if (t < q.from || out <= 0) return null;
  const lh = Q.line_height * 1.1;
  const h = l.block.lines.length * l.block.size * lh;
  return (
    <AbsoluteFill style={{ opacity: out }}>
      {l.block.lines.map((line, li) => {
        const w = ramp(t, q.from + li * Q.write_s_per_line, Q.write_s_per_line);
        return (
          <div
            key={li}
            style={{
              position: "absolute",
              left: gs.caption.center_x - Q.max_w / 2 - 40,
              width: Q.max_w + 80,
              top: Q.center_y - h / 2 + li * l.block.size * lh,
              textAlign: "center",
              ...handFont(l.block.size),
              lineHeight: `${l.block.size * lh}px`,
              clipPath: `inset(-20% ${(1 - w) * 100}% -20% 0)`,
            }}
          >
            {line.map((i) => l.words[i]).join(" ")}
          </div>
        );
      })}
    </AbsoluteFill>
  );
};

const Explosion: React.FC<{ p: GameShortProps }> = ({ p }) => {
  const frame = useCurrentFrame();
  const { durationInFrames: dur, fps } = useVideoConfig();
  const ex = p.explosion;
  if (!ex) return null;
  const seam = ex.seamFrame ?? gs.loop.seam_frame;
  const s = seamAt(frame, dur, gs.loop, seam);
  const scale = gs.canvas.height / 1080;
  const w = 1920 * scale;
  const vstyle: React.CSSProperties = { position: "absolute", top: 0, height: gs.canvas.height, width: w, left: (gs.canvas.width - w) / 2 };
  return (
    <>
      <Sequence name="Explosion out" durationInFrames={startLen(gs.loop, seam)} premountFor={fps}>
        <OffthreadVideo src={src(ex.video)} trimBefore={seam} transparent muted style={vstyle} />
      </Sequence>
      <Sequence name="Explosion in" from={dur - endLen(gs.loop, seam)} durationInFrames={endLen(gs.loop, seam)} premountFor={fps}>
        <OffthreadVideo src={src(ex.video)} transparent muted style={vstyle} />
      </Sequence>
      <AbsoluteFill style={{ backgroundColor: gs.color.smoke, opacity: s.plate }} />
    </>
  );
};

const Sound: React.FC<{ p: GameShortProps; vo?: Vo }> = ({ p, vo }) => {
  const { durationInFrames: dur, fps } = useVideoConfig();
  const ex = p.explosion;
  const seam = ex?.seamFrame ?? gs.loop.seam_frame;
  const boom = boomParts(dur, seam, ex?.audioPadFrames ?? 0, fps);
  const gain = dbToGain(gs.loop.boom_gain_db);
  const music = dbToGain(gs.loop.music_gain_db);
  const duck = dbToGain(gs.loop.music_duck_db);
  const attackFrom = boom.attack.from;
  return (
    <>
      {ex?.audio ? (
        <Sequence name="Boom tail" from={boom.tail.from} premountFor={fps}>
          <Audio src={src(ex.audio)} trimBefore={boom.tail.trimBefore} volume={gain} />
        </Sequence>
      ) : null}
      {ex?.audio ? (
        <Sequence name="Boom attack" from={attackFrom} durationInFrames={boom.attack.durationInFrames} premountFor={fps}>
          <Audio src={src(ex.audio)} trimBefore={boom.attack.trimBefore} trimAfter={boom.attack.trimAfter} volume={gain} />
        </Sequence>
      ) : null}
      {vo?.audio ? <Audio src={src(vo.audio)} /> : null}
      {p.music ? (
        <Audio
          src={src(p.music.src)}
          volume={(f) => music * (1 - (1 - duck) * clamp01((f - (dur - seam - 6)) / 6))}
        />
      ) : null}
    </>
  );
};

export const GameShort: React.FC<GameShortProps> = (p) => {
  const frame = useCurrentFrame();
  const { fps, durationInFrames: dur } = useVideoConfig();
  const [handle] = useState(() => delayRender("gameshort fonts and coverage"));
  const [ready, setReady] = useState<{ coverage: CoverageMap | null } | null>(null);
  const coverageSrc = p.explosion?.coverage;
  useEffect(() => {
    Promise.all([loadGsFonts(), coverageSrc ? loadCoverage(src(coverageSrc)) : Promise.resolve(null)])
      .then(([, coverage]) => {
        setReady({ coverage });
        continueRender(handle);
      })
      .catch((e) => cancelRender(e));
  }, [handle, coverageSrc]);
  const fontsReady = ready !== null;
  const vo = p.vo[p.lang];
  const layout = useMemo(
    () => (fontsReady ? buildLayout(p, vo, measureWith("caption"), measureWith("hand")) : null),
    [fontsReady, p, vo],
  );
  useMemo(() => {
    if (!layout) return;
    const T = gs.title;
    const textOff = [
      ...layout.pages.map((pg) => ({ what: `caption ${pg.lineId}`, t: pg.end })),
      ...(p.title ? [{ what: "hook title", t: p.title.to + T.fade_s }] : []),
      ...(p.quote ? [{ what: "quote", t: p.quote.to + gs.quote.fade_s }] : []),
      ...(p.question ? [{ what: "closing question", t: p.question.to + gs.question.fade_s }] : []),
      ...p.cues.map((c) => ({ what: `note ${c.id}`, t: c.until + gs.note.fade_s })),
    ];
    const words = (vo?.lines ?? []).flatMap((l) => l.words.map((w) => ({ ...w, line: l.id })));
    const titleIn = layout.title && p.title ? p.title.from + (layout.title.words.length - 1) * T.word_stagger_s + T.word_in_s : null;
    const title = layout.title && p.title ? { box: titleBox(layout.title, measureWith("caption")), outAt: p.title.to } : null;
    const problems = checkLoop(
      { fps, dur, words, textOff, titleIn, title: p.explosion ? title : null, coverage: ready?.coverage ?? null },
      gs.loop,
      p.explosion?.seamFrame ?? gs.loop.seam_frame,
    );
    if (problems.length) throw new Error(`gameshort loop rules:\n- ${problems.join("\n- ")}`);
  }, [layout, p, vo, fps, dur, ready]);
  const t = frame / fps;
  return (
    <AbsoluteFill style={{ backgroundColor: gs.color.outline }}>
      {p.plate?.kind === "image" ? (
        <Img src={src(p.plate.src)} style={{ position: "absolute", width: "100%", height: "100%", objectFit: "cover" }} />
      ) : null}
      {p.plate?.kind === "video" ? (
        <OffthreadVideo src={src(p.plate.src)} muted style={{ position: "absolute", width: "100%", height: "100%", objectFit: "cover" }} />
      ) : null}
      {layout ? (
        <AbsoluteFill>
          {layout.title ? <Title t={t} p={p} l={layout.title} /> : null}
          {layout.quote ? <Quote t={t} p={p} l={layout.quote} /> : null}
          {p.cues.map((c) => (
            <Note key={c.id} t={t} f={frame} cue={c} p={p} label={layout.labels[c.id]} />
          ))}
          <Captions t={t} l={layout} />
          {layout.question ? <Question t={t} p={p} l={layout.question} /> : null}
        </AbsoluteFill>
      ) : null}
      <Explosion p={p} />
      <Sound p={p} vo={vo} />
    </AbsoluteFill>
  );
};

export const calculateGameShortMetadata: CalculateMetadataFunction<GameShortProps> = ({ props }) => ({
  durationInFrames: props.durationInFrames,
  fps: gs.canvas.fps,
  width: gs.canvas.width,
  height: gs.canvas.height,
});
