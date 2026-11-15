// Pure text fitting for the game-mechanics short: line breaking, caption pages and
// word-build timing. Ported from the ideas of src/toon/captionFit.ts and subWords.ts
// (reserve the whole page before revealing words, so wrapping and size never change
// mid-page) without the Toon tokens. Runs under `node --test` (erasable TS only).

export type Measure = (text: string, sizePx: number) => number;

export type Block = { size: number; lines: number[][] };

const STRONG = /[.!?:;—–]$/;
const WEAK = /[,]$/;
const SENTENCE = /[.!?]$/;
const DASH = /^[—–-]$/;

const breakBonus = (word: string): number => (STRONG.test(word) ? 0.3 : WEAK.test(word) ? 0.15 : 0);

const widthOf = (words: string[], idxs: number[], measure: Measure, size: number): number =>
  measure(idxs.map((i) => words[i]).join(" "), size);

const range = (a: number, b: number): number[] => Array.from({ length: b - a }, (_, k) => a + k);

/** Break `words[from..to)` into the fewest lines (at most `maxLines`) no wider than maxW at
 * `size`; among those, the most balanced set, preferring breaks after punctuation and
 * avoiding a one-word line or a line that starts with a dash. Exhaustive (lines are short). */
export const breakLines = (
  words: string[], from: number, to: number, measure: Measure, size: number, maxW: number, maxLines: number,
): number[][] | null => {
  const idxs = range(from, to);
  if (!idxs.length) return null;
  if (idxs.some((i) => measure(words[i], size) > maxW)) return null;
  if (widthOf(words, idxs, measure, size) <= maxW) return [idxs];
  const n = to - from;
  const memo = new Map<string, number>();
  const w = (a: number, b: number): number => {
    const k = `${a}:${b}`;
    let v = memo.get(k);
    if (v === undefined) {
      v = widthOf(words, range(a, b), measure, size);
      memo.set(k, v);
    }
    return v;
  };
  const score = (cuts: number[]): number => {
    const ends = [from, ...cuts, to];
    const widths = ends.slice(1).map((e, i) => w(ends[i], e));
    let sc = Math.max(...widths) / maxW + (0.5 * (Math.max(...widths) - Math.min(...widths))) / maxW;
    for (const c of cuts) sc += (DASH.test(words[c]) ? 0.5 : 0) - breakBonus(words[c - 1]);
    if (n > 2) for (let i = 1; i < ends.length; i++) if (ends[i] - ends[i - 1] === 1) sc += 0.4;
    return sc;
  };
  for (let lines = 2; lines <= maxLines; lines++) {
    let best: { sc: number; cuts: number[] } | null = null;
    const walk = (start: number, left: number, cuts: number[]) => {
      if (left === 1) {
        if (w(start, to) > maxW) return;
        const sc = score(cuts);
        if (!best || sc < best.sc) best = { sc, cuts: [...cuts] };
        return;
      }
      for (let c = start + 1; c <= to - left + 1; c++) {
        if (w(start, c) > maxW) break;
        cuts.push(c);
        walk(c, left - 1, cuts);
        cuts.pop();
      }
    };
    walk(from, lines, []);
    const found = best as { sc: number; cuts: number[] } | null;
    if (found) {
      const ends = [from, ...found.cuts, to];
      return ends.slice(1).map((e, i) => range(ends[i], e));
    }
  }
  return null;
};

/** Fit a whole block (title, question, quote) from size down to minSize in steps of 2. */
export const fitBlock = (
  words: string[], measure: Measure, t: { size: number; size_min: number; max_w: number; max_lines: number },
): Block => {
  // Shrink past a size whose only fit leaves a single word on a line.
  let first: Block | null = null;
  for (let size = t.size; size >= t.size_min; size -= 2) {
    const lines = breakLines(words, 0, words.length, measure, size, t.max_w, t.max_lines);
    if (!lines) continue;
    if (words.length <= 2 || lines.every((l) => l.length > 1)) return { size, lines };
    first ??= { size, lines };
  }
  if (first) return first;
  throw new Error(`gameshort: "${words.join(" ")}" does not fit ${t.max_lines} lines of ${t.max_w}px at ${t.size_min}px`);
};

/** Without punctuation, split the sentence into even pages instead of a full page and a stub. */
const balanced = (words: string[], i: number, j: number, lim: number, measure: Measure, size: number): number => {
  const total = widthOf(words, range(i, lim), measure, size);
  const full = widthOf(words, range(i, j), measure, size);
  const target = total / Math.ceil(total / full);
  let best = j;
  let gap = Infinity;
  for (let p = i + 1; p <= j; p++) {
    const d = Math.abs(widthOf(words, range(i, p), measure, size) - target);
    if (d < gap) {
      gap = d;
      best = p;
    }
  }
  return best;
};

export type CaptionTokens = { size: number; size_soft_min: number; size_min: number; max_w: number; max_lines: number };

export type Page = Block & { first: number; last: number };

const fitRange = (words: string[], i: number, j: number, measure: Measure, t: CaptionTokens, minSize: number): Block | null => {
  for (let size = t.size; size >= minSize; size -= 2) {
    const lines = breakLines(words, i, j, measure, size, t.max_w, t.max_lines);
    if (lines) return { size, lines };
  }
  return null;
};

/** Split one spoken line into caption pages. A page ends at a sentence end, or is the
 * longest run that fits (shrinking at most to size_soft_min), cut back to the strongest
 * punctuation inside it. */
export const paginate = (words: string[], measure: Measure, t: CaptionTokens, id = "caption"): Page[] => {
  const pages: Page[] = [];
  let i = 0;
  while (i < words.length) {
    // A page never runs past the end of a sentence.
    let stop = i;
    while (stop < words.length - 1 && !SENTENCE.test(words[stop])) stop++;
    const lim = stop + 1;
    let j = i;
    while (j < lim && fitRange(words, i, j + 1, measure, t, t.size_soft_min)) j++;
    if (j === i) {
      const alone = fitRange(words, i, i + 1, measure, t, t.size_min);
      if (!alone) throw new Error(`gameshort ${id}: word "${words[i]}" is wider than ${t.max_w}px at ${t.size_min}px`);
      pages.push({ ...alone, first: i, last: i });
      i += 1;
      continue;
    }
    let k = j;
    if (j < lim) {
      const cut = (re: RegExp) => {
        for (let p = j; p > i + 1; p--) if (re.test(words[p - 1])) return p;
        return 0;
      };
      k = cut(STRONG) || cut(WEAK) || balanced(words, i, j, lim, measure, t.size);
    }
    const fit = fitRange(words, i, k, measure, t, t.size_soft_min);
    if (!fit) throw new Error(`gameshort ${id}: page ${i}..${k} lost its fit`);
    pages.push({ ...fit, first: i, last: k - 1 });
    i = k;
  }
  return pages;
};

export type WordTime = { s: number; e: number };
export type TimedPage = Page & { start: number; end: number; lineId: string };

/** Page windows: a page shows from `lead` before its first word until the next page
 * starts, the last page of a line until `hold` after the line, never past the next line. */
export const timePages = (
  lineId: string, pages: Page[], times: WordTime[], lineEnd: number, nextLineStart: number | null,
  lead: number, hold: number,
): TimedPage[] =>
  pages.map((p, n) => {
    const start = Math.max(0, times[p.first].s - lead);
    const next = pages[n + 1];
    let end = next ? Math.max(0, times[next.first].s - lead) : Math.max(lineEnd, times[p.last].e) + hold;
    if (nextLineStart !== null) end = Math.min(end, Math.max(0, nextLineStart - lead));
    return { ...p, start, end, lineId };
  });

const clamp01 = (v: number): number => (v < 0 ? 0 : v > 1 ? 1 : v);

/** Opacity of the whole page at time t: fades in from start, out before end. */
export const pageOpacity = (p: { start: number; end: number }, t: number, fade: number): number =>
  Math.min(clamp01((t - p.start) / fade), clamp01((p.end - t) / fade));

/** Word opacity: dimmed until spoken, then ramps to full over `ramp` centred on its start. */
export const wordOpacity = (w: WordTime, t: number, dim: number, ramp: number): number =>
  dim + (1 - dim) * clamp01((t - (w.s - ramp / 2)) / ramp);
