import type { Aspect } from "./timeline.ts";

export type CaptionType = {
  family: string;
  weight: number;
  fill: string;
  stroke_color: string;
  size: { portrait: number; portrait_min: number; landscape: number; landscape_min: number };
  stroke_px: number;
  shadow: [number, number, number];
  line_height: number;
  slab: { pad: [number, number]; radius: number; tilt_deg: number; scale: number; text: string };
};

export type FaceType = { family: string; weight: number; size?: { portrait: number; landscape: number } };

export type PlaneTokens = { parallax: number; haze: number; blur: number; darken?: number };

export type Timing = {
  stamp_in: number;
  stamp_from_scale: number;
  peel_out: number;
  ink_wipe: number;
  whip: number;
  snap_zoom: number;
  snap_zoom_scale: number;
  shake: number;
  shake_px: number;
  flash: number;
  [k: string]: unknown;
};

export type Layout = {
  card_band?: [number, number];
  caption_band: [number, number];
  caption_max_w: number;
  caption_ink_x?: [number, number];
  rail_ink_x_max?: number;
  rail_from_y?: number;
};

export type SafeZone = { top: number; bottom: number; left: number; right: number };

export type Deadprint = {
  version: string;
  color: {
    paper: string;
    paper_shade: string;
    ink: string;
    ink_soft: string;
    semantic: Record<string, string>;
    character_palette: { eye_white: string; tongue: string };
  };
  character: { line_u: Record<string, number>; shadow: { part_mult: number; contact_mult: number } };
  planes: Record<"sky" | "far" | "mid" | "stage" | "fg", PlaneTokens>;
  fx: { grain: number; vignette: number };
  type: { caption: CaptionType; card: Required<FaceType>; card_header: FaceType; number: FaceType };
  layout: { portrait: Layout; landscape: Layout };
  mg: { radius: { card: number; chip: number }; stroke: number; shadow: [number, number]; tilt_max_deg: number; header_h: number };
  timing_f: Timing;
  steps: { character: number; bg_idle: number; camera: number; print: number };
};

export type ToonStyle = {
  safe_zone: SafeZone;
  canvases: { portrait: { width: number; height: number }; landscape: { width: number; height: number; safe_zone: SafeZone } };
  deadprint: Deadprint;
};

export type ToonTokens = {
  dp: Deadprint;
  color: (name: string) => string;
  preset: (aspect: Aspect) => "portrait" | "landscape";
  layout: (aspect: Aspect) => Layout;
  safeZone: (aspect: Aspect) => SafeZone;
};

const presetOf = (aspect: Aspect): "portrait" | "landscape" => (aspect === "9x16" ? "portrait" : "landscape");

export const toonTokens = (style: ToonStyle): ToonTokens => {
  const dp = style.deadprint;
  const named: Record<string, string> = {
    paper: dp.color.paper,
    paper_shade: dp.color.paper_shade,
    ink: dp.color.ink,
    ink_soft: dp.color.ink_soft,
    eye_white: dp.color.character_palette.eye_white,
    tongue: dp.color.character_palette.tongue,
    ...dp.color.semantic,
  };
  return {
    dp,
    color: (name) => {
      const c = named[name];
      if (!c) throw new Error(`unknown colour token ${name}`);
      return c;
    },
    preset: presetOf,
    layout: (aspect) => dp.layout[presetOf(aspect)],
    safeZone: (aspect) => (aspect === "9x16" ? style.safe_zone : style.canvases.landscape.safe_zone),
  };
};

const channels = (hex: string): number[] => [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16));

export const mixHex = (a: string, b: string, t: number): string => {
  const ca = channels(a);
  const cb = channels(b);
  return (
    "#" +
    ca
      .map((v, i) => Math.round(v + (cb[i] - v) * t))
      .map((v) => v.toString(16).padStart(2, "0").toUpperCase())
      .join("")
  );
};
