// Static lint of GameLong props (author v2 note: no picture held over ~3-5 s). Pure (node --test).
// A frame "changes" when something on it moves or appears: a video plate (counted as motion throughout; a held frame
// inside a clip is found only by the render scan, tools/render_scan.py), a still's camera between two different keys,
// a cut, a diagram drawing on or out, a note writing or fading, a card, a tag, a flash. Exempt: quote cards and the
// last shot (the end screen), and the black tail.
import type { Diagram, GameLongProps, Shot } from "./types.ts";

export type StaticSpan = { from_f: number; to_f: number; shots: string[] };

/** Seconds a one-off event (a cut, a pop, a label write) counts as change. */
const EVENT_S = 0.4;

const diagramLive = (d: Diagram): [number, number][] => {
  const ev = (t: number, len = EVENT_S): [number, number] => [t, t + len];
  const out: [number, number][] = [ev(d.from), ev(d.until)];
  switch (d.kind) {
    case "path": {
      const n = (d.d.match(/M/g) ?? []).length || 1;
      out.push([d.from, d.from + d.draw_s + (d.stagger_s ?? 0) * (n - 1)]);
      break;
    }
    case "timeline":
      for (const k of d.ticks) out.push(ev(k.at));
      break;
    case "rename":
      out.push(ev(d.swap));
      break;
    case "strike":
      out.push(ev(d.strike));
      break;
    case "badge":
      out.push(ev(d.pill));
      break;
    case "cta":
      out.push([d.from, d.until]);
      break;
    case "bars":
      for (const b of d.bars) out.push([b.at, b.at + d.grow_s]);
      break;
    case "counter":
      out.push([d.from, d.from + d.count_s]);
      break;
    case "pulse":
      for (const k of d.keys) out.push([k, k + d.period_s]);
      break;
    default:
      break;
  }
  return out;
};

const moving = (sh: Shot): [number, number][] => {
  const m = sh.move ?? [];
  const out: [number, number][] = [];
  for (let i = 1; i < m.length; i++) {
    const a = m[i - 1], b = m[i];
    if (a[1] !== b[1] || a[2] !== b[2] || a[3] !== b[3]) out.push([a[0], b[0]]);
  }
  return out;
};

/** Stills (image plates) whose camera never moves, the end screen (the last shot) excepted. */
export const stillsWithoutMove = (p: GameLongProps): Shot[] => {
  const last = p.shots[p.shots.length - 1];
  return p.shots.filter((s) => s !== last && s.plate?.kind === "image" && !moving(s).length);
};

/** Spans longer than `gapS` with no change on any frame (see the header), before the black tail. */
export const staticSpans = (p: GameLongProps, o: { gapS: number }): StaticSpan[] => {
  const fps = 30;
  const end = p.blackFrom_f;
  const live = new Uint8Array(end + 1);
  const mark = (a: number, b: number) => {
    for (let f = Math.max(0, Math.floor(a)); f < Math.min(end, Math.ceil(b)); f++) live[f] = 1;
  };
  const sec = (a: number, b: number) => mark(a * fps, b * fps);
  const last = p.shots[p.shots.length - 1];
  for (const sh of p.shots) {
    if (sh === last || sh.plate?.kind === "video") mark(sh.from_f, sh.to_f);
    mark(sh.from_f, sh.from_f + EVENT_S * fps);
    for (const [a, b] of moving(sh)) mark(a, b);
  }
  for (const d of p.diagrams) for (const [a, b] of diagramLive(d)) sec(a, b);
  for (const c of p.cues) {
    sec(c.at, c.at + EVENT_S * 1.5);
    sec(c.until, c.until + EVENT_S);
    for (const s of c.steps ?? []) sec(s.at, s.at + EVENT_S);
  }
  for (const q of p.quotes) sec(q.from, q.to);
  for (const c of p.cards ?? []) sec(c.from, c.until);
  for (const g of p.tags ?? []) {
    sec(g.from, g.from + EVENT_S * 1.5);
    sec(g.until, g.until + EVENT_S);
  }
  for (const fl of p.flashes) sec(fl.at, fl.until + EVENT_S);
  const out: StaticSpan[] = [];
  let a = -1;
  for (let f = 0; f <= end; f++) {
    const still = f < end && !live[f];
    if (still && a < 0) a = f;
    if (!still && a >= 0) {
      if ((f - a) / fps > o.gapS) out.push({ from_f: a, to_f: f, shots: p.shots.filter((s) => s.from_f < f && a < s.to_f).map((s) => s.id) });
      a = -1;
    }
  }
  return out;
};
