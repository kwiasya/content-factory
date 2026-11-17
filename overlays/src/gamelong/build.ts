// Build GameLong props from the chapter files (cues/chNN-<lang>.json, gamelong-chapter/1), the voice-over
// clock (vo json) and the per-shot plates and anchors. Every word key is resolved here; the composition
// only sees seconds and frames. Pure (node --test): the caller (gamelong.mjs props) reads the files and
// passes what it found through the callbacks.

import type { AnchorRow } from "../gameshort/anchors.ts";
import { checkCues } from "../gameshort/cues.ts";
import { cueFrames, keepOutFrom, mergeSwaps, withCaptionTimes } from "../gameshort/props.ts";
import type { Anchor, Cue, KeepOut, Lang, QuoteCard, Vo } from "../gameshort/types.ts";
import { moveAt, onScreen } from "./geom.ts";
import { indexVo, resolveKey, type VoIndex } from "./keys.ts";
import type { Chapter, ChapterFile, Diagram, GameLongProps, Key, PlateRef, Shot, SrcShot } from "./types.ts";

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
  };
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

  // Chapters come from the VO's line ids (c<NN>.*); a chapter without a file is black with captions.
  const nums = [...new Set(x.vo.lines.map((l) => chapterOf(l.id)))].sort((a, b) => a - b);
  const files = new Map(x.chapters.map((c) => [c.chapter, c]));
  for (const c of x.chapters) if (!nums.includes(c.chapter)) throw new Error(`gamelong: chapter file ${c.chapter} has no lines in the voice-over`);
  const spans = nums.map((n) => lineSpan(x.vo, n)!);
  const dips: number[] = [];
  for (let i = 1; i < nums.length; i++) {
    const dk = files.get(nums[i])?.dip;
    dips.push(dk ? F(at(dk, `chapter ${nums[i]} dip`)) : F((spans[i - 1].e + spans[i].s) / 2));
  }
  const lastFile = files.get(nums[nums.length - 1]);
  const endS = lastFile?.end !== undefined
    ? at(lastFile.end, `chapter ${nums[nums.length - 1]} end`)
    : spans[spans.length - 1].e + 1.0;
  const blackFrom = F(endS);
  const duration = blackFrom + F(x.tokens.tailBlack);
  const chapters: Chapter[] = nums.map((n, i) => ({ n, from_f: i === 0 ? 0 : dips[i - 1], to_f: i === nums.length - 1 ? blackFrom : dips[i] }));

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
      shots.push({ id: s.id, chapter: ch.n, from_f, to_f, plate, dim: s.dim ?? 0, move });
    });
  }
  const shotOf = (f: number) => shots.find((s) => f >= s.from_f && f < s.to_f);

  // Plate frame shown on video frame f of a shot.
  const plateFrame = (sh: Shot, f: number): number => {
    const p = sh.plate!;
    const n = p.frames ?? 1;
    return Math.min(n - 1, Math.max(0, Math.floor((f - sh.from_f) * (p.rate ?? 1))));
  };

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

  // Diagrams (Remotion-only drawings).
  const diagrams: Diagram[] = [];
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
        diagrams.push({ kind: "path", id: d.id, from: at(d.from, `${w} from`), until: at(d.until, `${w} until`), d: path, color: d.color ?? "white", draw_s: d.draw_s ?? 0.45 });
      } else if (d.kind === "image") {
        diagrams.push({ kind: "image", id: d.id, from: at(d.from, `${w} from`), until: at(d.until, `${w} until`), src: d.src, x: d.x, y: d.y, h: d.h, w: d.w ?? null, pixelated: d.pixelated ?? false });
      } else {
        throw new Error(`${w}: unknown kind ${(d as { kind: string }).kind}`);
      }
      const dd = diagrams[diagrams.length - 1];
      const sh = shotOf(F(dd.from));
      if (!sh || F(dd.until) >= sh.to_f) throw new Error(`${w}: runs across a cut (${dd.from}–${dd.until} s)`);
    }
  }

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
  const cutsS = [...new Set(shots.slice(1).map((s) => s.from_f / fps))];
  const problems = checkCues(cues, cutsS, x.tokens.noteFade);
  // A loose (provisional) build reports them and goes on, so one chapter's open problem does not stop every
  // owner's props: the composition checks the same rule again over each section's or still's own frames.
  if (problems.length && x.strictPlates !== false) throw new Error(`gamelong label rules: ${problems.join(" || ")}`);
  for (const pr of x.strictPlates === false ? problems : []) warnings.push(`label rules: ${pr}`);

  const noCaption = [...new Set(x.chapters.flatMap((c) => c.noCaption ?? []))];
  const props: GameLongProps = {
    lang: x.lang,
    durationInFrames: duration,
    vo: x.captions ? withCaptionTimes(x.vo, x.captions) : x.vo,
    audio: null,
    chapters,
    dips,
    blackFrom_f: blackFrom,
    shots,
    cues,
    anchors,
    quotes,
    diagrams,
    flashes,
    keepOut: keepOut.length ? keepOut : null,
    noCaption: noCaption.length ? noCaption : null,
    checkRange: null,
    provisional: x.provisional,
    clock: x.clock,
  };
  return { props, warnings };
};
