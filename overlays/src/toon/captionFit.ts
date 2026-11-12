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

const splitKey = (line: string, key: string): { text: string; key: boolean }[] => {
  const m = new RegExp(`(^|\\s)(${key.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")})(?=\\s|$)`).exec(line);
  if (!m) return [{ text: line, key: false }];
  const start = m.index + m[1].length;
  const end = start + key.length;
  return [
    { text: line.slice(0, start), key: false },
    { text: line.slice(start, end), key: true },
    { text: line.slice(end), key: false },
  ].filter((p) => p.text.length > 0);
};

const layoutAt = (
  lines: string[],
  key: string,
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
  let keyUsed = false;
  const out: CaptionLine[] = [];
  const ink: InkBox[] = [];
  for (let i = 0; i < lines.length; i++) {
    const pieces = keyUsed ? [{ text: lines[i], key: false }] : splitKey(lines[i], key);
    if (pieces.some((p) => p.key)) keyUsed = true;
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
  lines: string[],
  key: string,
  measure: Measure,
  band: CaptionBand,
  t: CaptionType,
  aspect: Aspect,
): CaptionFit | null => {
  const max = aspect === "9x16" ? t.size.portrait : t.size.landscape;
  const min = aspect === "9x16" ? t.size.portrait_min : t.size.landscape_min;
  for (let size = max; size >= min; size -= 2) {
    const fit = layoutAt(lines, key, measure, band, t, size);
    if (fit) return fit;
  }
  return null;
};
