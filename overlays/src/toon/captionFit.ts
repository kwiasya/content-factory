import { hitFaces } from "./cardLayout.ts";
import type { FaceBox } from "./faceBoxes.ts";
import type { Aspect } from "./timeline.ts";
import type { CaptionType, ToonTokens } from "./tokens.ts";

export type Measure = (text: string, sizePx: number) => number;

export type CaptionBand = {
  width: number;
  band: [number, number];
  maxW: number;
  inkX: [number, number];
  rail: { fromY: number; xMax: number } | null;
  clear: number;
  focus: [number, number] | null;
};

export type CaptionPart = { text: string; key: boolean; x: number; w: number; size: number };
export type CaptionLine = { top: number; parts: CaptionPart[] };
export type InkBox = { x0: number; y0: number; x1: number; y1: number };
export type CaptionFit = {
  size: number;
  lineHeight: number;
  lines: CaptionLine[];
  slab: { padX: number; padY: number; h: number };
  ink: InkBox[];
};

export const need = (v: number | undefined, key: string, aspect: Aspect): number => {
  if (v === undefined) throw new Error(`cf-toon: no layout.portrait.${key} for ${aspect}`);
  return v;
};

export const captionBand = (tokens: ToonTokens, aspect: Aspect, width: number): CaptionBand => {
  const layout = tokens.layout(aspect);
  const clear = tokens.dp.layout.caption_face_clear_px;
  if (aspect === "9x16") {
    return {
      width,
      band: layout.caption_band,
      maxW: layout.caption_max_w,
      inkX: layout.caption_ink_x as [number, number],
      rail: { fromY: need(layout.rail_from_y, "rail_from_y", aspect), xMax: need(layout.rail_ink_x_max, "rail_ink_x_max", aspect) },
      clear,
      focus: [need(layout.focus_y, "focus_y", aspect), need(layout.focus_tol, "focus_tol", aspect)],
    };
  }
  const safe = tokens.safeZone(aspect);
  return { width, band: layout.caption_band, maxW: layout.caption_max_w, inkX: [safe.left, width - safe.right], rail: null, clear, focus: null };
};

export type Piece = { text: string; key: boolean };

export type KeyedCaption = { id: string; text: string; lines: string[]; key_span: [number, number] };

export const captionPieces = (c: KeyedCaption): Piece[][] => {
  const chars = Array.from(c.text);
  const span = c.key_span;
  if (!Array.isArray(span) || span.length !== 2 || !span.every(Number.isInteger))
    throw new Error(`caption ${c.id}: key_span must be [start, end]`);
  const [ks, ke] = span;
  if (ks < 0 || ke > chars.length || ks >= ke) throw new Error(`caption ${c.id}: key_span [${ks}, ${ke}] is empty or outside its ${chars.length} characters`);
  let cursor = 0;
  let placed = false;
  const out = c.lines.map((line) => {
    const lc = Array.from(line);
    while (cursor < chars.length && chars.slice(cursor, cursor + lc.length).join("") !== line) cursor++;
    if (cursor >= chars.length) throw new Error(`caption ${c.id}: line ${JSON.stringify(line)} is not in its text`);
    const ls = cursor;
    const le = ls + lc.length;
    cursor = le;
    if (ke <= ls || ks >= le) return [{ text: line, key: false }];
    if (ks < ls || ke > le) throw new Error(`caption ${c.id}: key_span [${ks}, ${ke}] crosses a line break`);
    placed = true;
    return [
      { text: lc.slice(0, ks - ls).join(""), key: false },
      { text: lc.slice(ks - ls, ke - ls).join(""), key: true },
      { text: lc.slice(ke - ls).join(""), key: false },
    ].filter((p) => p.text.length > 0);
  });
  if (!placed) throw new Error(`caption ${c.id}: key_span [${ks}, ${ke}] falls between its lines`);
  return out;
};

const layoutAt = (
  lines: Piece[][],
  measure: Measure,
  b: CaptionBand,
  t: CaptionType,
  size: number,
  loose = false,
): CaptionFit | null => {
  const lh = size * t.line_height;
  const textH = lines.length * lh;
  if (!loose && textH > b.band[1] - b.band[0]) return null;
  const keySize = size * t.slab.scale;
  const [padX, padY] = t.slab.pad;
  const slabH = keySize * t.line_height + 2 * padY;
  const stroke = t.stroke_px;
  const [sx, sy] = t.shadow;
  const tilt = (Math.abs(t.slab.tilt_deg) * Math.PI) / 180;
  const y0 = (b.band[0] + b.band[1]) / 2 - textH / 2;
  const out: CaptionLine[] = [];
  const ink: InkBox[] = [];
  for (let i = 0; i < lines.length; i++) {
    const pieces = lines[i];
    const widths = pieces.map((p) => (p.key ? measure(p.text, keySize) + 2 * padX : measure(p.text, size)));
    const lineW = widths.reduce((a, w) => a + w, 0);
    if (!loose && lineW > b.maxW) return null;
    const top = y0 + i * lh;
    let x = b.width / 2 - lineW / 2;
    const parts: CaptionPart[] = pieces.map((p, j) => {
      const part = { text: p.text, key: p.key, x, w: widths[j], size: p.key ? keySize : size };
      x += widths[j];
      return part;
    });
    out.push({ top, parts });
    for (const p of parts) {
      if (p.key) {
        const cx = p.x + p.w / 2;
        const cy = top + lh / 2;
        const hw = (p.w / 2) * Math.cos(tilt) + (slabH / 2) * Math.sin(tilt);
        const hh = (p.w / 2) * Math.sin(tilt) + (slabH / 2) * Math.cos(tilt);
        ink.push({ x0: cx - hw, y0: cy - hh, x1: cx + hw + sx, y1: cy + hh + sy });
      } else {
        ink.push({ x0: p.x - stroke, y0: top - stroke, x1: p.x + p.w + stroke + sx, y1: top + lh + stroke + sy });
      }
    }
  }
  return { size, lineHeight: lh, lines: out, slab: { padX, padY, h: slabH }, ink };
};

const inBounds = (fit: CaptionFit, b: CaptionBand): boolean =>
  fit.ink.every((box) => box.x0 >= b.inkX[0] && box.x1 <= b.inkX[1] && !(b.rail && box.y1 >= b.rail.fromY && box.x1 > b.rail.xMax));

const faceHits = (fit: CaptionFit, faces: FaceBox[], clear: number): FaceBox[] =>
  fit.ink.flatMap((box) => hitFaces({ x: box.x0, y: box.y0, w: box.x1 - box.x0, h: box.y1 - box.y0 }, faces, clear));

const shifted = (fit: CaptionFit, dx: number): CaptionFit => ({
  ...fit,
  lines: fit.lines.map((l) => ({ ...l, parts: l.parts.map((p) => ({ ...p, x: p.x + dx })) })),
  ink: fit.ink.map((box) => ({ ...box, x0: box.x0 + dx, x1: box.x1 + dx })),
});

const names = (faces: FaceBox[]) => [...new Set(faces.map((f) => f.cast))].join(", ");

const SLIDE_PX = 8;

export const layoutCaption = (
  lines: Piece[][],
  measure: Measure,
  band: CaptionBand,
  t: CaptionType,
  size: number,
  loose = false,
): CaptionFit | null => layoutAt(lines, measure, band, t, size, loose);

export const placeInBand = (fit: CaptionFit, band: CaptionBand, faces: FaceBox[]): CaptionFit | null => {
  if (!inBounds(fit, band)) return null;
  const hits = faceHits(fit, faces, band.clear);
  if (!hits.length) return fit;
  if (band.focus) return null;
  const near = [...new Set(hits)];
  const mean = near.reduce((a, f) => a + f.box[0] + f.box[2] / 2, 0) / near.length;
  const away = mean > band.width / 2 ? -1 : 1;
  for (const dir of [away, -away]) {
    for (let dx = dir * SLIDE_PX; ; dx += dir * SLIDE_PX) {
      const moved = shifted(fit, dx);
      if (!inBounds(moved, band)) break;
      if (!faceHits(moved, faces, band.clear).length) return moved;
    }
  }
  return null;
};

export const fitCaption = (
  lines: Piece[][],
  measure: Measure,
  band: CaptionBand,
  t: CaptionType,
  aspect: Aspect,
  faces: FaceBox[] = [],
  id = "caption",
): CaptionFit => {
  const max = aspect === "9x16" ? t.size.portrait : t.size.landscape;
  const min = aspect === "9x16" ? t.size.portrait_min : t.size.landscape_min;
  const blocked: FaceBox[] = [];
  for (let size = max; size >= min; size -= 2) {
    const fit = layoutAt(lines, measure, band, t, size);
    if (!fit || !inBounds(fit, band)) continue;
    const hits = faceHits(fit, faces, band.clear);
    if (!hits.length) return fit;
    if (band.focus) {
      const shots = [...new Set(hits.map((f) => f.shot))].join(", ");
      throw new Error(`caption ${id} (${aspect}): covers the face of ${names(hits)} in ${shots}; reframe (focus_y ${band.focus[0]} ± ${band.focus[1]})`);
    }
    blocked.push(...hits);
    const near = [...new Set(hits)];
    const mean = near.reduce((a, f) => a + f.box[0] + f.box[2] / 2, 0) / near.length;
    const away = mean > band.width / 2 ? -1 : 1;
    for (const dir of [away, -away]) {
      for (let dx = dir * SLIDE_PX; ; dx += dir * SLIDE_PX) {
        const moved = shifted(fit, dx);
        if (!inBounds(moved, band)) break;
        const again = faceHits(moved, faces, band.clear);
        if (!again.length) return moved;
        blocked.push(...again);
      }
    }
  }
  if (blocked.length) throw new Error(`caption ${id} (${aspect}): no place in the band clears ${names(blocked)}; move the camera so the faces sit higher`);
  throw new Error(`caption ${id} does not fit the ${aspect} caption band at the minimum size`);
};
