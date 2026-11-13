import { planeTransform, type CameraState } from "./camera.ts";
import { need, type Measure } from "./captionFit.ts";
import type { FaceBox } from "./faceBoxes.ts";
import type { Aspect, Card } from "./timeline.ts";
import type { CardLayout, PlaneTokens, ToonTokens } from "./tokens.ts";

export type Rect = { x: number; y: number; w: number; h: number };
export type CardMeasures = { header: Measure; body: Measure; mono: Measure; slam: Measure };
export type TextRun = { text: string; x: number; y: number; w: number; size: number; anchor: "start" | "middle" | "end" };
export type PlacedCard = {
  kind: Card["kind"];
  box: Rect;
  tilt: number;
  strip: number;
  header: TextRun[];
  lineH: number;
  icon: Rect | null;
  chip: TextRun | null;
  body: TextRun[];
  bodyLineH: number;
  foot: TextRun | null;
  number: TextRun | null;
  bounds: Rect;
};

type Frame = { width: number; height: number };

export const worldAnchor = (card: Card, cam: CameraState, size: Frame, locationSize: [number, number], stage: PlaneTokens): [number, number] | null => {
  if (card.anchor !== "world" || card.x === null || card.y === null) return null;
  const tr = planeTransform(cam, stage, size, [locationSize[0] / 2, locationSize[1] / 2]);
  return [card.x * tr.scale + tr.tx, card.y * tr.scale + tr.ty];
};
type Ctx = { card: Card; aspect: Aspect; frame: Frame; tokens: ToonTokens; m: CardMeasures; faces: FaceBox[]; anchor: [number, number] | null };

const range = (max: number, min: number): number[] => {
  const out: number[] = [];
  for (let s = max; s >= min; s -= 2) out.push(s);
  return out;
};

const sizes = (t: { size?: { portrait: number; landscape: number; portrait_min?: number; landscape_min?: number } }, aspect: Aspect): [number, number] => {
  const s = t.size;
  if (!s) throw new Error("cf-toon: a card face has no size");
  return aspect === "9x16" ? [s.portrait, s.portrait_min ?? s.portrait] : [s.landscape, s.landscape_min ?? s.landscape];
};

export const wrap = (text: string, width: number, measure: Measure, size: number): string[] | null => {
  const lines: string[] = [];
  let cur = "";
  for (const word of text.split(" ")) {
    const next = cur ? `${cur} ${word}` : word;
    if (measure(next, size) <= width) cur = next;
    else {
      if (!cur || measure(word, size) > width) return null;
      lines.push(cur);
      cur = word;
    }
  }
  if (cur) lines.push(cur);
  return lines;
};

const breakChars = (text: string, max: number): string[] => {
  const lines: string[] = [];
  let cur = "";
  for (const word of text.split(" ")) {
    const next = cur ? `${cur} ${word}` : word;
    if (Array.from(next).length <= max || !cur) cur = next;
    else {
      lines.push(cur);
      cur = word;
    }
  }
  if (cur) lines.push(cur);
  return lines;
};

const rotatedBounds = (box: Rect, tilt: number, shadow: [number, number]): Rect => {
  const a = (tilt * Math.PI) / 180;
  const cos = Math.cos(a);
  const sin = Math.sin(a);
  const cx = box.x + box.w / 2;
  const cy = box.y + box.h / 2;
  const pts = [
    [box.x, box.y],
    [box.x + box.w + shadow[0], box.y],
    [box.x, box.y + box.h + shadow[1]],
    [box.x + box.w + shadow[0], box.y + box.h + shadow[1]],
  ].map(([x, y]) => [cx + (x - cx) * cos - (y - cy) * sin, cy + (x - cx) * sin + (y - cy) * cos]);
  const xs = pts.map((p) => p[0]);
  const ys = pts.map((p) => p[1]);
  const x0 = Math.min(...xs);
  const y0 = Math.min(...ys);
  return { x: x0, y: y0, w: Math.max(...xs) - x0, h: Math.max(...ys) - y0 };
};

export const hitFaces = (r: Rect, faces: FaceBox[], clear = 0): FaceBox[] =>
  faces.filter(({ box: [x, y, w, h] }) => r.x < x + w + clear && x - clear < r.x + r.w && r.y < y + h + clear && y - clear < r.y + r.h);

const casts = (faces: FaceBox[]) => [...new Set(faces.map((f) => f.cast))].join(", ");

const cardTokens = (c: Ctx): CardLayout => c.tokens.dp.mg.card[c.tokens.preset(c.aspect)];

const fitHeader = (c: Ctx, avail: number): TextRun => {
  const face = c.tokens.dp.type.card_header;
  const [max, min] = sizes(face, c.aspect);
  const stroke = face.stroke_px ?? 0;
  for (const size of range(max, min)) {
    const w = c.m.header(c.card.header, size) + stroke;
    if (w <= avail) return { text: c.card.header, x: 0, y: 0, w, size, anchor: "start" };
  }
  throw new Error(`card ${c.card.id} (${c.aspect}): header does not fit its strip at ${min} px`);
};

const place = (c: Ctx, box: Rect, tilt: number, positions: number[], what: string): { box: Rect; bounds: Rect } => {
  const shadow = c.tokens.dp.mg.shadow as unknown as [number, number];
  const blocked: FaceBox[] = [];
  for (const x of positions) {
    const b = { ...box, x };
    const bounds = rotatedBounds(b, tilt, shadow);
    const hits = hitFaces(bounds, c.faces, c.tokens.dp.layout.caption_face_clear_px);
    if (!hits.length) return { box: b, bounds };
    blocked.push(...hits);
  }
  throw new Error(`${what} ${c.card.id}: covers the face of ${casts(blocked)}; reframe`);
};

const screenPositions = (c: Ctx, w: number): number[] => {
  const cl = cardTokens(c);
  const layout = c.tokens.layout(c.aspect);
  return cl.x.map((p) => (p === "left" ? (layout.chip_x ?? 0) : p === "right" ? (cl.x_right ?? 0) : c.frame.width / 2 - w / 2));
};

const anchored = (c: Ctx, w: number, h: number): Rect | null =>
  c.card.anchor === "world" && c.anchor ? { x: c.anchor[0] - w / 2, y: c.anchor[1] - h / 2, w, h } : null;

const band = (c: Ctx): [number, number] => {
  const b = c.tokens.layout(c.aspect).card_band;
  if (!b) throw new Error(`cf-toon: no card_band for ${c.aspect}`);
  return b;
};

const finish = (c: Ctx, box: Rect, tilt: number, parts: Omit<PlacedCard, "kind" | "box" | "bounds" | "tilt">): PlacedCard => {
  const world = anchored(c, box.w, box.h);
  const placed = world ? place(c, world, tilt, [world.x], "card") : place(c, { ...box, y: band(c)[0] }, tilt, screenPositions(c, box.w), "card");
  return { kind: c.card.kind, ...placed, tilt, ...parts };
};

const ruleCard = (c: Ctx): PlacedCard => {
  const dp = c.tokens.dp;
  const cl = cardTokens(c);
  const { w, pad, header_h: strip } = cl;
  const gap = pad / 2;
  const iconH = Math.round(strip * dp.mg.card.icon_box.h);
  const iconW = Math.round(strip * dp.mg.card.icon_box.w);
  const icon = c.card.icon ? { x: pad, y: (strip - iconH) / 2, w: iconW, h: iconH } : null;
  const chipW = c.card.chip ? c.m.mono(c.card.chip, cl.chip_size) : 0;
  const chip: TextRun | null = c.card.chip ? { text: c.card.chip, x: w - pad, y: strip / 2, w: chipW, size: cl.chip_size, anchor: "end" } : null;
  const hx = pad + (icon ? iconW + gap : 0);
  const header = fitHeader(c, w - hx - pad - (chip ? chipW + gap : 0));
  const inner = w - 2 * pad;
  let cursor = strip + pad / 2;
  let number: TextRun | null = null;
  if (c.card.kind === "count") {
    const text = String(c.card.number ?? 0);
    const [bmax, bmin] = sizes(dp.type.card, c.aspect);
    const scale = dp.type.number.body_scale;
    const size = range(bmax * scale, bmin * scale).find((s) => c.m.mono(text, s) <= inner);
    if (size === undefined) throw new Error(`card ${c.card.id} (${c.aspect}): number does not fit at ${bmin * scale} px`);
    const lh = size * dp.type.card.line_height;
    number = { text, x: pad, y: cursor + lh / 2, w: c.m.mono(text, size), size, anchor: "start" };
    cursor += lh;
  }
  const footH = c.card.foot ? cl.foot_size : 0;
  const maxH = c.card.anchor === "world" ? Infinity : band(c)[1] - band(c)[0] - dp.mg.shadow[1];
  const [max, min] = sizes(dp.type.card, c.aspect);
  let body: TextRun[] = [];
  let bodyLineH = 0;
  if (c.card.body) {
    let found = false;
    for (const size of range(max, min)) {
      const lines = wrap(c.card.body, inner, c.m.body, size);
      if (!lines || lines.length > cl.body_max_lines) continue;
      const lh = size * dp.type.card.line_height;
      if (cursor + lines.length * lh + footH + pad / 2 > maxH) continue;
      body = lines.map((text, i) => ({ text, x: pad, y: cursor + lh * (i + 0.5), w: c.m.body(text, size), size, anchor: "start" }));
      bodyLineH = lh;
      cursor += lines.length * lh;
      found = true;
      break;
    }
    if (!found) throw new Error(`card ${c.card.id} (${c.aspect}): body does not fit ${cl.body_max_lines} lines in its band at ${min} px`);
  }
  const foot: TextRun | null = c.card.foot
    ? { text: c.card.foot, x: w - pad, y: cursor + footH / 2, w: c.m.mono(c.card.foot, cl.foot_size), size: cl.foot_size, anchor: "end" }
    : null;
  const h = cursor + footH + pad / 2;
  if (h > maxH) throw new Error(`card ${c.card.id} (${c.aspect}): does not fit its band`);
  return finish(c, { x: 0, y: 0, w, h }, cl.tilt_deg, {
    strip,
    header: [{ ...header, x: hx, y: strip / 2 }],
    lineH: strip,
    icon,
    chip,
    body,
    bodyLineH,
    foot,
    number,
  });
};

const labelCard = (c: Ctx): PlacedCard => {
  const cl = cardTokens(c);
  const header = fitHeader(c, cl.w - 2 * cl.pad);
  const w = header.w + 2 * cl.pad;
  return finish(c, { x: 0, y: 0, w, h: cl.header_h }, cl.tilt_deg, {
    strip: cl.header_h,
    header: [{ ...header, x: w / 2, y: cl.header_h / 2, anchor: "middle" }],
    lineH: cl.header_h,
    icon: null,
    chip: null,
    body: [],
    bodyLineH: 0,
    foot: null,
    number: null,
  });
};

const titleCard = (c: Ctx): PlacedCard => {
  const dp = c.tokens.dp;
  const slam = dp.type.slam;
  const preset = c.tokens.preset(c.aspect);
  const cl = cardTokens(c);
  const fit = slam.fit_width[preset];
  const [sx, sy] = slam.shadow;
  const shadow: [number, number] = [sx, sy];
  const tilt = slam.tilt_deg;
  const lines = breakChars(c.card.header, slam.max_chars_line[preset]);
  const [max, min] = sizes(slam, c.aspect);
  let top = 0;
  let chip: TextRun | null = null;
  if (c.card.chip) {
    const ch = cl.chip_size * dp.mg.card.chip_line_height;
    chip = { text: c.card.chip, x: cl.pad / 2, y: ch / 2, w: c.m.mono(c.card.chip, cl.chip_size), size: cl.chip_size, anchor: "start" };
    top += ch + cl.pad / 2;
  }
  let sub: { s: number; ls: string[] } | null = null;
  const stroke = dp.type.card_header.stroke_px ?? 0;
  if (c.card.body) {
    const [bmax, bmin] = sizes(dp.type.card, c.aspect);
    const found = range(bmax, bmin)
      .map((s) => ({ s, ls: wrap(c.card.body as string, fit - stroke, c.m.body, s) }))
      .find((x) => x.ls && x.ls.length <= cl.body_max_lines);
    if (!found || !found.ls) throw new Error(`card ${c.card.id} (${c.aspect}): body does not fit ${cl.body_max_lines} lines at ${bmin} px`);
    sub = { s: found.s, ls: found.ls };
  }
  const bodyLineH = sub ? sub.s * dp.type.card.line_height : 0;
  const world = c.card.anchor === "world" && c.anchor !== null;
  const portrait = !world && c.aspect === "9x16";
  const layout = c.tokens.layout(c.aspect);
  const regionEnd = portrait ? need(layout.focus_y, "focus_y", c.aspect) - need(layout.focus_tol, "focus_tol", c.aspect) : Infinity;
  let widthFits = false;
  for (const size of range(max, min)) {
    if (Math.max(...lines.map((l) => c.m.slam(l, size))) + slam.stroke_px + sx > fit) continue;
    widthFits = true;
    const lh = size * slam.line_height;
    const header = lines.map((text, i) => ({ text, x: slam.stroke_px / 2, y: top + lh * (i + 0.5), w: c.m.slam(text, size), size, anchor: "start" as const }));
    let cursor = top + lines.length * lh;
    let body: TextRun[] = [];
    if (sub) {
      cursor += cl.pad / 2;
      const at = cursor;
      body = sub.ls.map((text, i) => ({ text, x: stroke / 2, y: at + bodyLineH * (i + 0.5), w: c.m.body(text, sub.s), size: sub.s, anchor: "start" }));
      cursor += sub.ls.length * bodyLineH;
    }
    const w = Math.max(...header.map((r) => r.w + slam.stroke_px), ...body.map((r) => r.w), chip ? chip.w + cl.pad : 0);
    const h = cursor;
    const probe = rotatedBounds({ x: 0, y: 0, w, h }, tilt, shadow);
    const anchoredBox = anchored(c, w, h);
    let x: number;
    let y: number;
    if (anchoredBox) {
      x = anchoredBox.x;
      y = anchoredBox.y;
    } else if (c.aspect === "9x16") {
      const [b0, b1] = band(c);
      x = c.frame.width / 2 - w / 2;
      y = Math.max(b0 - probe.y, (b0 + b1) / 2 - h / 2);
    } else {
      const safe = c.tokens.safeZone(c.aspect);
      x = safe.left - probe.x;
      y = safe.top - probe.y;
    }
    const box = { x, y, w, h };
    const bounds = rotatedBounds(box, tilt, shadow);
    if (portrait && bounds.y + bounds.h > regionEnd) continue;
    const hits = hitFaces(bounds, c.faces, dp.layout.caption_face_clear_px);
    if (hits.length) throw new Error(`card ${c.card.id}: covers the face of ${casts(hits)}; reframe`);
    return { kind: "title", box, bounds, tilt, strip: 0, header, lineH: lh, icon: null, chip, body, bodyLineH, foot: null, number: null };
  }
  if (widthFits) throw new Error(`card ${c.card.id} (${c.aspect}): title too tall for 9:16; shorten the slam or the sub-line`);
  throw new Error(`card ${c.card.id} (${c.aspect}): slam words do not fit ${fit} px at ${min} px`);
};

export const layoutCard = (
  card: Card,
  aspect: Aspect,
  frame: Frame,
  tokens: ToonTokens,
  m: CardMeasures,
  faces: FaceBox[],
  anchor: [number, number] | null,
): PlacedCard => {
  const c: Ctx = { card, aspect, frame, tokens, m, faces, anchor };
  if (card.kind === "title") return titleCard(c);
  if (card.kind === "label") return labelCard(c);
  return ruleCard(c);
};

export const countAt = (target: number | string, f: number, dur_f: number, tick: number): string => {
  const s = String(target);
  const digits = s.replace(/[^0-9]/g, "");
  const total = Number(digits);
  const ticks = Math.max(1, Math.floor(dur_f / 2 / tick));
  const k = Math.min(ticks, Math.floor(Math.max(0, f) / tick));
  const v = String(Math.round((total * k) / ticks)).padStart(digits.length, "0");
  let i = v.length - 1;
  let out = "";
  for (let j = s.length - 1; j >= 0; j--) out = (/[0-9]/.test(s[j]) ? v[i--] : s[j]) + out;
  return out;
};
