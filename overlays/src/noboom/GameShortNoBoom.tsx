// GENERATED COPY of ../gameshort/GameShort.tsx for duke-mirror-looking-glass (video-motion, 2026-11-25), not committed:
// identical except that checkLoop (the end-explosion seam rules) runs only when props.explosion is set. Re-copy if GameShort changes.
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
import { fitBlock, pageOpacity, paginate, timePages, wordOpacity, type Block, type Measure, type TimedPage } from "../gameshort/captionFit";
import { anchorAt } from "../gameshort/anchors";
import { checkCues, checkLabelBoxes, clipPagesAt, labelAt, snapPagesToCuts } from "../gameshort/cues";
import { css, loadGsFonts, measureWith } from "../gameshort/fonts";
import { arrowPaths, boxExit, labelBox, loopPoints, nearest, smoothPath, underlinePath, type Pt } from "../gameshort/marker";
import { photoBox, quoteCards, quoteTops, waveLine } from "../gameshort/quote";
import { boomParts, checkLoop, endLen, loopFor, seamAt, startFrom, startLen, type Box, type CoverageMap, type LoopTokens } from "../gameshort/seam";
import { dbToGain, gs } from "../gameshort/tokens";
import { pick, type Cue, type GameShortProps, type Lang, type QuoteCard, type Vo, type VoLine } from "../gameshort/types";

/** The loop numbers of this Video's explosion clip and its seam frame. */
const loopOf = (p: GameShortProps): { L: LoopTokens; seam: number } => {
  const L = loopFor(gs.loop, p.explosion?.loop);
  return { L, seam: p.explosion?.seamFrame ?? L.seam_frame };
};

const clamp01 = (v: number): number => (v < 0 ? 0 : v > 1 ? 1 : v);
const ramp = (t: number, a: number, len: number): number => clamp01((t - a) / len);
const easeOut = (v: number): number => 1 - Math.pow(1 - v, 3);
const easeInOut = (v: number): number => (1 - Math.cos(Math.PI * v)) / 2;

const src = (p: string): string => (/^(https?:|data:|blob:)/.test(p) ? p : staticFile(p));

/** How far a caption page's edge may sit from a cut before it is moved onto the cut. */
const CUT_SNAP_S = 0.25;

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
  quotes: { q: QuoteCard; words: string[]; block: Block; times: { s: number; e: number }[] | null; name: string; nameW: number }[];
  /** Per cue: the widest of its texts (w, for placement and the overlap check) and each text's own width. */
  labels: Record<string, { w: number; h: number; widths: Record<string, number> }>;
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
  // Text is gone when the end explosion starts: the last page's hold is cut there.
  const { L, seam } = loopOf(p);
  const textEnd = (p.durationInFrames - (p.explosion ? endLen(L, seam) : 0)) / gs.canvas.fps;
  const cards = quoteCards(p);
  const lines = (vo?.lines ?? []).slice().sort((a, b) => a.start - b.start);
  const skip = new Set([...(p.noCaption ?? []), ...cards.map((q) => q.line)]);
  const shown = lines.filter((l) => !skip.has(l.id));
  const pages: Layout["pages"] = [];
  shown.forEach((l, n) => {
    const words = l.words.map((w) => w.w);
    const pg = paginate(words, measureCap, gs.caption, `${lang}/${l.id}`);
    const next = shown[n + 1];
    const nextStart = next ? Math.min(...next.words.map((w) => w.s)) : null;
    const timed = timePages(l.id, pg, l.words, l.end, nextStart, gs.caption.lead_s, gs.caption.hold_s).map((tp) => ({ ...tp, words, times: l.words }));
    pages.push(...clipPagesAt(snapPagesToCuts(timed, p.cuts ?? [], CUT_SNAP_S), textEnd));
  });
  const title = p.title ? (() => {
    const words = tokens(pick(p.title.text, lang, "title"));
    return { words, block: fitBlock(words, measureCap, gs.title) };
  })() : null;
  const question = p.question ? (() => {
    const words = tokens(pick(p.question.text, lang, "question"));
    return { words, block: fitBlock(words, measureHand, gs.question) };
  })() : null;
  const quotes = cards.map((q) => {
    const line: VoLine | undefined = lines.find((l) => l.id === q.line);
    const raw = line ? line.words.map((w) => w.w) : [];
    if (!raw.length) throw new Error(`gameshort: quote line "${q.line}" is not in the ${lang} voice-over`);
    const [o, c] = QUOTES[lang];
    const words = raw.map((w, i) => (i === 0 ? o : "") + w + (i === raw.length - 1 ? c : ""));
    const name = pick(q.name, lang, "quote name");
    return { q, words, block: fitBlock(words, measureCap, gs.quote), times: line ? line.words : null, name, nameW: measureHand(name, gs.quote.name_size) };
  });
  const labels: Layout["labels"] = {};
  for (const c of p.cues) {
    if (!c.label) continue;
    const texts = [c.label, ...(c.steps ?? []).map((s) => s.label)].map((l, i) => pick(l, lang, `cue ${c.id} label${i ? ` step ${i}` : ""}`));
    const widths = Object.fromEntries(texts.map((tx) => [tx, measureHand(tx, gs.note.label_size)]));
    labels[c.id] = { w: Math.max(...Object.values(widths)), h: gs.note.label_size * 1.1, widths };
  }
  return { pages, title, question, quotes, labels };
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

const Quote: React.FC<{ t: number; l: Layout["quotes"][number] }> = ({ t, l }) => {
  const Q = gs.quote;
  const q = l.q;
  const op = Math.min(ramp(t, q.from, Q.fade_s), 1 - ramp(t, q.to, Q.fade_s));
  if (op <= 0) return null;
  const h = l.block.lines.length * l.block.size * Q.line_height;
  const wave = q.waveform && typeof q.waveform === "object" ? q.waveform.env : null;
  const box = wave ? { w: Q.max_w, h: Q.wave_h } : photoBox(q.photoSize, Q);
  const tops = quoteTops(wave || q.photo ? box.h : null, Q);
  const N = gs.note;
  const wstroke = { fill: "none", stroke: gs.color.marker_white, strokeWidth: N.stroke_px, strokeLinecap: "round" as const, strokeLinejoin: "round" as const };
  const whalo = { ...wstroke, stroke: gs.color.marker_halo, strokeOpacity: N.halo_alpha, strokeWidth: N.stroke_px * (1 + 2 * N.halo_ratio) };
  const nameTop = tops.words + h + Q.name_gap_px;
  const write = ramp(t, q.from + 0.1, gs.note.label_write_s);
  const rise = easeOut(ramp(t, q.from, Q.photo_in_s));
  return (
    <AbsoluteFill style={{ opacity: op }}>
      {wave && tops.photo !== null ? (
        <svg
          width={box.w + 40}
          height={box.h + 40}
          style={{ position: "absolute", left: gs.caption.center_x - box.w / 2 - 20, top: tops.photo - 20, opacity: rise }}
        >
          {(() => {
            const pts = waveLine(wave, Math.floor((t - q.from) * gs.canvas.fps), box.w, box.h, Q);
            const d = pts.map((pt, i) => `${i ? "L" : "M"}${(pt.x + 20).toFixed(1)} ${(pt.y + 20).toFixed(1)}`).join(" ");
            return (
              <>
                <path d={d} {...whalo} />
                <path d={d} {...wstroke} />
              </>
            );
          })()}
        </svg>
      ) : null}
      {!wave && q.photo && tops.photo !== null ? (
        <Img
          src={src(q.photo)}
          style={{
            position: "absolute",
            left: gs.caption.center_x - box.w / 2,
            top: tops.photo,
            width: box.w,
            height: box.h,
            objectFit: "cover",
            ...(q.photoPixelated ? { imageRendering: "pixelated" as const } : {}),
            opacity: rise,
            translate: `0px ${(1 - rise) * Q.photo_rise_px}px`,
            boxShadow: Q.photo_shadow,
          }}
        />
      ) : null}
      <BlockLines
        words={l.words}
        block={l.block}
        lh={Q.line_height}
        cx={gs.caption.center_x}
        top={tops.words}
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
  const text = label ? pick(labelAt(cue, t) ?? {}, p.lang, `cue ${cue.id} label`) : "";
  if (label) {
    // The label box as drawn (padded for glyph overhang, tilted), sized by the widest text so a
    // label that changes in place keeps its place; the same box the overlap check uses.
    lc = labelBox(a, cue.label_dx ?? 0, cue.label_dy ?? 0, label.w, label.h, N.label_tilt_deg, safeX, safeY).c;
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
    stroke: cue.color === "white" ? gs.color.marker_white : gs.color.marker,
    strokeWidth: N.stroke_px,
    strokeLinecap: "round" as const,
    strokeLinejoin: "round" as const,
  };
  // The dark halo under every marker stroke: halo_ratio × the stroke width on each side.
  const halo = { ...stroke, stroke: gs.color.marker_halo, strokeOpacity: N.halo_alpha, strokeWidth: N.stroke_px * (1 + 2 * N.halo_ratio) };
  const pen = (d: string, prog: number, key: string) => (
    <React.Fragment key={key}>
      <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - prog} {...halo} />
      <path d={d} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - prog} {...stroke} />
    </React.Fragment>
  );
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <svg width={gs.canvas.width} height={gs.canvas.height} style={{ position: "absolute", left: 0, top: 0 }}>
        {shape ? pen(shape, pShape, "shape") : null}
        {arrow && pShaft > 0 ? pen(arrow.shaft, pShaft, "shaft") : null}
        {arrow && pHead > 0 ? pen(arrow.head, pHead, "head") : null}
      </svg>
      {label && lc && pWrite > 0 ? (
        <div
          style={{
            position: "absolute",
            left: lc.x - label.widths[text] / 2 - 24,
            top: lc.y - label.h / 2,
            padding: "0 24px",
            rotate: `${N.label_tilt_deg}deg`,
            ...handFont(N.label_size),
            clipPath: `inset(-20% ${(1 - pWrite) * 100}% -20% 0)`,
          }}
        >
          {text}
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
  const { L, seam } = loopOf(p);
  const s = seamAt(frame, dur, L, seam);
  const scale = gs.canvas.height / 1080;
  const w = 1920 * scale;
  const vstyle: React.CSSProperties = {
    position: "absolute", top: 0, height: gs.canvas.height, width: w, left: (gs.canvas.width - w) / 2,
    ...(ex.pixelated ? { imageRendering: "pixelated" } : {}),
  };
  return (
    <>
      <Sequence name="Explosion out" durationInFrames={startLen(L, seam)} premountFor={fps}>
        <OffthreadVideo src={src(ex.video)} trimBefore={startFrom(L, seam)} transparent muted style={vstyle} />
      </Sequence>
      <Sequence name="Explosion in" from={dur - endLen(L, seam)} durationInFrames={endLen(L, seam)} premountFor={fps}>
        <OffthreadVideo src={src(ex.video)} transparent muted style={vstyle} />
      </Sequence>
      <AbsoluteFill style={{ backgroundColor: gs.color.smoke, opacity: s.plate }} />
    </>
  );
};

const Sound: React.FC<{ p: GameShortProps; vo?: Vo }> = ({ p, vo }) => {
  const { durationInFrames: dur, fps } = useVideoConfig();
  const ex = p.explosion;
  const { seam } = loopOf(p);
  // Without boom audio (a final mix that already carries it) there is nothing to place.
  const boom = ex?.audio ? boomParts(dur, seam, ex.audioPadFrames ?? 0, fps) : null;
  const gain = dbToGain(gs.loop.boom_gain_db);
  const music = dbToGain(gs.loop.music_gain_db);
  const duck = dbToGain(gs.loop.music_duck_db);
  return (
    <>
      {ex?.audio && boom ? (
        <Sequence name="Boom tail" from={boom.tail.from} premountFor={fps}>
          <Audio src={src(ex.audio)} trimBefore={boom.tail.trimBefore} volume={gain} />
        </Sequence>
      ) : null}
      {ex?.audio && boom ? (
        <Sequence name="Boom attack" from={boom.attack.from} durationInFrames={boom.attack.durationInFrames} premountFor={fps}>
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

export const GameShortNoBoom: React.FC<GameShortProps> = (p) => {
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
    // with captions off (p.showCaptions false) no caption page is drawn, so none enters the loop checks
    const pages = p.showCaptions === false ? [] : layout.pages;
    const textOff = [
      ...pages.map((pg) => ({ what: `caption ${pg.lineId}`, t: pg.end })),
      ...(p.title ? [{ what: "hook title", t: p.title.to + T.fade_s }] : []),
      ...layout.quotes.map((l) => ({ what: `quote ${l.q.line}`, t: l.q.to + gs.quote.fade_s })),
      ...(p.question ? [{ what: "closing question", t: p.question.to + gs.question.fade_s }] : []),
      ...p.cues.map((c) => ({ what: `note ${c.id}`, t: c.until + gs.note.fade_s })),
    ];
    const words = (vo?.lines ?? []).flatMap((l) => l.words.map((w) => ({ ...w, line: l.id })));
    const titleIn = layout.title && p.title ? p.title.from + (layout.title.words.length - 1) * T.word_stagger_s + T.word_in_s : null;
    const title = layout.title && p.title ? { box: titleBox(layout.title, measureWith("caption")), outAt: p.title.to } : null;
    const firstTextOn = pages.length ? Math.min(...pages.map((pg) => pg.start)) : null;
    const { L, seam } = loopOf(p);
    // noboom: a Short whose loop is a natural match cut (no end explosion) skips the explosion's seam rules; the label
    // rules (checkCues, checkLabelBoxes) still run.
    const problems = p.explosion ? checkLoop(
      { fps, dur, words, textOff, titleIn, firstTextOn: p.explosion ? firstTextOn : null, title: p.explosion ? title : null, coverage: ready?.coverage ?? null },
      L,
      seam,
    ) : [];
    problems.push(...checkCues(p.cues, p.cuts ?? [], gs.note.fade_s));
    const safeX = gs.safe.content_x as [number, number];
    const safeY = gs.safe.content_y as [number, number];
    const boxAt = (c: Cue, f: number) => {
      const lb = layout.labels[c.id];
      if (!lb) return null;
      const a = anchorAt(p.anchors[c.anchor], c.anchor, f);
      return labelBox(a, c.label_dx ?? 0, c.label_dy ?? 0, lb.w, lb.h, gs.note.label_tilt_deg, safeX, safeY).box;
    };
    problems.push(...checkLabelBoxes(p.cues, fps, gs.note.fade_s, boxAt, p.keepOut ?? []));
    if (problems.length) throw new Error(`gameshort loop rules: ${problems.join(" || ")}`);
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
          {layout.quotes.map((l) => (
            <Quote key={l.q.line} t={t} l={l} />
          ))}
          {p.cues.map((c) => (
            <Note key={c.id} t={t} f={frame} cue={c} p={p} label={layout.labels[c.id]} />
          ))}
          {layout.question ? <Question t={t} p={p} l={layout.question} /> : null}
        </AbsoluteFill>
      ) : null}
      <Explosion p={p} />
      {/* Captions ride above the explosion: the voice starts under the opening tail, and the
          first page must read there. checkLoop keeps them off the seam frames. */}
      {layout && p.showCaptions !== false ? <Captions t={t} l={layout} /> : null}
      <Sound p={p} vo={vo} />
    </AbsoluteFill>
  );
};

export const calculateNoBoomMetadata: CalculateMetadataFunction<GameShortProps> = ({ props }) => ({
  durationInFrames: props.durationInFrames,
  fps: gs.canvas.fps,
  width: gs.canvas.width,
  height: gs.canvas.height,
});
