import { layoutCaption, placeInBand, type CaptionBand, type CaptionFit, type Measure, type Piece } from "./captionFit.ts";
import type { FaceBox } from "./faceBoxes.ts";
import type { CaptionType } from "./tokens.ts";

export type TimedWord = { w: string; at_f: number };

export type VisiblePrefix = { words: string[]; key: number };

const SIZE_MAX = 64;
const SIZE_MIN = 36;
const MAX_LINES = 4;

export const visiblePrefix = (words: TimedWord[], f: number): VisiblePrefix | null => {
  const shown = words.filter((word) => word.at_f <= f);
  if (!shown.length) return null;
  return { words: shown.map((word) => word.w), key: shown.length - 1 };
};

const pieceWidth = (p: Piece, measure: Measure, size: number, t: CaptionType): number =>
  p.key ? measure(p.text, size * t.slab.scale) + 2 * t.slab.pad[0] : measure(p.text, size);

const piecesOf = (words: string[], idxs: number[], key: number): Piece[] => {
  const parts: Piece[] = [];
  idxs.forEach((i, j) => {
    const isKey = i === key;
    if (j > 0 && isKey) {
      parts[parts.length - 1].text += " ";
      parts.push({ text: words[i], key: true });
    } else {
      parts.push({ text: j > 0 ? ` ${words[i]}` : words[i], key: isKey });
    }
  });
  return parts;
};

const wrapWords = (
  words: string[],
  key: number,
  measure: Measure,
  size: number,
  t: CaptionType,
  maxW: number,
  strict: boolean,
): Piece[][] | null => {
  const width = (idxs: number[]) => piecesOf(words, idxs, key).reduce((sum, p) => sum + pieceWidth(p, measure, size, t), 0);
  const lines: number[][] = [];
  let cur: number[] = [];
  for (let i = 0; i < words.length; i++) {
    const next = [...cur, i];
    const lastLine = lines.length + 1 >= MAX_LINES;
    if (!cur.length) {
      if (strict && width([i]) > maxW) return null;
      cur = [i];
      continue;
    }
    if (width(next) <= maxW || (!strict && lastLine)) {
      cur = next;
      continue;
    }
    if (strict && lastLine) return null;
    lines.push(cur);
    cur = [i];
    if (strict && width(cur) > maxW) return null;
  }
  if (cur.length) lines.push(cur);
  if (lines.length > MAX_LINES) return null;
  return lines.map((idxs) => piecesOf(words, idxs, key));
};

export const fitLineSub = (
  words: string[],
  key: number,
  measure: Measure,
  band: CaptionBand,
  t: CaptionType,
  faces: FaceBox[] = [],
): CaptionFit | null => {
  if (!words.length || key < 0 || key >= words.length) return null;
  const open: CaptionBand = { ...band, focus: null };
  let inside: CaptionFit | null = null;
  for (let size = SIZE_MAX; size >= SIZE_MIN; size -= 2) {
    const lines = wrapWords(words, key, measure, size, t, open.maxW, true);
    if (!lines) continue;
    const laid = layoutCaption(lines, measure, open, t, size);
    if (!laid) continue;
    if (!inside) inside = laid;
    const placed = placeInBand(laid, open, faces);
    if (placed) return placed;
  }
  if (inside) return inside;
  const lines = wrapWords(words, key, measure, SIZE_MAX, t, open.maxW, false);
  return lines ? layoutCaption(lines, measure, open, t, SIZE_MAX, true) : null;
};

// Reserve the final sentence before revealing its words. Every word reserves
// its highlighted width, so neither wrapping nor font size changes mid-line.
export const fitBuildSub = (
  words: string[], key: number, measure: Measure, band: CaptionBand,
  t: CaptionType, faces: FaceBox[] = [],
): CaptionFit | null => {
  if (!words.length || key < 0 || key >= words.length) return null;
  const open = { ...band, focus: null };
  for (let size = 64; size >= 40; size -= 2) {
    const lines: Piece[][] = [[]];
    let width = 0;
    for (const word of words) {
      const p = { text: word, key: true };
      const w = pieceWidth(p, measure, size, t);
      if (width && width + w > open.maxW) { lines.push([]); width = 0; }
      lines[lines.length - 1].push(p);
      width += w;
    }
    const fit = layoutCaption(lines, measure, open, t, size);
    if (!fit) continue;
    const placed = placeInBand(fit, open, faces) ?? fit;
    let i = 0;
    return {
      ...placed,
      lines: placed.lines.map((line) => ({ ...line, parts: line.parts.flatMap((p) => {
        const index = i++;
        if (index > key) return [];
        return [{ ...p, key: index === key, x: p.x + (index === key ? 0 : placed.slab.padX) }];
      }) })),
    };
  }
  return null;
};
