// Rules for the marker notes and the scene's cuts (dips to black). Pure (node --test).
//  - At most one note on screen at a time (STYLE.md: one note per beat).
//  - A note never lives across a cut: the scene it points at is gone after it.

import type { Cue } from "./types.ts";

/** Problems with the notes, empty when fine. A note is on from `at` until `until + fade`. */
export const checkCues = (cues: Cue[], cuts: number[], fade: number): string[] => {
  const out: string[] = [];
  const ids = new Set<string>();
  for (const c of cues) {
    if (ids.has(c.id)) out.push(`note id ${c.id} is used twice`);
    ids.add(c.id);
    if (!(c.until > c.at)) out.push(`note ${c.id} ends (${c.until}) before it starts (${c.at})`);
  }
  const span = cues.map((c) => ({ id: c.id, a: c.at, b: c.until + fade })).sort((x, y) => x.a - y.a);
  for (let i = 1; i < span.length; i++) {
    const p = span[i - 1];
    const q = span[i];
    if (q.a < p.b - 1e-9) out.push(`notes ${p.id} and ${q.id} are on screen together (${q.a.toFixed(3)}–${p.b.toFixed(3)} s)`);
  }
  for (const s of span) for (const c of cuts) if (c > s.a && c < s.b) out.push(`note ${s.id} is on across the cut at ${c.toFixed(3)} s`);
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
