// GameLong: the 16:9 long video in the Marker style. A 1920×1080 layout (rendered with --scale 2 to
// 3840×2160). Layers, bottom to top: per-shot plates → diagrams → marker notes → quote cards →
// captions → black (chapter dips and the tail). Every value is a function of the frame; every time
// in the props was resolved from a word key (build.ts).
import React, { useEffect, useMemo, useState } from "react";
import {
  AbsoluteFill,
  Audio,
  cancelRender,
  continueRender,
  delayRender,
  Freeze,
  Img,
  OffthreadVideo,
  Sequence,
  staticFile,
  useCurrentFrame,
  useVideoConfig,
  type CalculateMetadataFunction,
} from "remotion";
import {
  pageOpacity,
  paginate,
  timePages,
  wordOpacity,
  type Block,
  type Measure,
  type TimedPage,
} from "../gameshort/captionFit";
import { anchorAt } from "../gameshort/anchors";
import { checkCues, checkLabelBoxes, labelAt, snapPagesToCuts } from "../gameshort/cues";
import { css, loadGsFonts, measureWith } from "../gameshort/fonts";
import {
  arrowPaths,
  boxExit,
  labelBox,
  loopPoints,
  nearest,
  smoothPath,
  underlinePath,
  type Pt,
} from "../gameshort/marker";
import { photoBox, quoteCards, quoteTops, waveLine } from "../gameshort/quote";
import {
  pick,
  type Cue,
  type Lang,
  type QuoteCard,
  type Vo,
} from "../gameshort/types";
import { blackAt, clamp01, easeInOut, moveAt, plateBlendAt, plateFrameAt } from "./geom";
import { camCss, countAt, diagramCam, dimAt, fmtNum, growAt, pulseAt, staggerProg, subpaths } from "./motion";
import { gl } from "./tokens";
import type { Card, CardMap, Diagram, GameLongProps, Shot, Tag } from "./types";

const W = gl.canvas.width;
const H = gl.canvas.height;
const ramp = (t: number, a: number, len: number): number =>
  clamp01((t - a) / len);
const easeOut = (v: number): number => 1 - Math.pow(1 - v, 3);
const src = (p: string): string =>
  /^(https?:|data:|blob:)/.test(p) ? p : staticFile(p);
const CUT_SNAP_S = 0.25;
const QUOTES: Record<Lang, [string, string]> = {
  en: ["“", "”"],
  ru: ["«", "»"],
  de: ["„", "“"],
};
const SAFE_X = gl.safe.content_x as [number, number];
const SAFE_Y = gl.safe.content_y as [number, number];
const N = gl.note;

const capFont = (size: number, lh: number): React.CSSProperties => ({
  fontFamily: css("caption"),
  fontWeight: gl.fonts.caption.weight,
  fontSize: size,
  lineHeight: `${size * lh}px`,
  color: gl.color.ink,
  textShadow: gl.caption.shadow,
  whiteSpace: "pre",
  textAlign: "center",
});

const HAND = gl.hand_text;
const handFont = (size: number): React.CSSProperties => ({
  fontFamily: css("hand"),
  fontWeight: gl.fonts.hand.weight,
  fontSize: size,
  lineHeight: `${size * 1.1}px`,
  color: gl.color[HAND.fill as keyof typeof gl.color],
  WebkitTextStroke: `${HAND.stroke_px}px ${gl.color[HAND.stroke as keyof typeof gl.color]}`,
  paintOrder: "stroke fill",
  textShadow: HAND.shadow,
  whiteSpace: "pre",
});

const strokeOf = (color: "marker" | "white" | undefined) => ({
  fill: "none",
  stroke: color === "white" ? gl.color.marker_white : gl.color.marker,
  strokeWidth: N.stroke_px,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
});
const haloOf = (s: ReturnType<typeof strokeOf>) => ({
  ...s,
  stroke: gl.color.marker_halo,
  strokeOpacity: N.halo_alpha,
  strokeWidth: N.stroke_px * (1 + 2 * N.halo_ratio),
});

/** A marker stroke drawn on to `prog` (0..1), dark halo under it. */
const Pen: React.FC<{
  d: string;
  prog: number;
  color?: "marker" | "white";
}> = ({ d, prog, color }) => {
  const s = strokeOf(color);
  return (
    <>
      <path
        d={d}
        pathLength={1}
        strokeDasharray="1 1"
        strokeDashoffset={1 - prog}
        {...haloOf(s)}
      />
      <path
        d={d}
        pathLength={1}
        strokeDasharray="1 1"
        strokeDashoffset={1 - prog}
        {...s}
      />
    </>
  );
};

/** Handwritten text centred on (x, y), written left to right over `p` (0..1). */
const Hand: React.FC<{
  text: string;
  x: number;
  y: number;
  w: number;
  size: number;
  p: number;
  tilt?: number;
}> = ({ text, x, y, w, size, p, tilt }) =>
  p > 0 ? (
    <div
      style={{
        position: "absolute",
        left: x - w / 2 - 24,
        top: y - (size * 1.1) / 2,
        padding: "0 24px",
        rotate: `${tilt ?? N.label_tilt_deg}deg`,
        ...handFont(size),
        clipPath: `inset(-20% ${(1 - p) * 100}% -20% 0)`,
      }}
    >
      {text}
    </div>
  ) : null;

const BlockLines: React.FC<{
  words: string[];
  block: Block;
  lh: number;
  cx: number;
  top: number;
  width: number;
  wordStyle: (i: number) => React.CSSProperties;
}> = ({ words, block, lh, cx, top, width, wordStyle }) => (
  <>
    {block.lines.map((line, li) => (
      <div
        key={li}
        style={{
          position: "absolute",
          left: cx - width / 2,
          width,
          top: top + li * block.size * lh,
          ...capFont(block.size, lh),
        }}
      >
        {line.map((wi, j) => (
          <React.Fragment key={wi}>
            {j > 0 ? " " : ""}
            <span style={{ display: "inline-block", ...wordStyle(wi) }}>
              {words[wi]}
            </span>
          </React.Fragment>
        ))}
      </div>
    ))}
  </>
);

type Page = TimedPage & { words: string[]; times: { s: number; e: number }[] };

type Layout = {
  pages: Page[];
  quotes: {
    q: QuoteCard;
    words: string[];
    pages: Page[];
    name: string;
    nameW: number;
    size: number;
    lines: number;
  }[];
  labels: Record<
    string,
    { w: number; h: number; widths: Record<string, number> }
  >;
  /** Width of each diagram text at its size. */
  texts: Record<string, number>;
};

const buildLayout = (
  p: GameLongProps,
  measureCap: Measure,
  measureHand: Measure,
): Layout => {
  const lang = p.lang;
  const fps = gl.canvas.fps;
  const cards = quoteCards(p);
  const cuts = p.shots.slice(1).map((s) => s.from_f / fps);
  const textEnd = p.blackFrom_f / fps;
  const lines = p.vo.lines.slice().sort((a, b) => a.start - b.start);
  const skip = new Set([...(p.noCaption ?? []), ...cards.map((q) => q.line)]);
  const shown = lines.filter((l) => !skip.has(l.id) && l.words.length);
  const C = gl.caption;
  const clip = (pg: Page[], t: number) =>
    pg.map((x) => (x.end > t ? { ...x, end: Math.max(x.start, t) } : x));
  const pages: Page[] = [];
  shown.forEach((l, n) => {
    const words = l.words.map((w) => w.w);
    const pg = paginate(words, measureCap, C, `${lang}/${l.id}`);
    const next = shown[n + 1];
    const nextStart = next ? Math.min(...next.words.map((w) => w.s)) : null;
    const timed = timePages(
      l.id,
      pg,
      l.words,
      l.end,
      nextStart,
      C.lead_s,
      C.hold_s,
    ).map((tp) => ({ ...tp, words, times: l.words }));
    pages.push(...clip(snapPagesToCuts(timed, cuts, CUT_SNAP_S), textEnd));
  });
  const Q = gl.quote;
  const quotes = cards.map((q) => {
    const line = lines.find((l) => l.id === q.line);
    if (!line || !line.words.length)
      throw new Error(
        `gamelong: quote line "${q.line}" is not in the ${lang} voice-over`,
      );
    const name = pick(q.name, lang, "quote name");
    // No-text mode (the long_16x9 default, `words: false`): name, year and the waveform only; the voice carries the
    // words, so nothing on screen needs a dub.
    if (!quoteHasWords(q))
      return { q, words: [], pages: [], name, nameW: measureHand(name, Q.name_size), size: 0, lines: 0 };
    const [o, c] = QUOTES[lang];
    // The card shows the source's own words (`text`, verbatim: "2 years", "(real)", "[…]") when the voice reads
    // them differently; each shown word takes the time of the spoken word at the same relative place.
    const shownText = (q as QuoteCard & { text?: string | null }).text;
    const raw = shownText
      ? shownText.split(/\s+/).filter(Boolean)
      : line.words.map((w) => w.w);
    const M = line.words.length;
    const times = shownText
      ? raw.map(
          (_, i) =>
            line.words[Math.min(M - 1, Math.floor((i * M) / raw.length))],
        )
      : line.words;
    const words = raw.map(
      (w, i) => (i === 0 ? o : "") + w + (i === raw.length - 1 ? c : ""),
    );
    // A long quote pages the way captions do; the photo (or waveform) and the name stay.
    const pg = paginate(
      words,
      measureCap,
      {
        size: Q.size,
        size_soft_min: Q.size_soft_min,
        size_min: Q.size_min,
        max_w: Q.max_w,
        max_lines: Q.max_lines,
      },
      `quote ${q.line}`,
    );
    const timed = timePages(
      q.line,
      pg,
      times,
      line.end,
      null,
      Q.page_lead_s,
      Q.page_hold_s,
    ).map((tp, i) => ({
      ...tp,
      start: i === 0 ? q.from : tp.start,
      end: i === pg.length - 1 ? q.to : Math.min(tp.end, q.to),
      words,
      times,
    }));
    const size = Math.min(...pg.map((x) => x.size));
    return {
      q,
      words,
      pages: timed,
      name,
      nameW: measureHand(name, Q.name_size),
      size,
      lines: Math.max(...pg.map((x) => x.lines.length)),
    };
  });
  const labels: Layout["labels"] = {};
  for (const c of p.cues) {
    if (!c.label) continue;
    const texts = [c.label, ...(c.steps ?? []).map((s) => s.label)].map(
      (l, i) => pick(l, lang, `cue ${c.id} label${i ? ` step ${i}` : ""}`),
    );
    const widths = Object.fromEntries(
      texts.map((tx) => [tx, measureHand(tx, N.label_size)]),
    );
    labels[c.id] = {
      w: Math.max(...Object.values(widths)),
      h: N.label_size * 1.1,
      widths,
    };
  }
  const texts: Record<string, number> = {};
  const T = gl.timeline;
  const D = gl.diagram;
  for (const d of p.diagrams) {
    if (d.kind === "timeline")
      for (const k of d.ticks) {
        if (k.label)
          texts[pick(k.label, lang, `${d.id} tick`)] = measureHand(
            pick(k.label, lang, `${d.id} tick`),
            N.label_size,
          );
        if (k.sub)
          texts[`sub:${pick(k.sub, lang, `${d.id} sub`)}`] = measureHand(
            pick(k.sub, lang, `${d.id} sub`),
            T.sub_size,
          );
      }
    if (d.kind === "rename")
      for (const s of [d.a, d.b])
        texts[pick(s, lang, d.id)] = measureHand(
          pick(s, lang, d.id),
          D.text_size,
        );
    if (d.kind === "strike")
      texts[pick(d.text, lang, d.id)] = measureHand(
        pick(d.text, lang, d.id),
        D.text_size,
      );
    if (d.kind === "bars") {
      const slot = d.h / d.bars.length;
      const size = Math.min(N.label_size, Math.min(96, slot * 0.46) * 0.95);
      for (const b of d.bars) {
        texts[`n:${fmtNum(b.value)}`] = measureHand(fmtNum(b.value), size);
        if (b.label) texts[`bar:${pick(b.label, lang, d.id)}`] = measureHand(pick(b.label, lang, d.id), size * 0.72);
      }
    }
    if (d.kind === "counter") {
      texts[`n:${fmtNum(d.value)}`] = measureHand(fmtNum(d.value), d.size ?? D.text_size * 1.4);
      if (d.label) texts[`cl:${pick(d.label, lang, d.id)}`] = measureHand(pick(d.label, lang, d.id), N.label_size);
    }
  }
  const K = gl.card;
  for (const c of p.cards ?? []) {
    texts[`card:${pick(c.text, lang, c.id)}`] = measureHand(pick(c.text, lang, c.id), c.title ? K.top_size : K.title_size);
    if (c.title) texts[`card:${pick(c.title, lang, c.id)}`] = measureHand(pick(c.title, lang, c.id), K.title_size);
  }
  for (const g of p.tags ?? []) texts[`tag:${pick(g.text, lang, g.id)}`] = measureHand(pick(g.text, lang, g.id), gl.corner_tag.size);
  return { pages, quotes, labels, texts };
};

/** The corner tag's box (layout px) for the label check. */
const tagBox = (g: Tag, lang: Lang, texts: Layout["texts"]): [number, number, number, number] => {
  const T = gl.corner_tag;
  const w = texts[`tag:${pick(g.text, lang, g.id)}`] ?? 400;
  return [T.x - 16, T.y - T.size * 0.65, T.x + w + 24, T.y + T.size * 0.65];
};

/** The small trick map inside a card, its pins, and this part's pin lit red. */
const CardMapView: React.FC<{ t: number; c: Card; m: CardMap }> = ({ t, c, m }) => {
  const K = gl.card;
  const h = K.map_h;
  const w = (h * m.size[0]) / m.size[1];
  const x0 = W / 2 - w / 2;
  const y0 = K.map_cy - h / 2;
  const k = h / m.size[1];
  const rise = easeOut(ramp(t, c.from, gl.quote.photo_in_s));
  const lit = c.pin ? m.pins[c.pin] : null;
  const pop = ramp(t, c.from + 0.15, K.pin_pop_s);
  const ring = lit ? loopPoints({ x: x0 + lit[0] * k, y: y0 + lit[1] * k }, K.pin_lit_r, K.pin_lit_r * 0.9, 0, 11) : null;
  return (
    <AbsoluteFill style={{ opacity: rise, translate: `0px ${(1 - rise) * gl.quote.photo_rise_px}px` }}>
      <Img
        src={src(m.src)}
        style={{ position: "absolute", left: x0, top: y0, width: w, height: h, filter: (gl.card as { map_shadow?: string }).map_shadow ?? "drop-shadow(0 4px 10px rgba(0, 0, 0, 0.6))" }}
      />
      <svg width={W} height={H} style={{ position: "absolute", left: 0, top: 0 }}>
        {Object.entries(m.pins).map(([name, q]) =>
          name === c.pin ? null : (
            <circle key={name} cx={x0 + q[0] * k} cy={y0 + q[1] * k} r={K.pin_r} fill={gl.color.marker_white} stroke={gl.color.marker_halo} strokeWidth={4} />
          ),
        )}
        {lit && pop > 0 ? (
          <>
            <circle cx={x0 + lit[0] * k} cy={y0 + lit[1] * k} r={K.pin_r * (1 + 0.6 * easeOut(pop))} fill={gl.color.marker} stroke={gl.color.marker_halo} strokeWidth={4} />
            {ring ? <Pen d={smoothPath(ring)} prog={easeInOut(pop)} color="marker" /> : null}
          </>
        ) : null}
      </svg>
    </AbsoluteFill>
  );
};

/** A card over the trick map plate: the plate's own pin for this part, lit red above the card's dim. */
const OwnPin: React.FC<{ t: number; c: Card; at: { x: number; y: number } }> = ({ t, c, at }) => {
  const K = gl.card;
  const pop = ramp(t, c.from + 0.15, K.pin_pop_s);
  if (pop <= 0) return null;
  const ring = loopPoints(at, K.pin_lit_r * 1.6, K.pin_lit_r * 1.45, 0, 11);
  return (
    <svg width={W} height={H} style={{ position: "absolute", left: 0, top: 0 }}>
      <circle cx={at.x} cy={at.y} r={K.pin_r * 1.6 * (1 + 0.6 * easeOut(pop))} fill={gl.color.marker} stroke={gl.color.marker_halo} strokeWidth={4} />
      <Pen d={smoothPath(ring)} prog={easeInOut(pop)} color="marker" />
    </svg>
  );
};

/** The small map-pin glyph before a card's "N/6". */
const PinIcon: React.FC<{ t: number; c: Card; x: number; y: number; size: number }> = ({ t, c, x, y, size }) => {
  const s = size * 0.42;
  const pop = easeOut(ramp(t, c.from, gl.card.write_s));
  if (pop <= 0) return null;
  const d = `M${x} ${y + s} C${x - s * 0.9} ${y + s * 0.1} ${x - s * 0.75} ${y - s} ${x} ${y - s} C${x + s * 0.75} ${y - s} ${x + s * 0.9} ${y + s * 0.1} ${x} ${y + s} Z`;
  return (
    <svg width={W} height={H} style={{ position: "absolute", left: 0, top: 0, opacity: pop }}>
      <path d={d} fill={gl.color.marker} stroke={gl.color.marker_halo} strokeWidth={4} />
      <circle cx={x} cy={y - s * 0.3} r={s * 0.28} fill={gl.color.marker_white} />
    </svg>
  );
};

/** A part card: "lie N/6" small, the title big, the trick map with the pin; handwritten, no panel. */
const CardView: React.FC<{ t: number; c: Card; p: GameLongProps; texts: Layout["texts"] }> = ({ t, c, p, texts }) => {
  const K = gl.card;
  const op = Math.min(ramp(t, c.from, K.fade_s), 1 - ramp(t, c.until - K.fade_s, K.fade_s));
  if (op <= 0) return null;
  const top = pick(c.text, p.lang, c.id);
  const title = c.title ? pick(c.title, p.lang, c.id) : null;
  return (
    <AbsoluteFill style={{ opacity: op }}>
      <AbsoluteFill style={{ backgroundColor: gl.color.outline, opacity: K.dim }} />
      {title ? (
        <>
          <Hand text={top} x={W / 2} y={K.top_y} w={texts[`card:${top}`]} size={K.top_size} p={ramp(t, c.from, K.write_s)} tilt={-2} />
          <Hand text={title} x={W / 2} y={K.title_y} w={texts[`card:${title}`]} size={K.title_size} p={ramp(t, c.from + 0.12, K.write_s * 1.4)} tilt={-2} />
        </>
      ) : (
        <Hand text={top} x={W / 2} y={K.title_y} w={texts[`card:${top}`]} size={K.title_size} p={ramp(t, c.from, K.write_s * 1.4)} tilt={-2} />
      )}
      {p.cardMap && c.pin ? <CardMapView t={t} c={c} m={p.cardMap} /> : null}
      {c.pinAt ? <OwnPin t={t} c={c} at={c.pinAt} /> : null}
      {title ? <PinIcon t={t} c={c} x={W / 2 - (texts[`card:${top}`] ?? 0) / 2 - K.top_size * 0.45} y={K.top_y} size={K.top_size} /> : null}
    </AbsoluteFill>
  );
};

const TagView: React.FC<{ t: number; g: Tag; lang: Lang; texts: Layout["texts"] }> = ({ t, g, lang, texts }) => {
  const T = gl.corner_tag;
  const op = 1 - ramp(t, g.until, T.fade_s);
  if (t < g.from || op <= 0) return null;
  const s = pick(g.text, lang, g.id);
  const w = texts[`tag:${s}`];
  return (
    <AbsoluteFill style={{ opacity: op }}>
      <Hand text={s} x={T.x + w / 2} y={T.y} w={w} size={T.size} p={ramp(t, g.from, T.write_s)} tilt={-2} />
    </AbsoluteFill>
  );
};

/** Shot plate: a video at its fitted playback rate, or a still moved by its camera keys. */
const Plate: React.FC<{ sh: Shot }> = ({ sh }) => {
  const frame = useCurrentFrame();
  const f = frame + sh.from_f;
  const p = sh.plate;
  if (!p) return null;
  const cam = moveAt(sh.move, f, W, H);
  const moved: React.CSSProperties = sh.move
    ? {
        transformOrigin: "0 0",
        translate: `${W / 2 - cam.x * cam.zoom}px ${H / 2 - cam.y * cam.zoom}px`,
        scale: String(cam.zoom),
      }
    : {};
  const box: React.CSSProperties = {
    position: "absolute",
    left: 0,
    top: 0,
    width: W,
    height: H,
    objectFit: "cover",
    ...moved,
  };
  const ib = insetBg(sh, f);
  const dim = 1 - (1 - dimAt(sh, f)) * (1 - gl.inset.bg_dim * ib);
  return (
    <AbsoluteFill>
      <AbsoluteFill style={ib > 0 ? { filter: `blur(${(gl.inset.bg_blur_px * ib).toFixed(2)}px)` } : undefined}>
        {p.kind === "video" ? (
          // The plate frame is chosen here (fitted rate, slowed under a part card), the same function that keys
          // the anchors, so notes stay on their points.
          <>
            <Freeze frame={plateFrameAt(sh, f)}>
              <OffthreadVideo src={src(p.src)} muted style={box} />
            </Freeze>
            {/* Slowed under a part card: the next plate frame blends in by the fraction, so no frame repeats. */}
            {(() => {
              const b = plateBlendAt(sh, f);
              return b ? (
                <AbsoluteFill style={{ opacity: b.w }}>
                  <Freeze frame={b.next}>
                    <OffthreadVideo src={src(p.src)} muted style={box} />
                  </Freeze>
                </AbsoluteFill>
              ) : null;
            })()}
          </>
        ) : (
          <Img src={src(p.src)} style={box} />
        )}
      </AbsoluteFill>
      {dim > 0 ? (
        <AbsoluteFill
          style={{ backgroundColor: gl.color.outline, opacity: dim }}
        />
      ) : null}
      <InsetView sh={sh} f={f} />
    </AbsoluteFill>
  );
};

/** The honesty icon (no words): `real` a video camera with a red record dot, `render` an isometric cube. */
const MarkIcon: React.FC<{ kind: "real" | "render"; cx: number; cy: number; op: number }> = ({ kind, cx, cy, op }) => {
  const M = gl.mark;
  const r = M.d / 2;
  if (op <= 0) return null;
  return (
    <svg width={M.d + 4} height={M.d + 4} viewBox={`${-r - 2} ${-r - 2} ${M.d + 4} ${M.d + 4}`}
      style={{ position: "absolute", left: cx - r - 2, top: cy - r - 2, opacity: op, filter: M.shadow, overflow: "visible" }}>
      <circle r={r} fill={M.glass} stroke={M.edge} strokeWidth={2} />
      {kind === "real" ? (
        <g>
          <rect x={-17} y={-11} width={24} height={22} rx={4} fill={M.ink} />
          <path d="M9 -5 L19 -11 V11 L9 5 Z" fill={M.ink} />
          <circle cx={-5} cy={0} r={5.5} fill={M.rec} />
        </g>
      ) : (
        <g fill="none" stroke={M.ink} strokeWidth={3.2} strokeLinejoin="round">
          <path d="M0 -17 L15 -8.5 V8.5 L0 17 L-15 8.5 V-8.5 Z" />
          <path d="M-15 -8.5 L0 0 L15 -8.5 M0 0 V17" />
        </g>
      )}
    </svg>
  );
};

/** A framed proof clip over the plate: pops in, plays 1x from in_f, pushes in slowly. */
const InsetView: React.FC<{ sh: Shot; f: number }> = ({ sh, f }) => {
  const k = sh.inset;
  if (!k || f < k.from_f || f >= k.to_f) return null;
  const I = gl.inset;
  const fps = gl.canvas.fps;
  const pop = easeOut(clamp01((f - k.from_f) / (I.pop_s * fps)));
  const life = clamp01((f - k.from_f) / Math.max(1, k.to_f - k.from_f - 1));
  const [cx, cy, w, h] = k.box;
  const s = I.pop_from + (1 - I.pop_from) * pop;
  const clipF = Math.min((k.frames ?? 1e9) - 1, k.in_f + (f - k.from_f));
  return (
    <AbsoluteFill>
      <div style={{ position: "absolute", left: cx - w / 2, top: cy - h / 2, width: w, height: h, opacity: pop, scale: String(s),
        borderRadius: I.radius, overflow: "hidden", boxShadow: `0 0 0 ${I.border_px}px ${I.edge}, ${I.shadow}` }}>
        <Freeze frame={clipF}>
          <OffthreadVideo src={src(k.src)} muted style={{ width: w, height: h, objectFit: "cover", scale: String(1 + (k.push - 1) * easeInOut(life)) }} />
        </Freeze>
      </div>
      {k.mark ? <MarkIcon kind={k.mark} cx={cx + (w / 2) * s + gl.mark.inset_dx} cy={cy - (h / 2) * s + gl.mark.inset_dy} op={pop} /> : null}
    </AbsoluteFill>
  );
};

/** The plate's dim and blur while its inset is up (eased in with the pop). */
const insetBg = (sh: Shot, f: number): number => {
  const k = sh.inset;
  if (!k || f < k.from_f || f >= k.to_f) return 0;
  return easeOut(clamp01((f - k.from_f) / (gl.inset.pop_s * gl.canvas.fps)));
};

/** Where the frame's icon (or the inset's) sits on frame f, for the label check: [x0, y0, x1, y1] or null. */
const markBox = (sh: Shot, f: number): [number, number, number, number] | null => {
  const M = gl.mark;
  const r = M.d / 2 + 6;
  const k = sh.inset;
  if (k && k.mark && f >= k.from_f && f < k.to_f) {
    const [cx, cy, w, h] = k.box;
    const x = cx + w / 2 + M.inset_dx;
    const y = cy - h / 2 + M.inset_dy;
    return [x - r, y - r, x + r, y + r];
  }
  return sh.mark ? [M.cx - r, M.cy - r, M.cx + r, M.cy + r] : null;
};

const Note: React.FC<{
  t: number;
  f: number;
  cue: Cue;
  p: GameLongProps;
  label?: Layout["labels"][string];
}> = ({ t, f, cue, p, label }) => {
  const out = 1 - ramp(t, cue.until, N.fade_s);
  if (t < cue.at || out <= 0) return null;
  const a = anchorAt(p.anchors[cue.anchor], cue.anchor, f);
  const seed = cue.seed ?? 7;
  let shape = "";
  let shapeDraw = N.loop_draw_s;
  let pts: Pt[] = [];
  if (cue.kind === "loop") {
    pts = loopPoints(a, cue.rx ?? 160, cue.ry ?? 100, cue.rot ?? 0, seed);
    shape = smoothPath(pts);
  } else if (cue.kind === "underline") {
    shape = underlinePath(a, cue.rx ?? 140, seed);
  } else {
    shapeDraw = 0;
  }
  const pShape = shapeDraw > 0 ? easeInOut(ramp(t, cue.at, shapeDraw)) : 1;
  const tLabel = cue.at + shapeDraw;
  let lc: Pt | null = null;
  let arrow: { shaft: string; head: string } | null = null;
  const text = label
    ? pick(labelAt(cue, t) ?? {}, p.lang, `cue ${cue.id} label`)
    : "";
  if (label) {
    lc = labelBox(
      a,
      cue.label_dx ?? 0,
      cue.label_dy ?? 0,
      label.w,
      label.h,
      N.label_tilt_deg,
      SAFE_X,
      SAFE_Y,
    ).c;
    if (cue.kind === "loop" || cue.kind === "arrow") {
      const hit = cue.kind === "loop" ? nearest(pts, lc) : a;
      const dx = lc.x - hit.x;
      const dy = lc.y - hit.y;
      const len = Math.hypot(dx, dy) || 1;
      const tip = {
        x: hit.x + (dx / len) * N.arrow_gap_px,
        y: hit.y + (dy / len) * N.arrow_gap_px,
      };
      arrow = arrowPaths(
        boxExit(lc, label.w * 0.9, label.h * 0.8, tip, N.arrow_gap_px),
        tip,
        N.arrow_head_px,
      );
    }
  }
  const pShaft = arrow ? ramp(t, tLabel, N.arrow_draw_s * 0.7) : 1;
  const pHead = arrow
    ? ramp(t, tLabel + N.arrow_draw_s * 0.7, N.arrow_draw_s * 0.3)
    : 1;
  const pWrite = ramp(
    t,
    arrow ? tLabel + N.arrow_draw_s : tLabel,
    N.label_write_s,
  );
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <svg
        width={W}
        height={H}
        style={{ position: "absolute", left: 0, top: 0 }}
      >
        {shape ? <Pen d={shape} prog={pShape} color={cue.color} /> : null}
        {arrow && pShaft > 0 ? (
          <Pen d={arrow.shaft} prog={pShaft} color={cue.color} />
        ) : null}
        {arrow && pHead > 0 ? (
          <Pen d={arrow.head} prog={pHead} color={cue.color} />
        ) : null}
      </svg>
      {label && lc ? (
        <Hand
          text={text}
          x={lc.x}
          y={lc.y}
          w={label.widths[text]}
          size={N.label_size}
          p={pWrite}
        />
      ) : null}
    </AbsoluteFill>
  );
};

const DiagramView: React.FC<{
  t: number;
  d: Diagram;
  lang: Lang;
  texts: Layout["texts"];
}> = ({ t, d, lang, texts }) => {
  // the ask (cta) runs its own way out and is gone by `until`
  const out = d.kind === "cta" ? (t < d.until ? 1 : 0) : 1 - ramp(t, d.until, d.kind === "badge" ? d.fade_s : N.fade_s);
  if (t < d.from || out <= 0) return null;
  const D = gl.diagram;
  const T = gl.timeline;
  if (d.kind === "timeline") {
    const axis = `M${d.x[0]} ${d.y} L${d.x[1]} ${d.y}`;
    const latest = d.ticks.reduce((k, tk, i) => (t >= tk.at ? i : k), -1);
    const sIn = ramp(t, d.from, T.axis_draw_s);
    return (
      <AbsoluteFill style={{ opacity: out }}>
        {/* The strip: a soft darkening of the moving plate under the timeline, down into the caption band. */}
        <div
          style={{
            position: "absolute",
            left: 0,
            width: W,
            top: T.strip_from_y,
            height: H - T.strip_from_y,
            opacity: sIn * T.strip_alpha,
            background: `linear-gradient(to bottom, transparent, ${gl.color.outline} 45%)`,
          }}
        />
        <svg width={W} height={H} style={{ position: "absolute" }}>
          <Pen
            d={axis}
            prog={easeInOut(ramp(t, d.from, T.axis_draw_s))}
            color="white"
          />
          {d.ticks.map((k, i) =>
            t >= k.at ? (
              <Pen
                key={i}
                d={`M${k.x} ${d.y - T.tick_px} L${k.x} ${d.y + T.tick_px}`}
                prog={ramp(t, k.at, T.tick_draw_s)}
                color={k.color ?? (i === latest ? "marker" : "white")}
              />
            ) : null,
          )}
        </svg>
        {d.ticks.map((k, i) => {
          if (t < k.at) return null;
          const lab = k.label ? pick(k.label, lang, `${d.id} tick`) : null;
          const sub = k.sub ? pick(k.sub, lang, `${d.id} sub`) : null;
          return (
            <React.Fragment key={i}>
              {lab ? (
                <Hand
                  text={lab}
                  x={k.x}
                  y={d.y + T.label_dy}
                  w={texts[lab]}
                  size={N.label_size}
                  p={ramp(t, k.at + 0.05, N.label_write_s)}
                  tilt={0}
                />
              ) : null}
              {sub ? (
                <Hand
                  text={sub}
                  x={k.x}
                  y={d.y + T.sub_dy}
                  w={texts[`sub:${sub}`]}
                  size={T.sub_size}
                  p={ramp(t, k.at + 0.2, N.label_write_s)}
                  tilt={0}
                />
              ) : null}
            </React.Fragment>
          );
        })}
      </AbsoluteFill>
    );
  }
  if (d.kind === "rename") {
    // "construction → Build": the old word, a red arrow, the new word written after it.
    const a = pick(d.a, lang, d.id);
    const b = pick(d.b, lang, d.id);
    const gap = 150;
    const total = texts[a] + gap + texts[b];
    const ax = d.x - total / 2 + texts[a] / 2;
    const bx = d.x + total / 2 - texts[b] / 2;
    const s0 = ax + texts[a] / 2 + 28;
    const s1 = bx - texts[b] / 2 - 28;
    const pa = arrowPaths(
      { x: s0, y: d.y },
      { x: s1, y: d.y },
      N.arrow_head_px,
      0.06,
    );
    const pArrow = ramp(t, d.swap, N.arrow_draw_s * 2);
    return (
      <AbsoluteFill style={{ opacity: out }}>
        <Hand
          text={a}
          x={ax}
          y={d.y}
          w={texts[a]}
          size={D.text_size}
          p={ramp(t, d.from, N.label_write_s)}
          tilt={0}
        />
        <svg width={W} height={H} style={{ position: "absolute" }}>
          {t >= d.swap ? (
            <Pen d={pa.shaft} prog={clamp01(pArrow / 0.7)} color="marker" />
          ) : null}
          {t >= d.swap ? (
            <Pen
              d={pa.head}
              prog={clamp01((pArrow - 0.7) / 0.3)}
              color="marker"
            />
          ) : null}
        </svg>
        <Hand
          text={b}
          x={bx}
          y={d.y}
          w={texts[b]}
          size={D.text_size}
          p={ramp(t, d.swap + N.arrow_draw_s * 2, N.label_write_s)}
          tilt={0}
        />
      </AbsoluteFill>
    );
  }
  if (d.kind === "strike") {
    const s = pick(d.text, lang, d.id);
    const w = texts[s];
    // Through the lowercase middle (Caveat's x-height sits below the box centre: measured y+2..y+28 at 96 px), nearly
    // flat with a slight rise, scaled with the text size.
    const z = D.text_size / 96;
    const line = `M${d.x - w / 2 - 16} ${d.y + 17 * z} Q${d.x} ${d.y + 13 * z} ${d.x + w / 2 + 16} ${d.y + 12 * z}`;
    return (
      <AbsoluteFill style={{ opacity: out }}>
        <Hand
          text={s}
          x={d.x}
          y={d.y}
          w={w}
          size={D.text_size}
          p={ramp(t, d.from, N.label_write_s)}
          tilt={0}
        />
        <svg width={W} height={H} style={{ position: "absolute" }}>
          {t >= d.strike ? (
            <Pen
              d={line}
              prog={easeInOut(ramp(t, d.strike, D.strike_draw_s))}
              color="marker"
            />
          ) : null}
        </svg>
      </AbsoluteFill>
    );
  }
  if (d.kind === "badge") return <BadgeView t={t} d={d} lang={lang} out={out} />;
  if (d.kind === "cta") return <CtaView t={t} d={d} lang={lang} />;
  if (d.kind === "image") {
    const w = d.w ?? d.h;
    if (d.flat) {
      // A registered layer: fades in place, no rise, no shadow (its anchors stay on the plate's).
      return (
        <Img
          src={src(d.src)}
          style={{ position: "absolute", left: d.x - w / 2, top: d.y - d.h / 2, width: w, height: d.h, opacity: ramp(t, d.from, N.fade_s) * out }}
        />
      );
    }
    const rise = easeOut(ramp(t, d.from, gl.quote.photo_in_s));
    // drift: a slow linear slide over the layer's life; pop: scales in from 0.9 with the rise and shrinks to 0.85 as it
    // fades out (a quick pop out, not a dissolve in place)
    const life = Math.min(1, Math.max(0, (t - d.from) / Math.max(0.01, d.until - d.from)));
    const [dx, dy] = d.drift ? [d.drift[0] * life, d.drift[1] * life] : [0, 0];
    return (
      <Img
        src={src(d.src)}
        style={{
          position: "absolute",
          left: d.x - w / 2,
          top: d.y - d.h / 2,
          width: w,
          height: d.h,
          objectFit: "cover",
          ...(d.pixelated ? { imageRendering: "pixelated" as const } : {}),
          opacity: rise * out,
          translate: `${dx}px ${dy + (1 - rise) * gl.quote.photo_rise_px}px`,
          ...(d.pop ? { scale: String((0.9 + 0.1 * rise) * (0.85 + 0.15 * out)) } : {}),
          boxShadow: d.pop ? "none" : gl.quote.photo_shadow,
        }}
      />
    );
  }
  if (d.kind === "bars") return <BarsView t={t} d={d} lang={lang} texts={texts} out={out} />;
  if (d.kind === "counter") return <CounterView t={t} d={d} lang={lang} texts={texts} out={out} />;
  if (d.kind === "pulse") return <PulseView t={t} d={d} out={out} />;
  if (d.stagger_s) {
    const parts = subpaths(d.d);
    const prog = staggerProg(t, d.from, d.draw_s, d.stagger_s, parts.length);
    return (
      <AbsoluteFill style={{ opacity: out }}>
        <svg width={W} height={H} style={{ position: "absolute" }}>
          {parts.map((q, i) => (prog[i] > 0 ? <Pen key={i} d={q} prog={prog[i]} color={d.color} /> : null))}
        </svg>
      </AbsoluteFill>
    );
  }
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <svg width={W} height={H} style={{ position: "absolute" }}>
        <Pen
          d={d.d}
          prog={easeInOut(ramp(t, d.from, d.draw_s))}
          color={d.color}
        />
      </svg>
    </AbsoluteFill>
  );
};

/** A hand-drawn box path (slight seeded wobble) from (x0, y0) to (x1, y1). */
const handBox = (x0: number, y0: number, x1: number, y1: number, seed: number): string => {
  const j = (i: number) => Math.sin(seed * 12.9898 + i * 78.233) * 1.6;
  return `M${x0 + j(1)} ${y0 + j(2)} L${x1 + j(3)} ${y0 + j(4)} L${x1 + j(5)} ${y1 + j(6)} L${x0 + j(7)} ${y1 + j(8)} Z`;
};

/** Horizontal bars growing from the left edge of the box, each from its key, its count ticking at the tip. */
const BarsView: React.FC<{ t: number; d: Extract<Diagram, { kind: "bars" }>; lang: Lang; texts: Layout["texts"]; out: number }> = ({ t, d, lang, texts, out }) => {
  const n = d.bars.length;
  const slot = d.h / n;
  const bh = Math.min(96, slot * 0.46);
  const size = Math.min(N.label_size, bh * 0.95);
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <svg width={W} height={H} style={{ position: "absolute" }}>
        <Pen d={`M${d.x} ${d.y - 10} L${d.x} ${d.y + d.h + 10}`} prog={easeInOut(ramp(t, d.from, 0.35))} color="white" />
        {d.bars.map((b, i) => {
          const g = growAt(t, b.at, d.grow_s);
          if (g <= 0) return null;
          const y0 = d.y + i * slot + slot - bh - 12;
          const x1 = d.x + Math.max(6, (d.w * b.value) / d.max) * g;
          const fill = b.color === "white" ? gl.color.marker_white : gl.color.marker;
          return (
            <g key={i}>
              <rect x={d.x} y={y0} width={x1 - d.x} height={bh} fill={fill} opacity={0.88} />
              <path d={handBox(d.x, y0, x1, y0 + bh, i + 1)} {...haloOf(strokeOf(b.color))} />
              <path d={handBox(d.x, y0, x1, y0 + bh, i + 1)} {...strokeOf(b.color)} />
            </g>
          );
        })}
      </svg>
      {d.bars.map((b, i) => {
        const g = growAt(t, b.at, d.grow_s);
        if (g <= 0) return null;
        const y0 = d.y + i * slot + slot - bh - 12;
        const x1 = d.x + Math.max(6, (d.w * b.value) / d.max) * g;
        const v = fmtNum(countAt(t, b.at, d.grow_s, b.value));
        const vw = texts[`n:${fmtNum(b.value)}`] ?? 0;
        const lab = b.label ? pick(b.label, lang, d.id) : null;
        return (
          <React.Fragment key={i}>
            <Hand text={v} x={x1 + 28 + vw / 2} y={y0 + bh / 2} w={vw} size={size} p={1} tilt={0} />
            {lab ? <Hand text={lab} x={d.x + 16 + (texts[`bar:${lab}`] ?? 0) / 2} y={y0 - size * 0.62} w={texts[`bar:${lab}`] ?? 0} size={size * 0.72} p={ramp(t, b.at, N.label_write_s)} tilt={0} /> : null}
          </React.Fragment>
        );
      })}
    </AbsoluteFill>
  );
};

/** A big handwritten number counting up to its value, a label under it. */
const CounterView: React.FC<{ t: number; d: Extract<Diagram, { kind: "counter" }>; lang: Lang; texts: Layout["texts"]; out: number }> = ({ t, d, lang, texts, out }) => {
  const size = d.size ?? gl.diagram.text_size * 1.4;
  const fin = fmtNum(d.value);
  const lab = d.label ? pick(d.label, lang, d.id) : null;
  const pop = easeOut(ramp(t, d.from, 0.25));
  return (
    <AbsoluteFill style={{ opacity: out * pop, color: d.color === "marker" ? gl.color.marker : undefined }}>
      <Hand text={fmtNum(countAt(t, d.from, d.count_s, d.value, d.start))} x={d.x} y={d.y} w={texts[`n:${fin}`] ?? 0} size={size} p={1} tilt={-2} />
      {lab ? <Hand text={lab} x={d.x} y={d.y + size * 0.85} w={texts[`cl:${lab}`] ?? 0} size={N.label_size} p={ramp(t, d.from + 0.2, N.label_write_s)} tilt={-2} /> : null}
    </AbsoluteFill>
  );
};

/** A marker dot with a ring pulsing out at each key. */
const PulseView: React.FC<{ t: number; d: Extract<Diagram, { kind: "pulse" }>; out: number }> = ({ t, d, out }) => {
  const c = d.color === "white" ? gl.color.marker_white : gl.color.marker;
  const ring = pulseAt(t, d.keys, d.period_s);
  const pop = easeOut(ramp(t, d.from, 0.2));
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <svg width={W} height={H} style={{ position: "absolute" }}>
        {ring ? <circle cx={d.x} cy={d.y} r={d.r * 1.6 * ring.scale} fill="none" stroke={c} strokeWidth={N.stroke_px} opacity={ring.alpha} /> : null}
        <circle cx={d.x} cy={d.y} r={d.r * pop} fill={c} stroke={gl.color.marker_halo} strokeWidth={4} />
      </svg>
    </AbsoluteFill>
  );
};

// A thumbs-up in a 100 x 100 box, drawn as one marker line: the cuff, then the fist and the raised thumb, then the knuckles.
const THUMB = [
  "M10 50 L27 50 L27 92 L10 92 Z",
  "M27 54 L39 52 L50 33 Q53 13 62 14 Q71 17 66 40 L86 40 Q97 42 92 53 Q98 59 91 65 Q96 72 89 77 Q93 84 84 89 L42 91 L27 88",
  "M90 53 L68 53 M90 65 L70 65 M88 77 L68 77",
];

/** The mid-roll badge: the thumb writes on (its strokes in turn), the pill pops with a small overshoot on its word. */
const BadgeView: React.FC<{ t: number; d: Extract<Diagram, { kind: "badge" }>; lang: Lang; out: number }> = ({ t, d, lang, out }) => {
  const [x0, y0, x1, y1] = d.box;
  const h = y1 - y0;
  const th = Math.min(h, 150);
  const k = th / 100;
  const tx = x0, ty = y0 + (h - th) / 2;
  const w = ramp(t, d.from, d.write_s);
  const seg = (i: number) => Math.max(0, Math.min(1, w * THUMB.length - i));
  const gap = 16;
  const px0 = x0 + th + gap, px1 = x1, ph = Math.min(84, h * 0.6), pcy = y0 + h / 2;
  const pu = ramp(t, d.pill, 0.28);
  // easeOutBack: 0 -> about 1.1 -> 1 over 0.28 s.
  const sc = pu <= 0 ? 0 : pu >= 1 ? 1 : 1 + 2.7 * Math.pow(pu - 1, 3) + 1.7 * Math.pow(pu - 1, 2);
  const r = ph / 2;
  const pill = `M${px0 + r} ${pcy - r} L${px1 - r} ${pcy - r} A${r} ${r} 0 0 1 ${px1 - r} ${pcy + r} L${px0 + r} ${pcy + r} A${r} ${r} 0 0 1 ${px0 + r} ${pcy - r} Z`;
  const hatch: string[] = [];
  for (let x = px0 - ph; x < px1; x += 9) hatch.push(`M${x} ${pcy + r} L${x + ph} ${pcy - r}`);
  const cx = (px0 + px1) / 2;
  const clipId = `badge-pill-${d.id}`;
  return (
    <AbsoluteFill style={{ opacity: out }}>
      <svg width={W} height={H} style={{ position: "absolute" }}>
        <g transform={`translate(${tx} ${ty}) scale(${k})`}>
          {THUMB.map((p, i) => {
            const s = strokeOf("white");
            const sw = s.strokeWidth / k;
            return seg(i) > 0 ? (
              <g key={i}>
                <path d={p} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - seg(i)} {...haloOf(s)} strokeWidth={haloOf(s).strokeWidth / k} />
                <path d={p} pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - seg(i)} {...s} strokeWidth={sw} />
              </g>
            ) : null;
          })}
        </g>
        {sc > 0 ? (
          <g transform={`translate(${cx} ${pcy}) scale(${sc}) translate(${-cx} ${-pcy})`}>
            <defs>
              <clipPath id={clipId}>
                <path d={pill} />
              </clipPath>
            </defs>
            <g clipPath={`url(#${clipId})`}>
              {hatch.map((p, i) => (
                <path key={i} d={p} stroke={gl.color.marker} strokeWidth={4} strokeOpacity={0.85} />
              ))}
            </g>
            <path d={pill} {...haloOf(strokeOf("marker"))} />
            <path d={pill} {...strokeOf("marker")} />
          </g>
        ) : null}
      </svg>
      {sc > 0 ? (
        <div
          style={{
            position: "absolute",
            left: px0,
            width: px1 - px0,
            top: pcy - ph / 2,
            height: ph,
            display: "flex",
            alignItems: "center",
            justifyContent: "center",
            color: gl.color.marker_white,
            ...handFont(Math.round(ph * 0.62)),
            textShadow: `0 0 6px ${gl.color.marker_halo}, 0 0 2px ${gl.color.marker_halo}`,
            transform: `scale(${sc})`,
            whiteSpace: "nowrap",
          }}
        >
          {pick(d.text, lang, d.id)}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

// The ask's icons (vector, drawn here): a thumbs-up in a 40 x 40 box, a bell in 40 x 40, a check, the cursor arrow.
const ICON_THUMB = "M4 18 H11 V36 H4 Z M14 18 L21 5 C22.5 2.5 27 3.5 26.5 7 L25 15 H34 C36.5 15 38 17.2 37.4 19.5 L34.2 32 C33.7 33.8 32.2 35 30.4 35 H14 Z";
const ICON_BELL = "M20 4 C13 4 9.5 9.5 9.5 16 V24 L6 29 V31 H34 V29 L30.5 24 V16 C30.5 9.5 27 4 20 4 Z M16 33 C16.5 36 18 37.5 20 37.5 C22 37.5 23.5 36 24 33 Z";
const ICON_CHECK = "M3 15 L11 23 L27 6";
const CURSOR = "M0 0 L0 38 L10 29 L17 45 L24 42 L17 27 L30 27 Z";

const smooth = (u: number) => { const v = clamp01(u); return v * v * (3 - 2 * v); };
/** easeOutBack 0 → ~1.1 → 1 */
const back = (u: number) => (u <= 0 ? 0 : u >= 1 ? 1 : 1 + 2.7 * Math.pow(u - 1, 3) + 1.7 * Math.pow(u - 1, 2));
/** A button's scale round a click at tc: down to 0.9 just before, then a damped spring back. */
const press = (t: number, tc: number) => {
  if (t < tc - 0.06) return 1;
  if (t < tc + 0.04) return 1 - 0.1 * ((t - tc + 0.06) / 0.1);
  const v = t - tc - 0.04;
  return 1 - 0.1 * Math.exp(-v * 12) * Math.cos(v * 26);
};

/** The mid-roll ask: like + subscribe pills and a bell, clicked by a cursor on the words (style.json long_16x9.cta). */
const CtaView: React.FC<{ t: number; d: Extract<Diagram, { kind: "cta" }>; lang: Lang }> = ({ t, d, lang }) => {
  const C = gl.cta;
  const h = C.h, r = C.radius;
  const total = C.like_w + C.gap + C.sub_w + C.gap + C.bell_d;
  const x0 = d.cx - total / 2;
  const like = { x: x0, w: C.like_w };
  const sub = { x: x0 + C.like_w + C.gap, w: C.sub_w };
  const bellC = { x: sub.x + C.sub_w + C.gap + C.bell_d / 2, y: d.cy };
  const top = d.cy - h / 2;
  const pop = (i: number) => back(ramp(t, d.from + i * 0.07, C.pop_s));
  const k = ramp(t, d.out, d.until - d.out);
  const liked = t >= d.like, subbed = t >= d.sub + 0.06;
  const flip = smooth(ramp(t, d.sub + 0.06, 0.14));
  const font: React.CSSProperties = { fontFamily: css("caption"), fontWeight: 700 };
  const group = (i: number, cx: number, s: number, kids: React.ReactNode) => (
    <g transform={`translate(${cx} ${d.cy}) scale(${pop(i) * s}) translate(${-cx} ${-d.cy})`}>{kids}</g>
  );
  // the burst round the thumb on the like click
  const bu = ramp(t, d.like + 0.02, 0.45);
  const thumbX = like.x + 34, thumbY = top + h / 2 - 21;
  const rays = bu > 0 && bu < 1
    ? Array.from({ length: 8 }, (_, i) => {
      const a = (i / 8) * Math.PI * 2 - Math.PI / 2, r0 = 26 + 20 * bu, r1 = r0 + 12 * (1 - bu);
      const cx = thumbX + 20, cy = thumbY + 20;
      return <line key={i} x1={cx + Math.cos(a) * r0} y1={cy + Math.sin(a) * r0} x2={cx + Math.cos(a) * r1} y2={cy + Math.sin(a) * r1} stroke={C.spark} strokeWidth={5} strokeLinecap="round" opacity={1 - bu} />;
    })
    : null;
  // the bell's ring: a damped wiggle from `bell`
  const bv = t - d.bell;
  const swing = bv > 0 && bv < 1.4 ? 22 * Math.sin(bv * 30) * Math.exp(-bv * 3.2) : 0;
  const rang = t >= d.bell;
  // the cursor: in from the right, onto like, then subscribe, then away
  // the tip lands on the thumb and on the pill's right end, so the words stay readable under the arrow
  const likeP: [number, number] = [like.x + 58, d.cy + 8], subP: [number, number] = [sub.x + sub.w * 0.86, d.cy + 10];
  const startP: [number, number] = [d.cx + total / 2 + 140, d.cy - 70], endP: [number, number] = [sub.x + sub.w + 60, d.cy + 26];
  const t0 = Math.max(d.from + 0.35, d.like - 1.4), tA = d.like - 0.12, tB = d.like + 0.12, tC = d.sub - 0.08, tD = d.sub + 0.35, tE = d.sub + 0.85;
  const lerp = (a: [number, number], b: [number, number], u: number): [number, number] => [a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u];
  const cp = t < tA ? lerp(startP, likeP, smooth((t - t0) / (tA - t0))) : t < tB ? likeP : t < tC ? lerp(likeP, subP, smooth((t - tB) / (tC - tB))) : t < tD ? subP : lerp(subP, endP, smooth((t - tD) / (tE - tD)));
  const cAlpha = ramp(t, t0, 0.2) * (1 - ramp(t, tD + 0.1, tE - tD - 0.1));
  const cScale = Math.min(press(t, d.like), press(t, d.sub)) * 0.9 + 0.1;
  return (
    <AbsoluteFill style={{ opacity: 1 - k, translate: `0px ${30 * smooth(k)}px` }}>
      <svg width={W} height={H} style={{ position: "absolute", filter: C.shadow }}>
        {group(0, like.x + like.w / 2, press(t, d.like), (
          <>
            <rect x={like.x} y={top} width={like.w} height={h} rx={r} fill={C.glass} stroke={C.edge} strokeWidth={3} />
            <g transform={`translate(${thumbX} ${thumbY}) scale(1.05)`}>
              <path d={ICON_THUMB} fill={liked ? C.ink : "none"} stroke={C.ink} strokeWidth={3.4} strokeLinejoin="round" />
            </g>
            <text x={like.x + 90} y={d.cy + 2} fill={C.ink} fontSize={C.text_size} dominantBaseline="central" style={font}>{pick(d.text.like, lang, d.id)}</text>
            {rays}
          </>
        ))}
        {group(1, sub.x + sub.w / 2, press(t, d.sub), (
          <>
            <rect x={sub.x} y={top} width={sub.w} height={h} rx={r} fill={C.red} opacity={1 - flip} />
            <rect x={sub.x} y={top} width={sub.w} height={h} rx={r} fill={C.done} stroke={C.edge} strokeWidth={3} opacity={flip} />
            <text x={sub.x + sub.w / 2} y={d.cy + 2} fill={C.ink} fontSize={C.text_size} textAnchor="middle" dominantBaseline="central" letterSpacing={2} opacity={1 - flip} style={font}>{pick(d.text.sub, lang, d.id)}</text>
            {subbed ? (
              <g opacity={flip}>
                <g transform={`translate(${sub.x + 40} ${d.cy - 15})`}>
                  <path d={ICON_CHECK} fill="none" stroke={C.ink} strokeWidth={6} strokeLinecap="round" strokeLinejoin="round" pathLength={1} strokeDasharray="1 1" strokeDashoffset={1 - smooth(ramp(t, d.sub + 0.08, 0.2))} />
                </g>
                <text x={sub.x + sub.w / 2 + 20} y={d.cy + 2} fill={C.ink} fontSize={C.text_size} textAnchor="middle" dominantBaseline="central" letterSpacing={2} style={font}>{pick(d.text.done, lang, d.id)}</text>
              </g>
            ) : null}
          </>
        ))}
        {group(2, bellC.x, 1, (
          <>
            <circle cx={bellC.x} cy={bellC.y} r={C.bell_d / 2} fill={C.glass} stroke={C.edge} strokeWidth={3} />
            <g transform={`translate(${bellC.x} ${bellC.y - 18}) rotate(${swing}) translate(-20 -2)`}>
              <path d={ICON_BELL} fill={rang ? C.ink : "none"} stroke={C.ink} strokeWidth={3.2} strokeLinejoin="round" />
            </g>
            {bv > 0 && bv < 0.9
              ? [-1, 1].map((sd) => (
                <path key={sd} d={`M${bellC.x + sd * 30} ${bellC.y - 18} q${sd * 8} 12 0 24`} fill="none" stroke={C.ink} strokeWidth={3.5} strokeLinecap="round" opacity={1 - bv / 0.9} />
              ))
              : null}
          </>
        ))}
        {cAlpha > 0 ? (
          <g transform={`translate(${cp[0]} ${cp[1]}) scale(${cScale})`} opacity={cAlpha}>
            <path d={CURSOR} fill={C.cursor_fill} stroke={C.cursor_edge} strokeWidth={3} strokeLinejoin="round" />
          </g>
        ) : null}
      </svg>
    </AbsoluteFill>
  );
};

/** Does this quote card show the quoted words? Its own `words`, else the style's `quote.words` (long_16x9: false). */
const quoteHasWords = (q: QuoteCard): boolean => (q.words ?? (gl.quote as { words?: boolean }).words ?? true) !== false;

/** A quote card's vertical layout (layout px): the photo or waveform box, the words block, the name and the year. */
const quoteGeom = (l: Layout["quotes"][number]) => {
  const Q = gl.quote as typeof gl.quote & { year_size?: number; year_gap_px?: number };
  const q = l.q;
  const wave = q.waveform && typeof q.waveform === "object" ? q.waveform.env : null;
  const box = wave ? { w: Q.max_w * 0.7, h: Q.wave_h } : photoBox(q.photoSize, Q);
  const year = q.year !== undefined && q.year !== null && q.year !== "" ? String(q.year) : null;
  const yearSize = Q.year_size ?? Math.round(Q.name_size * 0.85);
  const yearH = year ? (Q.year_gap_px ?? 8) + yearSize * 1.1 : 0;
  if (!quoteHasWords(q)) {
    // No words: the waveform (or photo), the name and the year as one group centred on bare_center_y.
    const art = wave || q.photo ? box.h + Q.photo_gap_px : 0;
    const top = Math.round(Q.bare_center_y - (art + Q.name_size * 1.1 + yearH) / 2);
    const nameTop = top + art;
    return { wave, box, photo: art ? top : null, words: nameTop, wordsH: 0, nameTop, year, yearSize, yearTop: nameTop + Q.name_size * 1.1 + (Q.year_gap_px ?? 8), bottom: nameTop + Q.name_size * 1.1 + yearH };
  }
  const wordsH = l.lines * l.size * Q.line_height;
  const tops = !(wave || q.photo)
    ? { photo: null, words: Math.round(Q.bare_center_y - (wordsH + Q.name_gap_px + Q.name_size * 1.1) / 2) }
    : quoteTops(box.h, Q);
  const nameTop = tops.words + wordsH + Q.name_gap_px;
  return { wave, box, photo: tops.photo, words: tops.words, wordsH, nameTop, year, yearSize, yearTop: nameTop + Q.name_size * 1.1 + (Q.year_gap_px ?? 8), bottom: nameTop + Q.name_size * 1.1 + yearH };
};

/** The bottom of a quote card's name (and year) line (layout px): a note whose label lies wholly below it stays on during the quote. */
const quoteBottom = (l: Layout["quotes"][number]): number => quoteGeom(l).bottom;

const QuoteView: React.FC<{
  t: number;
  f: number;
  l: Layout["quotes"][number];
}> = ({ t, f, l }) => {
  const Q = gl.quote;
  const q = l.q;
  const op = Math.min(ramp(t, q.from, Q.fade_s), 1 - ramp(t, q.to, Q.fade_s));
  if (op <= 0) return null;
  const G = quoteGeom(l);
  const { wave, box, wordsH, nameTop } = G;
  const tops = { photo: G.photo, words: G.words };
  const write = ramp(t, q.from + 0.1, N.label_write_s);
  const rise = easeOut(ramp(t, q.from, Q.photo_in_s));
  const ws = strokeOf("white");
  return (
    <AbsoluteFill style={{ opacity: op }}>
      <AbsoluteFill
        style={{ backgroundColor: gl.color.outline, opacity: Q.dim_bg }}
      />
      {wave && tops.photo !== null ? (
        <svg
          width={box.w + 40}
          height={box.h + 40}
          style={{
            position: "absolute",
            left: Q.center_x - box.w / 2 - 20,
            top: tops.photo - 20,
            opacity: rise,
          }}
        >
          {(() => {
            const pts = waveLine(
              wave,
              Math.floor(f - q.from * gl.canvas.fps),
              box.w,
              box.h,
              Q,
            );
            const d = pts
              .map(
                (pt, i) =>
                  `${i ? "L" : "M"}${(pt.x + 20).toFixed(1)} ${(pt.y + 20).toFixed(1)}`,
              )
              .join(" ");
            return (
              <>
                <path d={d} {...haloOf(ws)} />
                <path d={d} {...ws} />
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
            left: Q.center_x - box.w / 2,
            top: tops.photo,
            width: box.w,
            height: box.h,
            objectFit: "cover",
            ...(q.photoPixelated
              ? { imageRendering: "pixelated" as const }
              : {}),
            opacity: rise,
            translate: `0px ${(1 - rise) * Q.photo_rise_px}px`,
            boxShadow: Q.photo_shadow,
          }}
        />
      ) : null}
      {l.pages.map((pg, i) => {
        const po = pageOpacity(pg, t, gl.caption.fade_s);
        if (po <= 0) return null;
        const h = pg.lines.length * pg.size * Q.line_height;
        return (
          <AbsoluteFill key={i} style={{ opacity: po }}>
            <BlockLines
              words={l.words}
              block={pg}
              lh={Q.line_height}
              cx={Q.center_x}
              top={tops.words + (wordsH - h) / 2}
              width={Q.max_w + 80}
              wordStyle={(wi) => ({
                opacity: wordOpacity(
                  pg.times[wi],
                  t,
                  gl.caption.dim_opacity,
                  gl.caption.word_ramp_s,
                ),
              })}
            />
          </AbsoluteFill>
        );
      })}
      <div
        style={{
          position: "absolute",
          left: Q.center_x - l.nameW / 2 - 24,
          top: nameTop,
          padding: "0 24px",
          ...handFont(Q.name_size),
          clipPath: `inset(0 ${(1 - write) * 100}% 0 0)`,
        }}
      >
        {l.name}
      </div>
      {G.year ? (
        <div
          style={{
            position: "absolute",
            left: Q.center_x - 400,
            width: 800,
            textAlign: "center",
            top: G.yearTop,
            ...handFont(G.yearSize),
            opacity: ramp(t, q.from + 0.25, N.label_write_s),
          }}
        >
          {G.year}
        </div>
      ) : null}
    </AbsoluteFill>
  );
};

const Captions: React.FC<{ t: number; l: Layout }> = ({ t, l }) => {
  const C = gl.caption;
  return (
    <>
      {l.pages.map((pg, n) => {
        if (t < pg.start - 0.05 || t > pg.end + 0.05) return null;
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
              wordStyle={(i) => ({
                opacity: wordOpacity(
                  pg.times[i],
                  t,
                  C.dim_opacity,
                  C.word_ramp_s,
                ),
              })}
            />
          </AbsoluteFill>
        );
      })}
    </>
  );
};

/** Label rules over the checked range (a section checks only its own frames): no label across a cut
 * (again here, since a loose props build only warns about it) and no overlapping label boxes. */
const checkLayout = (p: GameLongProps, layout: Layout): string[] => {
  const fps = gl.canvas.fps;
  const r = p.checkRange;
  const cues = r
    ? p.cues.filter(
        (c) =>
          Math.ceil((c.until + N.fade_s) * fps) >= r[0] &&
          Math.floor(c.at * fps) <= r[1],
      )
    : p.cues;
  if (!cues.length) return [];
  const cuts = p.cuts ?? [...new Set(p.shots.slice(1).map((s) => s.from_f / fps))];
  const cutProblems = checkCues(cues, cuts, N.fade_s);
  if (cutProblems.length) return cutProblems;
  const boxAt = (c: Cue, f: number) => {
    const lb = layout.labels[c.id];
    if (!lb) return null;
    const a = anchorAt(p.anchors[c.anchor], c.anchor, f);
    return labelBox(
      a,
      c.label_dx ?? 0,
      c.label_dy ?? 0,
      lb.w,
      lb.h,
      N.label_tilt_deg,
      SAFE_X,
      SAFE_Y,
    ).box;
  };
  // Labels keep out of the corner tags and the diagrams' words (timeline ticks, strike).
  const lang = p.lang;
  const keep = [...(p.keepOut ?? [])];
  for (const g of p.tags ?? [])
    keep.push({ what: `corner tag ${g.id}`, from_f: Math.floor(g.from * fps), to_f: Math.ceil((g.until + gl.corner_tag.fade_s) * fps), box: tagBox(g, lang, layout.texts) });
  // ... and the honesty icons (the frame's, or the inset's while it is up).
  for (const sh of p.shots) {
    const spans: [number, number][] = sh.inset ? [[sh.from_f, sh.inset.from_f - 1], [sh.inset.from_f, sh.inset.to_f - 1], [sh.inset.to_f, sh.to_f - 1]] : [[sh.from_f, sh.to_f - 1]];
    for (const [a, b] of spans) {
      const box = b >= a ? markBox(sh, a) : null;
      if (box) keep.push({ what: `${sh.id} icon`, from_f: a, to_f: b, box });
    }
    // ... and the inset window itself (its edge included): a label never sits on the A/B clip.
    if (sh.inset) {
      const [cx, cy, w, h] = sh.inset.box;
      const e = gl.inset.border_px + 8;
      keep.push({ what: `${sh.id} inset`, from_f: sh.inset.from_f, to_f: sh.inset.to_f - 1, box: [cx - w / 2 - e, cy - h / 2 - e, cx + w / 2 + e, cy + h / 2 + e] });
    }
  }
  const T = gl.timeline;
  const D = gl.diagram;
  for (const d of p.diagrams) {
    const life = { from_f: Math.floor(d.from * fps), to_f: Math.ceil((d.until + N.fade_s) * fps) };
    const word = (s: string, x: number, y: number, size: number, from: number) => {
      const w = layout.texts[s] ?? 0;
      keep.push({ what: `${d.id} "${s.replace(/^sub:/, "")}"`, ...life, from_f: Math.floor(from * fps), box: [x - w / 2, y - size * 0.5, x + w / 2, y + size * 0.5] });
    };
    if (d.kind === "timeline")
      for (const k of d.ticks) {
        if (k.label) word(pick(k.label, lang, d.id), k.x, d.y + T.label_dy, N.label_size, k.at);
        if (k.sub) word(`sub:${pick(k.sub, lang, d.id)}`, k.x, d.y + T.sub_dy, T.sub_size, k.at);
      }
    if (d.kind === "strike") word(pick(d.text, lang, d.id), d.x, d.y, D.text_size, d.from);
  }
  return checkLabelBoxes(cues, fps, N.fade_s, boxAt, keep);
};

/** Diagram words against diagram lines (checker N10: an arc through a tick label), over the checked range. */
const checkDiagrams = (p: GameLongProps, layout: Layout): string[] => {
  const fps = gl.canvas.fps;
  const r = p.checkRange;
  const ds = p.diagrams.filter((d) => !r || (Math.ceil((d.until + N.fade_s) * fps) >= r[0] && Math.floor(d.from * fps) <= r[1]));
  const out: string[] = [];
  const T = gl.timeline;
  for (const a of ds) {
    if (a.kind !== "path") continue;
    const n = (a.d.match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number);
    const pts: [number, number][] = [];
    for (let i = 1; i < n.length; i += 2) pts.push([n[i - 1], n[i]]);
    for (const b of ds) {
      if (b.kind !== "timeline" || b.until < a.from || a.until < b.from) continue;
      for (const k of b.ticks) {
        if (!k.label || k.at > a.until) continue;
        const s = pick(k.label, p.lang, b.id);
        const w = layout.texts[s] ?? 0;
        const box = { x0: k.x - w / 2, x1: k.x + w / 2, y0: b.y + T.label_dy - N.label_size * 0.45, y1: b.y + T.label_dy + N.label_size * 0.45 };
        for (let i = 1; i < pts.length; i++) {
          const [x0, y0] = pts[i - 1];
          const [x1, y1] = pts[i];
          const steps = Math.max(1, Math.ceil(Math.hypot(x1 - x0, y1 - y0) / 10));
          let hit = false;
          for (let j = 0; j <= steps && !hit; j++) {
            const x = x0 + ((x1 - x0) * j) / steps;
            const y = y0 + ((y1 - y0) * j) / steps;
            hit = x > box.x0 && x < box.x1 && y > box.y0 && y < box.y1;
          }
          if (hit) {
            out.push(`diagram ${a.id} runs through the tick label "${s}" of ${b.id}`);
            break;
          }
        }
      }
    }
  }
  return out;
};

export const GameLong: React.FC<GameLongProps> = (p) => {
  const frame = useCurrentFrame();
  const { fps } = useVideoConfig();
  const [handle] = useState(() => delayRender("gamelong fonts"));
  const [ready, setReady] = useState(false);
  useEffect(() => {
    loadGsFonts()
      .then(() => {
        setReady(true);
        continueRender(handle);
      })
      .catch((e) => cancelRender(e));
  }, [handle]);
  const layout = useMemo(
    () =>
      ready
        ? buildLayout(p, measureWith("caption"), measureWith("hand"))
        : null,
    [ready, p],
  );
  useMemo(() => {
    if (!layout) return;
    const problems = [...checkLayout(p, layout), ...checkDiagrams(p, layout)];
    if (problems.length)
      throw new Error(`gamelong label rules: ${problems.join(" || ")}`);
  }, [layout, p]);
  const t = frame / fps;
  // A quote card covers the frame's middle: the diagrams and notes under it fade out with its fade-in.
  const Qf = gl.quote.fade_s;
  // A part card does the same (it writes over the middle of the frame).
  const Kf = gl.card.fade_s;
  const quoteK = p.quotes.reduce((m, q) => Math.max(m, Math.min(ramp(t, q.from, Qf), 1 - ramp(t, q.to, Qf))), 0);
  const partK = (p.cards ?? []).reduce((m, c) => Math.max(m, Math.min(ramp(t, c.from, Kf), 1 - ramp(t, c.until - Kf, Kf))), 0);
  const card = Math.max(quoteK, partK);
  // Notes whose label box lies wholly below every quote card on screen (a list in the lower strip under the quote)
  // stay on through the quote, drawn above its dim; a part card still fades them.
  const qBottom = layout && quoteK > 0
    ? Math.max(...layout.quotes.filter((l) => t >= l.q.from - Qf && t <= l.q.to + Qf).map(quoteBottom), -1)
    : -1;
  const belowQuote = (c: GameLongProps["cues"][number]): boolean => {
    if (qBottom < 0 || !layout) return false;
    const lb = layout.labels[c.id];
    if (!lb) return false;
    const a = anchorAt(p.anchors[c.anchor], c.anchor, frame);
    const b = labelBox(a, c.label_dx ?? 0, c.label_dy ?? 0, lb.w, lb.h, N.label_tilt_deg, SAFE_X, SAFE_Y).box;
    return b.y0 > qBottom + 8 && a.y > qBottom + 8;
  };
  const noteOf = (c: GameLongProps["cues"][number]) =>
    t >= c.at - 0.1 && t <= c.until + 1 ? <Note key={c.id} t={t} f={frame} cue={c} p={p} label={layout!.labels[c.id]} /> : null;
  const near = (a: number, b: number) => frame >= a - fps && frame < b;
  return (
    <AbsoluteFill style={{ backgroundColor: gl.color.outline }}>
      {p.shots.map((sh) =>
        sh.plate && near(sh.from_f, sh.to_f) ? (
          <Sequence
            key={sh.id}
            name={sh.id}
            from={sh.from_f}
            durationInFrames={sh.to_f - sh.from_f}
            premountFor={fps}
          >
            <Plate sh={sh} />
          </Sequence>
        ) : null,
      )}
      {layout ? (
        <AbsoluteFill>
          <AbsoluteFill style={{ opacity: 1 - card }}>
            {p.diagrams.map((d) => {
              if (!(t >= d.from - 0.1 && t <= d.until + 1)) return null;
              const ridden = (d.kind === "image" || d.kind === "pulse") && d.anchor ? anchorAt(p.anchors[d.anchor], d.anchor, frame) : null;
              const dv = ridden && (d.kind === "image" || d.kind === "pulse") ? { ...d, x: ridden.x + d.x, y: ridden.y + d.y } : d;
              const view = <DiagramView key={d.id} t={t} d={dv} lang={p.lang} texts={layout.texts} />;
              // On a shot with a camera move the diagram rides it (registered to the plate), unless it is fixed.
              const cam = diagramCam(p.shots, d, frame);
              return cam ? <AbsoluteFill key={d.id} style={camCss(cam, W, H)}>{view}</AbsoluteFill> : view;
            })}
            {p.cues.filter((c) => !belowQuote(c)).map(noteOf)}
          </AbsoluteFill>
          {layout.quotes.map((l) =>
            t >= l.q.from - 0.1 && t <= l.q.to + 1 ? (
              <QuoteView key={l.q.line} t={t} f={frame} l={l} />
            ) : null,
          )}
          {qBottom >= 0 ? (
            <AbsoluteFill style={{ opacity: 1 - partK }}>{p.cues.filter(belowQuote).map(noteOf)}</AbsoluteFill>
          ) : null}
          {(p.cards ?? []).map((c) =>
            t >= c.from - 0.1 && t <= c.until + 0.1 ? <CardView key={c.id} t={t} c={c} p={p} texts={layout.texts} /> : null,
          )}
          {(p.tags ?? []).map((g) =>
            t >= g.from - 0.1 && t <= g.until + 1 ? <TagView key={g.id} t={t} g={g} lang={p.lang} texts={layout.texts} /> : null,
          )}
          {p.showCaptions !== false ? <Captions t={t} l={layout} /> : null}
        </AbsoluteFill>
      ) : null}
      {(() => {
        const sh = p.shots.find((s) => frame >= s.from_f && frame < s.to_f);
        if (!sh?.mark || (sh.inset && frame >= sh.inset.from_f && frame < sh.inset.to_f)) return null;
        return <MarkIcon kind={sh.mark} cx={gl.mark.cx} cy={gl.mark.cy} op={1 - card} />;
      })()}
      {p.flashes.map((fl) => {
        const a = Math.round(fl.at * fps);
        const b = Math.max(a + 1, Math.round(fl.until * fps));
        const op = frame < a ? 0 : frame < b ? 1 : 1 - (frame - b + 1) / 3;
        return op > 0 ? (
          <AbsoluteFill
            key={fl.id}
            style={{
              backgroundColor:
                fl.color === "white" ? gl.color.marker_white : gl.color.marker,
              opacity: op,
            }}
          />
        ) : null;
      })}
      <AbsoluteFill
        style={{
          backgroundColor: gl.color.outline,
          opacity: blackAt(
            frame,
            p.dips,
            gl.chapter.dip_s * fps,
            p.blackFrom_f,
          ),
        }}
      />
      {p.audio ? <Audio src={src(p.audio)} /> : null}
    </AbsoluteFill>
  );
};

export const calculateGameLongMetadata: CalculateMetadataFunction<
  GameLongProps
> = ({ props }) => ({
  durationInFrames: props.durationInFrames,
  fps: gl.canvas.fps,
  width: W,
  height: H,
});

export type { Vo };
