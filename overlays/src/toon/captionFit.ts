import type { Aspect } from "./timeline.ts";
import type { CaptionType, ToonTokens } from "./tokens.ts";

export type Measure = (text: string, sizePx: number) => number;

export type CaptionBand = {
  width: number;
  band: [number, number];
  maxW: number;
  inkX: [number, number];
  rail: { fromY: number; xMax: number } | null;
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

export const captionBand = (tokens: ToonTokens, aspect: Aspect, width: number): CaptionBand => {
  const layout = tokens.layout(aspect);
  if (aspect === "9x16") {
    return {
      width,
      band: layout.caption_band,
      maxW: layout.caption_max_w,
      inkX: layout.caption_ink_x as [number, number],
      rail: { fromY: layout.rail_from_y as number, xMax: layout.rail_ink_x_max as number },
    };
  }
  const safe = tokens.safeZone(aspect);
  return { width, band: layout.caption_band, maxW: layout.caption_max_w, inkX: [safe.left, width - safe.right], rail: null };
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
): CaptionFit | null => {
  const lh = size * t.line_height;
  const textH = lines.length * lh;
  if (textH > b.band[1] - b.band[0]) return null;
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
    if (lineW > b.maxW) return null;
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
  for (const box of ink) {
    if (box.x0 < b.inkX[0] || box.x1 > b.inkX[1]) return null;
    if (b.rail && box.y1 >= b.rail.fromY && box.x1 > b.rail.xMax) return null;
  }
  return { size, lineHeight: lh, lines: out, slab: { padX, padY, h: slabH }, ink };
};

export const fitCaption = (
  lines: Piece[][],
  measure: Measure,
  band: CaptionBand,
  t: CaptionType,
  aspect: Aspect,
): CaptionFit | null => {
  const max = aspect === "9x16" ? t.size.portrait : t.size.landscape;
  const min = aspect === "9x16" ? t.size.portrait_min : t.size.landscape_min;
  for (let size = max; size >= min; size -= 2) {
    const fit = layoutAt(lines, measure, band, t, size);
    if (fit) return fit;
  }
  return null;
};
