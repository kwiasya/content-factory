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

export type SizeRange = { portrait: number; landscape: number; portrait_min?: number; landscape_min?: number };

export type FaceType = { family: string; weight: number; size?: SizeRange };

export type HeaderType = FaceType & { fill?: string; stroke_color?: string; stroke_px?: number };

export type SlamType = {
  family: string;
  weight: number;
  max_words: number;
  max_lines: number;
  max_chars_line: { portrait: number; landscape: number };
  size: Required<SizeRange>;
  stroke_px: number;
  shadow: [number, number, number];
  fit_width: { portrait: number; landscape: number };
  tilt_deg: number;
  line_height: number;
};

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
  counter_tick: number;
  anticipation: number;
  overshoot: number;
  pose_move: number;
  anticipation_amt: number;
  overshoot_amt: number;
  blink: number;
  blink_gap: [number, number];
  breath_pct: number;
  breath_period: number;
  push_pct: [number, number];
  [k: string]: unknown;
};

export type Layout = {
  card_band?: [number, number];
  caption_band: [number, number];
  caption_max_w: number;
  caption_ink_x?: [number, number];
  rail_ink_x_max?: number;
  rail_from_y?: number;
  focus_y?: number;
  focus_tol?: number;
  chip_x?: number;
  chip_bottom_y?: number;
  panel_gutter?: number;
};

export type CardLayout = {
  w: number;
  x: ("left" | "right" | "center")[];
  x_right?: number;
  pad: number;
  header_h: number;
  body_max_lines: number;
  chip_size: number;
  foot_size: number;
  tilt_deg: number;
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
    cast_inks: string[];
    cast_ink_names: string[];
    cast_dark_mix: number;
    character_palette: { eye_white: string; tongue: string };
  };
  character: {
    line_u: Record<string, number>;
    shadow: { part_mult: number; contact_mult: number; offset_u: number; contact_u: [number, number]; hand_shade: number };
    face_margin_u: number;
    mouth_max_w_u: number;
    mouths: { lip_sync: string[]; acting: string[] };
    sets: { brows: string[]; eyes: string[]; hands: string[]; gaze: string[] };
    hand_styles: string[];
    idle: { rot_max_deg: number; shift_max_u: number };
  };
  planes: Record<"sky" | "far" | "mid" | "stage" | "fg", PlaneTokens> & { ground_overlap_max_px: number };
  camera: { keys_max: number; zoom: [number, number]; travel_min: { zoom_pct: number; pan_px: number } };
  ambient: {
    entries_max: number;
    nodes_max: number;
    sway_deg_max: number;
    drift: { wobble_period_f: [number, number]; twinkle_period_f: number };
    flock: { stagger_f: number; bob_period_f: number };
  };
  splash: {
    halftone_dot: number;
    halftone_angle: number;
    halftone_dot_ratio: number;
    halftone_opacity: number;
    halftone_ink_mix: number;
    rim_u: number;
    misregister_px: number;
    misregister_y: number;
    rim_ink: string;
  };
  fx: { grain: number; vignette: number; grain_freq: number; grain_octaves: number; vignette_inner: number };
  wipe: { waves: number; amp_w: number; ink: string };
  flash: { multiply: number };
  whip: { travel_w: number; streaks: number; streak_ink: string; streak_opacity: number; streak_h_px: [number, number] };
  panel: { ease: string; chip_pad: [number, number] };
  burst: {
    rays: number;
    rings: [number, number, number][];
    speed_lines: number;
    speed_opacity: number;
    sparkles: number;
    core_r: number;
    ring_cell: number;
    sparkle_stroke: number;
    speed_r: { from: number; jitter: number; to: number };
    ray_tint: number;
    core_tint: number;
    ring_opacity: number;
  };
  type: {
    caption: CaptionType;
    slam: SlamType;
    card: Required<FaceType> & { line_height: number };
    card_header: HeaderType;
    number: FaceType & { body_scale: number };
  };
  layout: { portrait: Layout; landscape: Layout; caption_face_clear_px: number };
  mg: {
    radius: { card: number; chip: number; pill: number };
    stroke: number;
    shadow: [number, number];
    tilt_max_deg: number;
    ring_stroke: number;
    card: {
      portrait: CardLayout;
      landscape: CardLayout;
      chip_max_chars: number;
      label_max_words: number;
      icon_box: { w: number; h: number };
      chip_line_height: number;
    };
  };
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
