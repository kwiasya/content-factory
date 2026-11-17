// GameLong: the 16:9 long video in the Marker style (formats/game-mechanics-short, style.json long_16x9).
// Two shapes live here:
//  - the SOURCE files the writer and the motion instances write (cues/chNN-<lang>.json, gamelong-chapter/1),
//    where every time is a word key (keys.ts), never a literal second;
//  - the resolved PROPS the composition draws (seconds and frames on the VO clock), built by
//    build.ts buildLongProps (gamelong.mjs props).
import type { Anchor, Cue, KeepOut, L10n, Lang, QuoteCard, Vo } from "../gameshort/types.ts";

/** A time on the VO clock named by words (keys.ts): `"c03.l02"`, `"c03.l02$"`, `"c03.l02@Real"`,
 * `"c03.l02@Real#2~e+0.3"`, or the object form. */
export type KeyObj = { line: string; word?: string | number; nth?: number; edge?: "s" | "e"; at?: "start" | "end"; dt?: number };
export type Key = string | KeyObj;

// ---------- source (gamelong-chapter/1) ----------

export type SrcMoveKey = { at: Key; x?: number; y?: number; zoom?: number };

export type SrcShot = {
  id: string;
  /** Where the shot starts (the first shot of a chapter starts at the chapter's start whatever this says). */
  from: Key;
  /** Video-folder path of the plate: `plates/shots/<id>.mp4` (or .png/.jpg for a still moved in Remotion), or null
   * for a Remotion-only shot (diagram on black). */
  plate?: string | null;
  /** How a video plate fits the shot: `rate` (default; playback rate = plate frames / shot frames, within
   * style.json long_16x9.plate.rate_tolerance), `trim` (1×, the plate must be at least as long; the rest is cut). */
  fit?: "rate" | "trim";
  /** Darken the plate (0..1), e.g. under a diagram or a quote. */
  dim?: number;
  /** A still's camera: centre (layout px of the 1920×1080 image) and zoom at keys, eased between them. Values not
   * given are carried from the key before (first key defaults: 960, 540, 1). */
  move?: SrcMoveKey[];
  /** Static anchors of this shot in layout px (a diagram shot or a still; on a still they move with `move`). */
  anchors?: Record<string, { x: number; y: number }>;
};

export type SrcCue = Omit<Cue, "at" | "until" | "steps"> & {
  at: Key;
  until: Key;
  /** The shot whose anchor this is; default: the shot `at` falls in. */
  shot?: string;
  steps?: { at: Key; label: L10n }[];
};

export type SrcQuote = Omit<QuoteCard, "from" | "to"> & { from?: Key; to?: Key };

export type SrcTick = { at: Key; label: L10n; sub?: L10n | null; x?: number; year?: number };

export type SrcDiagram =
  | { kind: "timeline"; id: string; shot?: string; from: Key; until: Key; y?: number; x?: [number, number]; range?: [number, number]; ticks: SrcTick[] }
  | { kind: "rename"; id: string; shot?: string; from: Key; swap: Key; until: Key; x: number; y: number; a: L10n; b: L10n }
  | { kind: "strike"; id: string; shot?: string; from: Key; strike: Key; until: Key; x: number; y: number; text: L10n }
  | { kind: "path"; id: string; shot?: string; from: Key; until: Key; d?: string; points?: [number, number][]; closed?: boolean; color?: "marker" | "white"; draw_s?: number };

export type ChapterFile = {
  schema: "gamelong-chapter/1";
  chapter: number;
  shots: SrcShot[];
  cues?: SrcCue[];
  quotes?: SrcQuote[];
  diagrams?: SrcDiagram[];
  /** VO line ids that get no bottom caption (quote lines never get one). */
  noCaption?: string[];
  /** Last chapter only: the cut to black (default: its last word's end + 1 s); the tail follows. */
  end?: Key;
};

// ---------- resolved props ----------

export type PlateRef = { src: string; kind: "video" | "image"; frames?: number | null; rate?: number | null };

export type Shot = {
  id: string;
  chapter: number;
  /** Frames on the video clock, `to_f` exclusive. */
  from_f: number;
  to_f: number;
  plate: PlateRef | null;
  dim: number;
  /** A still's camera per key: [frame, x, y, zoom] (eased in-out between keys, held past the ends). */
  move: [number, number, number, number][] | null;
};

export type Tick = { at: number; label: L10n; sub: L10n | null; x: number };

export type Diagram =
  | { kind: "timeline"; id: string; from: number; until: number; y: number; x: [number, number]; ticks: Tick[] }
  | { kind: "rename"; id: string; from: number; swap: number; until: number; x: number; y: number; a: L10n; b: L10n }
  | { kind: "strike"; id: string; from: number; strike: number; until: number; x: number; y: number; text: L10n }
  | { kind: "path"; id: string; from: number; until: number; d: string; color: "marker" | "white"; draw_s: number };

export type Chapter = { n: number; from_f: number; to_f: number };

export type GameLongProps = {
  lang: Lang;
  durationInFrames: number;
  /** The VO the captions and quotes are built from (one language). */
  vo: Vo;
  /** Studio/preview only: the voice track as a public path. Sections render video only. */
  audio: string | null;
  /** Chapters on the clock, `to_f` exclusive; consecutive. */
  chapters: Chapter[];
  /** Frames of the cuts between chapters: the centre of each dip to black. */
  dips: number[];
  /** From this frame the picture is black to the end (the tail). */
  blackFrom_f: number;
  shots: Shot[];
  /** Marker notes, GameShort's Cue with seconds; anchors are named `<shot>/<NAME>`. */
  cues: Cue[];
  anchors: Record<string, Anchor>;
  quotes: QuoteCard[];
  diagrams: Diagram[];
  keepOut: KeepOut[] | null;
  noCaption: string[] | null;
  /** Only cues living in these frames are checked (a section render); null checks all. */
  checkRange: [number, number] | null;
  /** true when the clock is the writer's estimate (vo-est-*.json): renders on it are provisional. */
  provisional: boolean;
  /** Which VO file the clock came from (for the record). */
  clock: string;
};
