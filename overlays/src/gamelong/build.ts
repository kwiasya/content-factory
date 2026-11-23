// Build GameLong props from the chapter files (cues/chNN-<lang>.json, gamelong-chapter/1), the voice-over
// clock (vo json) and the per-shot plates and anchors. Every word key is resolved here; the composition
// only sees seconds and frames. Pure (node --test): the caller (gamelong.mjs props) reads the files and
// passes what it found through the callbacks.

import type { AnchorRow } from "../gameshort/anchors.ts";
import { checkCues } from "../gameshort/cues.ts";
import { cueFrames, keepOutFrom, mergeSwaps, withCaptionTimes } from "../gameshort/props.ts";
import type { Anchor, Cue, KeepOut, Lang, QuoteCard, Vo } from "../gameshort/types.ts";
import { moveAt, onScreen, plateFrameAt } from "./geom.ts";
import { staticSpans } from "./lint.ts";
import { indexVo, resolveKey, type VoIndex } from "./keys.ts";
import type { Card, CardMap, Chapter, ChapterFile, Diagram, GameLongProps, Inset, Key, Part, PlateRef, Shot, SrcShot, Tag } from "./types.ts";

export type PlateInfo = { src: string; kind: "video" | "image"; frames: number | null };

export type BuildLongInput = {
  lang: Lang;
  fps: number;
  /** The clock: estimated (vo-est) or measured (vo-en-draft / final). */
  vo: Vo;
  clock: string;
  provisional: boolean;
  /** Caption-only word times (same lines and words as `vo`). */
  captions?: Vo;
  chapters: ChapterFile[];
  /** The public path, kind and frame count of a shot's plate (null: no plate, drawn on black). */
  plate: (shot: SrcShot) => PlateInfo | null;
  /** The shot's per-plate-frame anchor rows (`<id>.anchors.jsonl`), or null when it has none. */
  anchorRows: (shot: SrcShot) => AnchorRow[] | null;
  /** The quoted line's loudness per frame from `from` to `to` (s) for a waveform card. */
  wave?: (line: string, from: number, to: number) => number[];
  tokens: {
    noteFade: number;
    quotePadBefore: number;
    quotePadAfter: number;
    rateTolerance: number;
    tailBlack: number;
    timelineX: [number, number];
    timelineY: number;
    /** Named screen points every shot has (layout px), e.g. CENTER, CENTER_B; a plate's own point of that name wins. */
    screenAnchors?: Record<string, [number, number]>;
    /** The quote card's fade (s): a card whose fade-out would end up to `cutSnap` s past a cut ends before the cut. */
    quoteFade?: number;
    /** Under a part card the previous shot's plate plays at this × its rate (default 0.25). */
    cardSlow?: number;
    /** Longest part card (s, default 2). */
    cardMax?: number;
    /** The mid-roll ask's place and timing (style.json long_16x9.cta). */
    cta?: { cx: number; cy: number; pop_s: number; out_s: number };
    /** Nothing drawn by GameLong below this y (the caption band starts under it; default 870). */
    bandTop?: number;
    /** A timeline's sub-label offset and size: [sub_dy, sub_size] (to keep the strip above `bandTop`). */
    timelineSub?: [number, number];
    /** A run of plain black (no plate, no diagram, note, quote or card) longer than this (s) is reported (default 1). */
    blackMax?: number;
    /** Dip length (s), for the black report. */
    dipS?: number;
    /** The static lint's longest span with no change (s, default 3.5). */
    staticMax?: number;
  };
  /** The small trick map the cards draw, with its pins (null: cards without the map, with a warning). */
  cardMap?: CardMap | null;
  /** false: the composition draws no captions (props.showCaptions); default true. */
  showCaptions?: boolean;
  /** false: no REAL/RENDER corner icons (props.showMarks; every mark null); default true. */
  showMarks?: boolean;
  /** Plate length outside the tolerance: throw (default) or only warn (a provisional render). */
  strictPlates?: boolean;
};

const chapterOf = (lineId: string): number => {
  const m = /^c(\d+)\./.exec(lineId);
  if (!m) throw new Error(`gamelong: line id ${lineId} does not start with c<NN>.`);
  return Number(m[1]);
};

const lineSpan = (vo: Vo, n: number): { s: number; e: number } | null => {
  const ls = vo.lines.filter((l) => chapterOf(l.id) === n && l.words.length);
  if (!ls.length) return null;
  return { s: Math.min(...ls.flatMap((l) => l.words.map((w) => w.s))), e: Math.max(...ls.flatMap((l) => l.words.map((w) => w.e))) };
};

/** A stand-in loudness per frame from word times (no audio yet): words loud with a seeded wobble, gaps quiet. */
export const wordEnvelope = (line: { words: { s: number; e: number }[] }, from: number, to: number, fps: number): number[] => {
  const n = Math.max(0, Math.round((to - from) * fps));
  return Array.from({ length: n }, (_, i) => {
    const t = from + i / fps;
    const on = line.words.some((w) => t >= w.s && t < w.e);
    const wob = 0.55 + 0.45 * Math.abs(Math.sin(i * 1.7) * Math.cos(i * 0.61));
    return on ? Math.round(wob * 1000) / 1000 : 0.04;
  });
};

export type BuildResult = { props: GameLongProps; warnings: string[] };

/** The lowest y a diagram draws on (layout px): path points, an image's bottom edge, a timeline's axis or subs. */
export const diagramBottom = (d: Diagram, timelineSub?: [number, number]): number => {
  if (d.kind === "path") {
    const nums = (d.d.match(/-?\d+(?:\.\d+)?/g) ?? []).map(Number);
    let m = -Infinity;
    for (let i = 1; i < nums.length; i += 2) m = Math.max(m, nums[i]);
    return m;
  }
  if (d.kind === "image") return d.bottom ?? d.y + d.h / 2;
  if (d.kind === "badge") return d.box[3];
  if (d.kind === "cta") return d.cy + 48;
  if (d.kind === "bars") return d.y + d.h;
  if (d.kind === "counter") return d.y + (d.size ?? 134) * (d.label ? 1.3 : 0.55);
  if (d.kind === "pulse") return d.y + d.r * 3;
  if (d.kind === "timeline") return d.ticks.some((t) => t.sub) && timelineSub ? d.y + timelineSub[0] + timelineSub[1] * 0.55 : d.y + 30;
  return d.y + 50;
};

export const buildLongProps = (x: BuildLongInput): BuildResult => {
  const warnings: string[] = [];
  const fps = x.fps;
  const ix: VoIndex = indexVo(x.vo);
  const F = (s: number): number => Math.round(s * fps);
  const at = (k: Key, where: string): number => {
    try {
      return resolveKey(k, ix);
    } catch (e) {
      throw new Error(`${where}: ${(e as Error).message}`);
    }
  };

  // Chapters come from the VO's line ids (c<NN>.*), in the order they are spoken (not by number: v3 plays
  // 12 before 7); a chapter without a file is black with captions.
  const spanOf = new Map([...new Set(x.vo.lines.map((l) => chapterOf(l.id)))].map((n) => [n, lineSpan(x.vo, n)!]));
  const nums = [...spanOf.keys()].sort((a, b) => spanOf.get(a)!.s - spanOf.get(b)!.s);
  const files = new Map(x.chapters.map((c) => [c.chapter, c]));
  for (const c of x.chapters) if (!nums.includes(c.chapter)) throw new Error(`gamelong: chapter file ${c.chapter} has no lines in the voice-over`);
  const spans = nums.map((n) => spanOf.get(n)!);
  // Each boundary is a dip to black (a key, or the middle of the gap by default) or, with `dip: null`, a plain
  // cut on the file's first shot (merged parts, and parts that open on a card over the last frame).
  const dips: number[] = [];
  const bounds: number[] = [];
  for (let i = 1; i < nums.length; i++) {
    const fi = files.get(nums[i]);
    if (fi && fi.dip === null) {
      const first = fi.shots?.[0];
      if (!first) throw new Error(`gamelong: chapter ${nums[i]} has no dip and no shot to cut to`);
      bounds.push(F(at(first.from, `chapter ${nums[i]} shot ${first.id} from (the cut into the chapter)`)));
    } else {
      const d = fi?.dip ? F(at(fi.dip, `chapter ${nums[i]} dip`)) : F((spans[i - 1].e + spans[i].s) / 2);
      dips.push(d);
      bounds.push(d);
    }
    if (bounds.length > 1 && !(bounds[bounds.length - 1] > bounds[bounds.length - 2])) throw new Error(`gamelong: chapter ${nums[i]} starts (frame ${bounds[bounds.length - 1]}) before chapter ${nums[i - 1]}`);
  }
  const lastFile = files.get(nums[nums.length - 1]);
  const endS = lastFile?.end !== undefined
    ? at(lastFile.end, `chapter ${nums[nums.length - 1]} end`)
    : spans[spans.length - 1].e + 1.0;
  const blackFrom = F(endS);
  const duration = blackFrom + F(x.tokens.tailBlack);
  const chapters: Chapter[] = nums.map((n, i) => ({ n, from_f: i === 0 ? 0 : bounds[i - 1], to_f: i === nums.length - 1 ? blackFrom : bounds[i] }));

  const shots: Shot[] = [];
  const srcShots = new Map<string, SrcShot>();
  for (const ch of chapters) {
    const file = files.get(ch.n);
    const list = file?.shots?.length ? file.shots : [{ id: `c${String(ch.n).padStart(2, "0")}-black`, from: "", plate: null } as SrcShot];
    const starts = list.map((s, i) => (i === 0 ? ch.from_f : F(at(s.from, `chapter ${ch.n} shot ${s.id} from`))));
    list.forEach((s, i) => {
      if (srcShots.has(s.id)) throw new Error(`gamelong: shot id ${s.id} is used twice`);
      srcShots.set(s.id, s);
      const from_f = starts[i];
      const to_f = i + 1 < list.length ? starts[i + 1] : ch.to_f;
      if (!(to_f > from_f)) throw new Error(`gamelong: shot ${s.id} (chapter ${ch.n}) has frames ${from_f}–${to_f}: shots must be in time order inside their chapter`);
      if (from_f < ch.from_f || to_f > ch.to_f) throw new Error(`gamelong: shot ${s.id} runs outside chapter ${ch.n} (${ch.from_f}–${ch.to_f})`);
      const info = s.plate ? x.plate(s) : null;
      if (s.plate && !info) warnings.push(`shot ${s.id}: plate ${s.plate} not there yet (drawn on black)`);
      let plate: PlateRef | null = null;
      if (info) {
        let rate: number | null = null;
        if (info.kind === "video") {
          const n = info.frames ?? 0;
          const len = to_f - from_f;
          if (s.fit === "trim") {
            if (n < len) {
              const msg = `shot ${s.id}: plate has ${n} frames, the shot ${len} (fit trim needs at least as many)`;
              if (x.strictPlates !== false) throw new Error(`gamelong: ${msg}`);
              warnings.push(msg);
            }
            rate = 1;
          } else {
            rate = n / len;
            if (Math.abs(rate - 1) > x.tokens.rateTolerance) {
              const msg = `shot ${s.id}: plate has ${n} frames, the shot ${len} (rate ${rate.toFixed(3)} outside ±${x.tokens.rateTolerance}; re-render the plate)`;
              if (x.strictPlates !== false) throw new Error(`gamelong: ${msg}`);
              warnings.push(msg);
            }
          }
        }
        plate = { src: info.src, kind: info.kind, frames: info.frames, rate };
      }
      let move: Shot["move"] = null;
      if (s.move?.length) {
        let cur = { x: 960, y: 540, zoom: 1 };
        move = s.move.map((k, j) => {
          cur = { x: k.x ?? cur.x, y: k.y ?? cur.y, zoom: k.zoom ?? cur.zoom };
          return [F(at(k.at, `shot ${s.id} move ${j}`)), cur.x, cur.y, cur.zoom];
        });
        move.sort((a, b) => a[0] - b[0]);
      }
      let inset: Inset | null = null;
      if (s.inset) {
        const k = s.inset;
        const a = k.from === undefined ? from_f : F(at(k.from, `shot ${s.id} inset from`));
        const b = k.until === undefined ? to_f : F(at(k.until, `shot ${s.id} inset until`));
        if (!(a >= from_f && b <= to_f && b > a)) throw new Error(`gamelong: shot ${s.id} inset frames ${a}–${b} lie outside the shot ${from_f}–${to_f}`);
        inset = { src: k.src, box: [k.box[0], k.box[1], k.box[2], Math.round((k.box[2] * 9) / 16)], from_f: a, to_f: b, in_f: Math.round((k.in_s ?? 0) * fps), frames: null, push: k.push ?? 1.06, mark: k.mark ?? "real" };
      }
      if (inset && x.showMarks === false) inset.mark = null;
      let dimRamp: Shot["dimRamp"] = null;
      if (s.dim_ramp) {
        const r = s.dim_ramp, a = F(at(r.at, `shot ${s.id} dim_ramp`)), b = a + Math.max(1, Math.round((r.over_s ?? 1) * fps));
        if (!(a >= from_f && a < to_f)) throw new Error(`gamelong: shot ${s.id} dim_ramp starts at frame ${a}, outside the shot ${from_f}–${to_f}`);
        if (!(r.to >= 0 && r.to <= 1)) throw new Error(`gamelong: shot ${s.id} dim_ramp to ${r.to} is outside 0..1`);
        dimRamp = { from_f: a, to_f: b, to: r.to };
      }
      shots.push({ id: s.id, chapter: ch.n, from_f, to_f, plate, dim: s.dim ?? 0, dimRamp, move, slow: null, mark: x.showMarks === false ? null : (s.mark ?? null), inset });
    });
  }
  const shotOf = (f: number) => shots.find((s) => f >= s.from_f && f < s.to_f);

  // Part cards: over the shot before the part (its plate slowed from the card's start), and corner tags.
  const cards: Card[] = [];
  const tags: Tag[] = [];
  for (const ch of x.chapters) {
    if (ch.card) {
      const w = `chapter ${ch.chapter} card`;
      const from = at(ch.card.from, `${w} from`);
      const until = at(ch.card.until, `${w} until`);
      if (!(until > from)) throw new Error(`${w}: ends before it starts`);
      if (until - from > (x.tokens.cardMax ?? 2) + 1e-6) throw new Error(`${w}: ${(until - from).toFixed(2)} s, longer than ${x.tokens.cardMax ?? 2} s`);
      const sh = shotOf(F(from));
      if (!sh) throw new Error(`${w}: no shot under it at ${from} s`);
      if (sh.chapter === ch.chapter) warnings.push(`${w}: lies over its own chapter's shot ${sh.id}, not the previous part's last shot`);
      if (Math.abs(sh.to_f - F(until)) > 1) warnings.push(`${w}: ends on frame ${F(until)}, but ${sh.id} cuts on ${sh.to_f}`);
      if (!sh.plate) warnings.push(`${w}: ${sh.id} has no plate (the card is drawn on black)`);
      sh.slow = { from_f: F(from), k: x.tokens.cardSlow ?? 0.25 };
      // A card over the trick map itself (the shot's anchors carry the card's pin) needs no small map: the plate's own pin is lit.
      const src = srcShots.get(sh.id);
      const own = ch.card.pin && src ? (src.anchors?.[ch.card.pin] ?? x.anchorRows(src)?.[0]?.points?.[ch.card.pin] ?? null) : null;
      const pt = own as { x?: number; y?: number } | null;
      // On a plate under a camera move the pin is where the camera has put it when the card starts (end the move there).
      const pinAt = pt && typeof pt.x === "number" && typeof pt.y === "number"
        ? (sh.move ? onScreen({ x: pt.x, y: pt.y }, moveAt(sh.move, F(from))) : { x: pt.x, y: pt.y })
        : null;
      cards.push({ id: `card-${ch.chapter}`, chapter: ch.chapter, text: ch.card.text, title: ch.card.title ?? null, from, until, pin: own ? null : (ch.card.pin ?? null), pinAt });
      if (ch.card.pin && x.cardMap && !x.cardMap.pins[ch.card.pin]) throw new Error(`${w}: the card map has no pin ${ch.card.pin}`);
    }
    if (ch.corner_tag) {
      const w = `chapter ${ch.chapter} corner tag`;
      tags.push({ id: `tag-${ch.chapter}`, chapter: ch.chapter, text: ch.corner_tag.text, from: at(ch.corner_tag.from, `${w} from`), until: at(ch.corner_tag.until, `${w} until`) });
    }
  }
  if (cards.some((c) => c.pin) && !x.cardMap) warnings.push("cards: no card map (plates/trickmap/card.png): the cards are drawn without the trick map");

  // Plate frame shown on video frame f of a shot.
  const plateFrame = (sh: Shot, f: number): number => plateFrameAt(sh, f);

  // Cues: keys → seconds, anchors → `<shot>/<NAME>` keyed per frame of the note's life.
  const cues: Cue[] = [];
  const anchors: Record<string, Anchor> = {};
  const rowsCache = new Map<string, AnchorRow[] | null>();
  const rowsOf = (id: string): AnchorRow[] | null => {
    if (!rowsCache.has(id)) rowsCache.set(id, x.anchorRows(srcShots.get(id)!));
    return rowsCache.get(id)!;
  };
  const last = duration - 1;
  for (const ch of x.chapters) {
    const raw: Cue[] = [];
    const shotFor = new Map<string, string>();
    for (const c of ch.cues ?? []) {
      const where = `chapter ${ch.chapter} cue ${c.id}`;
      const a = at(c.at, `${where} at`);
      const u = at(c.until, `${where} until`);
      const sh = c.shot ? shots.find((s) => s.id === c.shot) : shotOf(F(a));
      if (!sh) throw new Error(`${where}: no shot ${c.shot ?? `at ${a}s`}`);
      const { shot: _s, steps, ...rest } = c;
      void _s;
      const cue: Cue = { ...rest, at: a, until: u, anchor: `${sh.id}/${c.anchor}`, ...(steps ? { steps: steps.map((st, j) => ({ at: at(st.at, `${where} step ${j}`), label: st.label })) } : {}) };
      raw.push(cue);
      shotFor.set(cue.id, sh.id);
    }
    for (const c of mergeSwaps(raw)) {
      const keyCue = (): void => {
        const [sid, name] = [c.anchor.slice(0, c.anchor.indexOf("/")), c.anchor.slice(c.anchor.indexOf("/") + 1)];
        const sh = shots.find((s) => s.id === sid)!;
        const src = srcShots.get(sid)!;
        const life = cueFrames(c, fps, x.tokens.noteFade, last);
        const scr = x.tokens.screenAnchors?.[name];
        const own = src.anchors?.[name] ?? null;
        const rowsHave = !own && rowsOf(sid)?.[0]?.points[name] !== undefined;
        const stat = own ?? (!rowsHave && scr ? { x: scr[0], y: scr[1], screen: true } : undefined);
        const m = new Map<number, [number, number, number]>();
        const prev = anchors[c.anchor];
        if (prev && "keys" in prev) for (const k of prev.keys) m.set(k[0], k);
        if (stat && (!sh.move || "screen" in stat)) {
          anchors[c.anchor] = { x: stat.x, y: stat.y };
          return;
        }
        const rows = stat ? null : rowsOf(sid);
        if (!stat && !rows) throw new Error(`chapter ${ch.chapter} cue ${c.id}: shot ${sid} has no anchor "${name}" (no ${sid}.anchors.jsonl and none in the shot's anchors)`);
        for (let f = Math.max(life.from, sh.from_f); f <= Math.min(life.to, sh.to_f - 1); f++) {
          let p: { x: number; y: number };
          if (stat) p = onScreen(stat, moveAt(sh.move, f));
          else {
            const row = rows![sh.plate?.kind === "video" ? plateFrame(sh, f) : 0];
            const pt = row?.points[name];
            if (!pt) throw new Error(`chapter ${ch.chapter} cue ${c.id}: no point "${name}" on plate frame ${sh.plate ? plateFrame(sh, f) : 0} of ${sid}`);
            if (pt.ok === false) throw new Error(`chapter ${ch.chapter} cue ${c.id}: point "${name}" is behind the camera on plate frame ${plateFrame(sh, f)} of ${sid}`);
            const sp = (row as AnchorRow & { space?: [number, number] }).space;
            const k = sp ? 1920 / sp[0] : 1;
            p = sh.move ? onScreen({ x: pt.x * k, y: pt.y * k }, moveAt(sh.move, f)) : { x: pt.x * k, y: pt.y * k };
          }
          m.set(f, [f, Math.round(p.x * 100) / 100, Math.round(p.y * 100) / 100]);
        }
        if (!m.size) throw new Error(`chapter ${ch.chapter} cue ${c.id}: its life has no frame inside shot ${sid}`);
        anchors[c.anchor] = { keys: [...m.values()].sort((a, b) => a[0] - b[0]) };
      };
      try {
        keyCue();
        cues.push(c);
      } catch (e) {
        // A provisional build (loose) leaves out a note whose plate or anchor is not there yet.
        if (x.strictPlates !== false) throw e;
        warnings.push(`note left out: ${(e as Error).message}`);
      }
    }
  }

  // Keep-out boxes: the plates' counters (anchor rows `boxes`), on the video clock.
  const keepOut: KeepOut[] = [];
  for (const sh of shots) {
    if (!sh.plate || sh.plate.kind !== "video") continue;
    const rows = rowsOf(sh.id);
    if (!rows?.some((r) => r.boxes?.length)) continue;
    const g: AnchorRow[] = [];
    for (let f = sh.from_f; f < sh.to_f; f++) g.push({ frame: f, points: {}, boxes: rows[plateFrame(sh, f)]?.boxes ?? [] });
    keepOut.push(...keepOutFrom(g).map((k) => ({ ...k, what: `${sh.id} ${k.what}` })));
  }

  // Quote cards: default span is the quoted line plus the quote pads.
  const quotes: QuoteCard[] = [];
  for (const ch of x.chapters) {
    for (const q of ch.quotes ?? []) {
      const where = `chapter ${ch.chapter} quote ${q.line}`;
      const from = q.from !== undefined ? at(q.from, `${where} from`) : Math.round((at(q.line, where) - x.tokens.quotePadBefore) * 1000) / 1000;
      const to = q.to !== undefined ? at(q.to, `${where} to`) : Math.round((at(`${q.line}$`, where) + x.tokens.quotePadAfter) * 1000) / 1000;
      const card: QuoteCard = { ...q, from, to };
      if (q.waveform === true) {
        if (!x.wave && x.strictPlates !== false) throw new Error(`${where}: waveform needs the voice track (gamelong.mjs props --vo-audio)`);
        if (!x.wave) warnings.push(`${where}: no voice track, waveform drawn from the word times`);
        card.waveform = { env: x.wave ? x.wave(q.line, from, to) : wordEnvelope(ix.get(q.line)!, from, to, fps) };
        card.photo = null;
      }
      quotes.push(card);
    }
  }

  // A quote card whose fade-out would end just past a cut (≤ 0.6 s) ends before the cut instead, so it never
  // hangs over the next shot (checker N6). A card that runs on well past a cut means to: it stays.
  const shotCuts = [...new Set(shots.slice(1).map((s) => s.from_f / fps))];
  const qf = x.tokens.quoteFade ?? 0;
  for (const q of quotes) {
    const tail = q.to + qf;
    const c = shotCuts.find((ct) => ct > q.from + 1 && ct < tail && tail - ct <= 0.6 + qf);
    if (c === undefined) continue;
    const to = Math.floor((c - qf) * fps - 1) / fps;
    if (to > q.from + 1) {
      warnings.push(`quote ${q.line}: ends ${(q.to - to).toFixed(2)} s earlier so its fade is gone on the cut at ${c.toFixed(2)} s`);
      q.to = Math.round(to * 1000) / 1000;
    }
  }

  // Diagrams (Remotion-only drawings).
  const diagrams: Diagram[] = [];
  const bandTop = x.tokens.bandTop ?? 870;
  const band: string[] = [];
  for (const ch of x.chapters) {
    for (const d of ch.diagrams ?? []) {
      const w = `chapter ${ch.chapter} diagram ${d.id}`;
      if (d.kind === "timeline") {
        const xs = d.x ?? x.tokens.timelineX;
        const n = d.ticks.length;
        const ticks = d.ticks.map((t, i) => ({
          at: at(t.at, `${w} tick ${i}`),
          label: t.label ?? null,
          sub: t.sub ?? null,
          color: t.color ?? null,
          x: t.x ?? (t.year !== undefined && d.range ? xs[0] + ((t.year - d.range[0]) / (d.range[1] - d.range[0])) * (xs[1] - xs[0]) : xs[0] + ((i + 0.5) / n) * (xs[1] - xs[0])),
        }));
        diagrams.push({ kind: "timeline", id: d.id, from: at(d.from, `${w} from`), until: at(d.until, `${w} until`), y: d.y ?? x.tokens.timelineY, x: xs, ticks });
      } else if (d.kind === "rename") {
        diagrams.push({ ...d, from: at(d.from, `${w} from`), swap: at(d.swap, `${w} swap`), until: at(d.until, `${w} until`) });
      } else if (d.kind === "strike") {
        diagrams.push({ ...d, from: at(d.from, `${w} from`), strike: at(d.strike, `${w} strike`), until: at(d.until, `${w} until`) });
      } else if (d.kind === "path") {
        const path = d.d ?? (d.points ?? []).map((p, i) => `${i ? "L" : "M"}${p[0]} ${p[1]}`).join(" ") + (d.closed ? " Z" : "");
        if (!path) throw new Error(`${w}: a path needs d or points`);
        diagrams.push({ kind: "path", id: d.id, from: at(d.from, `${w} from`), until: at(d.until, `${w} until`), d: path, color: d.color ?? "white", draw_s: d.draw_s ?? 0.45, ...(d.stagger_s ? { stagger_s: d.stagger_s } : {}) });
      } else if (d.kind === "badge") {
        const [x0, y0, x1, y1] = d.box;
        if (!(x1 - x0 >= 240 && y1 - y0 >= 100)) throw new Error(`${w}: the box ${d.box} is too small for a thumb and a pill`);
        diagrams.push({ kind: "badge", id: d.id, from: at(d.from, `${w} from`), pill: at(d.pill, `${w} pill`), until: at(d.until, `${w} until`), box: d.box, text: d.text, write_s: d.write_s ?? 0.35, fade_s: d.fade_s ?? 0.25 });
      } else if (d.kind === "cta") {
        const C = x.tokens.cta ?? { cx: 960, cy: 775, pop_s: 0.32, out_s: 0.35 };
        const from = at(d.from, `${w} from`), like = at(d.like, `${w} like`), sub = at(d.sub, `${w} sub`), until = at(d.until, `${w} until`);
        if (!(from + C.pop_s <= like && like < sub && sub + 0.6 <= until - C.out_s)) throw new Error(`${w}: needs from + pop < like < sub, and 0.6 s after sub before the way out (${from}, ${like}, ${sub}, ${until})`);
        const r3 = (v: number) => Math.round(v * 1000) / 1000;
        diagrams.push({ kind: "cta", id: d.id, from, like, sub, bell: r3(sub + 0.22), out: r3(until - C.out_s), until, cx: d.cx ?? C.cx, cy: d.cy ?? C.cy,
          text: { like: d.text?.like ?? { en: "LIKE" }, sub: d.text?.sub ?? { en: "SUBSCRIBE" }, done: d.text?.done ?? { en: "SUBSCRIBED" } } });
      } else if (d.kind === "image") {
        diagrams.push({ kind: "image", id: d.id, from: at(d.from, `${w} from`), until: at(d.until, `${w} until`), src: d.src, x: d.x, y: d.y, h: d.h, w: d.w ?? null, pixelated: d.pixelated ?? false, flat: d.flat ?? false, bottom: d.bottom ?? null,
          ...(d.pop ? { pop: true } : {}), ...(d.drift ? { drift: d.drift } : {}) });
      } else if (d.kind === "bars") {
        if (!d.bars.length || d.bars.some((b) => !(b.value >= 0))) throw new Error(`${w}: bar values must be numbers >= 0 (and at least one bar)`);
        const bars = d.bars.map((b, j) => ({ at: at(b.at, `${w} bar ${j}`), value: b.value, label: b.label ?? null, color: b.color ?? "marker" }));
        const max = d.max ?? Math.max(...bars.map((b) => b.value));
        if (!(max > 0)) throw new Error(`${w}: bars need a max above 0`);
        diagrams.push({ kind: "bars", id: d.id, from: at(d.from, `${w} from`), until: at(d.until, `${w} until`), x: d.x, y: d.y, w: d.w, h: d.h, bars, max, grow_s: d.grow_s ?? 0.8 });
      } else if (d.kind === "counter") {
        diagrams.push({ kind: "counter", id: d.id, from: at(d.from, `${w} from`), until: at(d.until, `${w} until`), x: d.x, y: d.y, value: d.value, start: d.start ?? 0, count_s: d.count_s ?? 0.8, size: d.size ?? null, label: d.label ?? null, color: d.color ?? "white" });
      } else if (d.kind === "pulse") {
        const from = at(d.from, `${w} from`), until = at(d.until, `${w} until`);
        const keys = (d.at?.length ? d.at.map((k, j) => at(k, `${w} pulse ${j}`)) : [from]).sort((a, b) => a - b);
        const period = d.every_s ?? 0.6;
        if (d.every_s) for (let k = keys[keys.length - 1] + d.every_s; k < until - 0.2; k += d.every_s) keys.push(Math.round(k * 1000) / 1000);
        diagrams.push({ kind: "pulse", id: d.id, from, until, x: d.x, y: d.y, r: d.r ?? 18, keys, period_s: Math.min(period, 0.9), color: d.color ?? "marker" });
      } else {
        throw new Error(`${w}: unknown kind ${(d as { kind: string }).kind}`);
      }
      const dd = diagrams[diagrams.length - 1];
      const sh = shotOf(F(dd.from));
      if (!sh || F(dd.until) >= sh.to_f) throw new Error(`${w}: runs across a cut (${dd.from}–${dd.until} s)`);
      dd.shot = sh.id;
      if (d.fixed) dd.fixed = true;
      if ((d.kind === "image" || d.kind === "pulse") && d.anchor && (dd.kind === "image" || dd.kind === "pulse")) {
        // The layer rides a point of its shot: keyed per frame over its life (x, y stay the offset from the point).
        const name = d.anchor;
        const key = `${sh.id}/${name}`;
        const own = srcShots.get(sh.id)?.anchors?.[name] ?? null;
        const rows = own ? null : rowsOf(sh.id);
        if (!own && !rows?.[0]?.points[name]) throw new Error(`${w}: shot ${sh.id} has no anchor "${name}"`);
        const m = new Map<number, [number, number, number]>();
        const prev = anchors[key];
        if (prev && "keys" in prev) for (const k of prev.keys) m.set(k[0], k);
        for (let f = F(dd.from); f <= Math.min(F(dd.until), sh.to_f - 1); f++) {
          let p: { x: number; y: number };
          if (own) p = sh.move ? onScreen(own, moveAt(sh.move, f)) : own;
          else {
            const row = rows![sh.plate?.kind === "video" ? plateFrame(sh, f) : 0];
            const pt = row?.points[name];
            if (!pt || pt.ok === false) throw new Error(`${w}: point "${name}" is missing or behind the camera on plate frame ${plateFrame(sh, f)} of ${sh.id}`);
            const sp = (row as AnchorRow & { space?: [number, number] }).space;
            const k = sp ? 1920 / sp[0] : 1;
            p = sh.move ? onScreen({ x: pt.x * k, y: pt.y * k }, moveAt(sh.move, f)) : { x: pt.x * k, y: pt.y * k };
          }
          m.set(f, [f, Math.round(p.x * 100) / 100, Math.round(p.y * 100) / 100]);
        }
        if (!(prev && "x" in prev)) anchors[key] = { keys: [...m.values()].sort((u, v) => u[0] - v[0]) };
        dd.anchor = key;
      }
      const low = diagramBottom(dd, x.tokens.timelineSub);
      if (low > bandTop && x.showCaptions !== false) band.push(`${w}: reaches y ${Math.round(low)}, into the caption band (keep it above y ${bandTop})`);
    }
  }
  if (band.length && x.strictPlates !== false) throw new Error(`gamelong caption band: ${band.join(" || ")}`);
  for (const b of band) warnings.push(`caption band: ${b}`);

  const flashes: GameLongProps["flashes"] = x.chapters.flatMap((ch) =>
    (ch.flashes ?? []).map((fl) => ({ id: fl.id, at: at(fl.at, `chapter ${ch.chapter} flash ${fl.id}`), until: at(fl.until, `chapter ${ch.chapter} flash ${fl.id}`), color: fl.color ?? "white" })));

  // Rules that need no fonts: labels never live across a cut, steps inside their label.
  // A note whose fade would run up to 0.5 s past its shot's cut ends earlier, so it is gone on the cut
  // (the writer keys `until` to a word; the fade comes after it). A longer overrun stays an error.
  for (const c of cues) {
    const sh = shots.find((s) => s.id === c.anchor.slice(0, c.anchor.indexOf("/")));
    if (!sh) continue;
    const endS = sh.to_f / fps;
    const over = c.until + x.tokens.noteFade - endS;
    if (over > 0 && over <= 0.5) {
      const u = Math.floor((endS - x.tokens.noteFade) * fps - 1) / fps;
      if (u > c.at + 0.3) {
        warnings.push(`note ${c.id}: until moved ${(c.until - u).toFixed(2)} s earlier so its fade ends on the cut of ${sh.id}`);
        c.until = Math.round(u * 1000) / 1000;
      }
    }
  }
  // Cuts inside plates: the shot's `cuts` keys and anchor rows flagged `cut: true` (the first video frame showing one).
  const inner: number[] = [];
  for (const sh of shots) {
    const src = srcShots.get(sh.id)!;
    for (const [j, k] of (src.cuts ?? []).entries()) inner.push(F(at(k, `shot ${sh.id} cut ${j}`)) / fps);
    if (!sh.plate || sh.plate.kind !== "video") continue;
    const rows = rowsOf(sh.id);
    if (!rows?.some((r) => (r as AnchorRow & { cut?: boolean }).cut)) continue;
    let prev = -1;
    for (let f = sh.from_f; f < sh.to_f; f++) {
      const pf = plateFrame(sh, f);
      if (pf !== prev && pf > 0 && (rows[pf] as AnchorRow & { cut?: boolean } | undefined)?.cut) inner.push(f / fps);
      prev = pf;
    }
  }
  const cutsS = [...new Set([...shotCuts, ...inner.map((t) => Math.round(t * 1e6) / 1e6)])].sort((a, b) => a - b);
  const problems = checkCues(cues, cutsS, x.tokens.noteFade);
  // A loose (provisional) build reports them and goes on, so one chapter's open problem does not stop every
  // owner's props: the composition checks the same rule again over each section's or still's own frames.
  if (problems.length && x.strictPlates !== false) throw new Error(`gamelong label rules: ${problems.join(" || ")}`);
  for (const pr of x.strictPlates === false ? problems : []) warnings.push(`label rules: ${pr}`);

  // Parts (for the publish chapters): where each starts, and its card.
  const partMap = new Map<string, Part>();
  for (const ch of x.chapters) {
    if (!ch.part) continue;
    const c = chapters.find((k) => k.n === ch.chapter)!;
    const card = cards.find((k) => k.chapter === ch.chapter);
    const prev = partMap.get(ch.part.key);
    if (!prev) partMap.set(ch.part.key, { key: ch.part.key, title: ch.part.title ?? ch.part.key, order: ch.part.order ?? null, files: [ch.chapter], from_f: c.from_f, card_f: card ? F(card.from) : null });
    else {
      prev.files.push(ch.chapter);
      prev.from_f = Math.min(prev.from_f, c.from_f);
      if (card) prev.card_f = F(card.from);
    }
  }
  const parts = [...partMap.values()].sort((a, b) => a.from_f - b.from_f);

  // Plain black (checker N1): no plate and nothing GameLong draws but the caption, for more than blackMax s.
  const dipHalf = Math.ceil(((x.tokens.dipS ?? 0.5) * fps) / 2);
  const live = (t: number) =>
    diagrams.some((d) => t >= d.from && t <= d.until) || cues.some((c) => t >= c.at && t <= c.until) ||
    quotes.some((q) => t >= q.from && t <= q.to) || cards.some((c) => t >= c.from && t <= c.until);
  let run0 = -1;
  const blackRuns: [number, number][] = [];
  for (let f = 0; f <= blackFrom; f++) {
    const sh = f < blackFrom ? shotOf(f) : undefined;
    const black = f < blackFrom && !sh?.plate && !dips.some((d) => Math.abs(f - d) <= dipHalf) && !live(f / fps);
    if (black && run0 < 0) run0 = f;
    if (!black && run0 >= 0) {
      if (f - run0 > (x.tokens.blackMax ?? 1) * fps) blackRuns.push([run0, f - 1]);
      run0 = -1;
    }
  }
  for (const [a, b] of blackRuns) warnings.push(`black: frames ${a}–${b} (${((b - a + 1) / fps).toFixed(1)} s, ${shotOf(a)?.id ?? "?"}) show nothing but the caption on black`);

  const noCaption = [...new Set(x.chapters.flatMap((c) => c.noCaption ?? []))];
  // Named picture moments for the sound: the mid-roll ask's pop-in, the two clicks, the bell and the way out.
  const events = diagrams.flatMap((d) => d.kind === "cta"
    ? ([["pop", d.from], ["like_click", d.like], ["sub_click", d.sub], ["bell", d.bell], ["out", d.out]] as [string, number][])
      .map(([name, t]) => ({ id: `${d.id}.${name}`, name, t, f: F(t) }))
    : []);
  const props: GameLongProps = {
    lang: x.lang,
    durationInFrames: duration,
    vo: x.captions ? withCaptionTimes(x.vo, x.captions) : x.vo,
    audio: null,
    chapters,
    dips,
    cuts: cutsS,
    parts: parts.length ? parts : null,
    cards: cards.length ? cards : null,
    tags: tags.length ? tags : null,
    cardMap: x.cardMap ?? null,
    blackFrom_f: blackFrom,
    shots,
    cues,
    anchors,
    quotes,
    diagrams,
    flashes,
    events: events.length ? events : null,
    keepOut: keepOut.length ? keepOut : null,
    noCaption: noCaption.length ? noCaption : null,
    showCaptions: x.showCaptions ?? true,
    showMarks: x.showMarks ?? true,
    checkRange: null,
    provisional: x.provisional,
    clock: x.clock,
  };
  // Static lint (author v2 note: no picture held over ~3-5 s): spans with no change. A still alone is not a warning:
  // liveliness comes from content on it (draw-ons, pulses, counters), never from moving a flat picture (author 11-23).
  for (const sp of staticSpans(props, { gapS: x.tokens.staticMax ?? 3.5 }))
    warnings.push(`static: no change for ${((sp.to_f - sp.from_f) / fps).toFixed(1)} s, frames ${sp.from_f}–${sp.to_f - 1} (${sp.shots.join(", ")})`);
  return { props, warnings };
};
