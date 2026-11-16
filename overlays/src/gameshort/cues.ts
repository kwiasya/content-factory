// Rules for the handwritten labels (cues) and the scene's cuts. Pure (node --test).
//  - Several labels may be on screen together, but labels never overlap each other or a
//    counter box (STYLE.md, Label).
//  - No label lives across a cut: the scene it points at is gone after it.
//  - A label's text may change in place (`steps`), inside its own life.

import { boxesOverlap, type Box } from "./marker.ts";
import type { Cue, KeepOut, L10n } from "./types.ts";

/** Time rules, empty when fine. A label is on from `at` until `until + fade`. */
export const checkCues = (cues: Cue[], cuts: number[], fade: number): string[] => {
  const out: string[] = [];
  const ids = new Set<string>();
  for (const c of cues) {
    if (ids.has(c.id)) out.push(`label id ${c.id} is used twice`);
    ids.add(c.id);
    if (!(c.until > c.at)) out.push(`label ${c.id} ends (${c.until}) before it starts (${c.at})`);
    let prev = c.at;
    for (const s of c.steps ?? []) {
      if (!(s.at > prev && s.at < c.until)) out.push(`label ${c.id}: step at ${s.at} is not after ${prev} and before its end ${c.until}`);
      prev = s.at;
    }
    for (const t of cuts) if (t > c.at && t < c.until + fade) out.push(`label ${c.id} is on across the cut at ${t.toFixed(3)} s`);
  }
  return out;
};

/** The label text shown at time t: the last step that has started, else the cue's own. */
export const labelAt = (c: Cue, t: number): L10n | undefined => {
  let l = c.label;
  for (const s of c.steps ?? []) if (t >= s.at) l = s.label;
  return l;
};

/** Frames on which a label is drawn (write-in to the end of its fade). */
export const cueLife = (c: Cue, fps: number, fade: number): [number, number] => [Math.floor(c.at * fps), Math.ceil((c.until + fade) * fps)];

/** Spatial rule: on every frame, no two labels' boxes overlap and no label covers a keep-out
 * box. `boxAt(cue, f)` is the label's drawn box on frame f (null when it has none). Reports
 * the first frame of each clash. */
export const checkLabelBoxes = (
  cues: Cue[], fps: number, fade: number, boxAt: (c: Cue, f: number) => Box | null, keepOut: KeepOut[] = [],
): string[] => {
  const out: string[] = [];
  const seen = new Set<string>();
  const lives = cues.map((c) => ({ c, life: cueLife(c, fps, fade) }));
  const f0 = Math.min(...lives.map((l) => l.life[0]));
  const f1 = Math.max(...lives.map((l) => l.life[1]));
  for (let f = f0; f <= f1; f++) {
    const on = lives.filter((l) => f >= l.life[0] && f <= l.life[1]).map((l) => ({ c: l.c, b: boxAt(l.c, f) })).filter((x) => x.b);
    for (let i = 0; i < on.length; i++) {
      for (let j = i + 1; j < on.length; j++) {
        const k = `${on[i].c.id}|${on[j].c.id}`;
        if (!seen.has(k) && boxesOverlap(on[i].b!, on[j].b!)) {
          seen.add(k);
          out.push(`labels ${on[i].c.id} and ${on[j].c.id} overlap on frame ${f}`);
        }
      }
      for (const k of keepOut) {
        if (f < k.from_f || f > k.to_f) continue;
        const kb = { x0: k.box[0], y0: k.box[1], x1: k.box[2], y1: k.box[3] };
        const key = `${on[i].c.id}|${k.what}|${k.from_f}`;
        if (!seen.has(key) && boxesOverlap(on[i].b!, kb)) {
          seen.add(key);
          out.push(`label ${on[i].c.id} covers the ${k.what} on frame ${f}`);
        }
      }
    }
  }
  return out;
};

type PageTimes = { start: number; end: number; first: number; last: number; times: { s: number; e: number }[] };

/** Caption pages against the scene's cuts: a page whose words are all spoken before a cut
 * but that would stay up to `win` s after it ends on the cut (it leaves with its scene),
 * and a page whose first word comes after a cut but that would appear up to `win` s before
 * it starts on the cut (it arrives with the new scene). Never moves a page past a word. */
export const snapPagesToCuts = <P extends PageTimes>(pages: P[], cuts: number[], win: number): P[] =>
  pages.map((p) => {
    let { start, end } = p;
    for (const c of cuts) {
      if (end > c && end <= c + win && p.times[p.last].e <= c) end = c;
      if (start < c && start >= c - win && p.times[p.first].s >= c) start = c;
    }
    return start === p.start && end === p.end ? p : { ...p, start, end };
  });

/** Pages end at `t` at the latest (the end explosion's start): a hold never runs into it. */
export const clipPagesAt = <P extends { start: number; end: number }>(pages: P[], t: number): P[] =>
  pages.map((p) => (p.end > t ? { ...p, end: Math.max(p.start, t) } : p));
