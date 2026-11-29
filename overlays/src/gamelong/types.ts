// GameLong: the 16:9 long video in the Marker style (formats/game-mechanics-short, style.json long_16x9).
// Two shapes live here:
//  - the SOURCE files the writer and the motion instances write (cues/chNN-<lang>.json, gamelong-chapter/1),
//    where every time is a word key (keys.ts), never a literal second;
//  - the resolved PROPS the composition draws (seconds and frames on the VO clock), built by
//    build.ts buildLongProps (gamelong.mjs props).
import type { Anchor, Cue, KeepOut, L10n, Lang, QuoteCard, Vo } from "../gameshort/types.ts";

/** A time on the VO clock named by words (keys.ts): `"c03.l02"`, `"c03.l02$"`, `"c03.l02@Real"`,
 * `"c03.l02@Real#2~e+0.3"`, or the object form. */
export type KeyObj = { line: string; word?: string | number; nth?: number; n?: number; edge?: "s" | "e"; at?: "start" | "end"; dt?: number };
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
  /** A gentle grade inside the shot: from `at` the plate's dim eases in-out from `dim` to `to` over `over_s` (default
   * 1 s) and holds to the shot's end (e.g. under the end screen's tiles). */
  dim_ramp?: { at: Key; to: number; over_s?: number };
  /** A still's camera: centre (layout px of the 1920×1080 image) and zoom at keys, eased between them. Values not
   * given are carried from the key before (first key defaults: 960, 540, 1). */
  move?: SrcMoveKey[];
  /** Static anchors of this shot in layout px (a diagram shot or a still; on a still they move with `move`). */
  anchors?: Record<string, { x: number; y: number }>;
  /** Cuts inside the plate (its own hard changes of picture, e.g. lava → tunnel → canyon): no label lives across
   * them, as across a shot's cut. A plate can also flag them per frame (`"cut": true` on its anchors row). */
  cuts?: Key[];
  /** The honesty icon in the frame's top-right corner: `real` (a real-game capture), `render` (our engine), or none
   * (a diagram on black). No words; style.json long_16x9.mark. Hidden while an inset carries its own icon. */
  mark?: "real" | "render" | null;
  /** A framed clip over this shot's plate (style.json long_16x9.inset), with its own icon: for an A/B comparison only
   * (the plate one state, the inset the other). Real proof is the shot's plate itself, full frame, `mark: "real"`. */
  inset?: SrcInset | null;
};

/** A framed A/B insert: `src` a Video-folder clip already conformed to 30 fps and graded; `box` its centre and width
 * in layout px (height from the clip's aspect); on from `from` (default the shot's start) to `until` (default its end);
 * `in_s` the clip second shown first; the clip plays 1× while it slowly pushes in (`push`, the zoom at the end). */
export type SrcInset = { src: string; box: [number, number, number]; from?: Key; until?: Key; in_s?: number; push?: number; mark?: "real" | "render" };

/** A part card: handwritten `text` ("lie 3/6", or "the rule" alone) plus `title` (≤ 3 words) over the previous
 * part's last shot, whose last frames play slowed (never black), with `pin` lighting up on the small trick map. */
export type SrcCard = { text: L10n; title?: L10n | null; from: Key; until: Key; pin?: string | null };

/** The corner tag: small handwriting top left, only from `from` to `until` (4 s after the card). */
export type SrcTag = { text: L10n; from: Key; until: Key };

/** A part of the video (one or more chapter files shown as one, e.g. the rule = files 2 + 3). */
export type SrcPart = { key: string; order?: number; title?: string; files?: number[] };

export type SrcCue = Omit<Cue, "at" | "until" | "steps"> & {
  at: Key;
  until: Key;
  /** The shot whose anchor this is; default: the shot `at` falls in. */
  shot?: string;
  steps?: { at: Key; label: L10n }[];
};

/** `text`: the source's verbatim words shown on the card when the voice reads them differently. */
export type SrcQuote = Omit<QuoteCard, "from" | "to"> & { from?: Key; to?: Key; text?: string | null };

/** A tick on a timeline: drawn at `at`; `label`/`sub` handwritten above/below it (omit them when the writer's labels sit on
 * anchors of their own); `color` fixes the tick's colour (default: the newest tick red, older ones white). */
export type SrcTick = { at: Key; label?: L10n | null; sub?: L10n | null; x?: number; year?: number; color?: "marker" | "white" };

/** Every diagram: `fixed` keeps it on screen when its shot has a camera move (default: it rides the move, registered to the
 *  plate). */
type SrcDiagramBase = { fixed?: boolean };

/** One bar of a `bars` chart: grows from `at` to `value` (its count ticks up with it); `label` names it. */
export type SrcBar = { at: Key; value: number; label?: L10n | null; color?: "marker" | "white" };

export type SrcDiagram = SrcDiagramBase & (
  | { kind: "timeline"; id: string; shot?: string; from: Key; until: Key; y?: number; x?: [number, number]; range?: [number, number]; ticks: SrcTick[] }
  | { kind: "rename"; id: string; shot?: string; from: Key; swap: Key; until: Key; x: number; y: number; a: L10n; b: L10n }
  | { kind: "strike"; id: string; shot?: string; from: Key; strike: Key; until: Key; x: number; y: number; text: L10n }
  /** A marker line drawn on over `draw_s`; with `stagger_s` each subpath (each M) starts that much after the one before. */
  | { kind: "path"; id: string; shot?: string; from: Key; until: Key; d?: string; points?: [number, number][]; closed?: boolean; color?: "marker" | "white"; draw_s?: number; stagger_s?: number }
  /** A picture (Video-folder path) centred on (x, y), `h` px high, rising in at `from`. `flat`: a registered layer (e.g. a
   *  full-frame transparent overlay drawn to the plate's anchors): it only fades in and out, never moves, casts no shadow;
   *  `bottom` is its drawing's lowest y (layout px) for the caption-band check, when that is above the image's edge. */
  /** `anchor`: a point of its shot (the shot's own anchors or its plate's anchor rows); then x, y are the offset from it and the image rides it frame by frame. */
  | { kind: "image"; id: string; shot?: string; from: Key; until: Key; src: string; x: number; y: number; h: number; w?: number; pixelated?: boolean; flat?: boolean; bottom?: number; anchor?: string; pop?: boolean; drift?: [number, number] }
  /** The mid-roll ask badge inside `box` [x0, y0, x1, y1]: a drawn thumbs-up writes on at `from` (over `write_s`), a red
   *  marker pill with `text` pops at `pill`; both fade over `fade_s` from `until`. Marker style, no platform logo. */
  | { kind: "badge"; id: string; shot?: string; from: Key; pill: Key; until: Key; box: [number, number, number, number]; text: L10n; write_s?: number; fade_s?: number }
  /** The mid-roll ask as UI: a like pill and a subscribe pill pop in at `from`, a drawn cursor clicks like at `like` and
   *  subscribe at `sub` (it turns into "subscribed" with a check, the bell rings), all out by `until`. Style: style.json
   *  long_16x9.cta. Its event times go to the props' `events` for the sound. */
  | { kind: "cta"; id: string; shot?: string; from: Key; like: Key; sub: Key; until: Key; cx?: number; cy?: number; text?: { like?: L10n; sub?: L10n; done?: L10n } }
  /** Horizontal bars in the box (x, y, w, h): each grows from its `at` over `grow_s` (default 0.8) to value / `max`
   *  (default the largest value) of `w`, its number counting up at its tip, its label above it. */
  | { kind: "bars"; id: string; shot?: string; from: Key; until: Key; x: number; y: number; w: number; h: number; bars: SrcBar[]; max?: number; grow_s?: number }
  /** A handwritten number centred on (x, y) counting from `start` (default 0) to `value` over `count_s` (default 0.8),
   *  with an optional `label` under it. */
  | { kind: "counter"; id: string; shot?: string; from: Key; until: Key; x: number; y: number; value: number; start?: number; count_s?: number; size?: number; label?: L10n | null; color?: "marker" | "white" }
  /** A marker dot at (x, y) with a ring that pulses at each key (`at`, default `from`) and, with `every_s`, every
   *  `every_s` s until `until`. */
  | { kind: "pulse"; id: string; shot?: string; from: Key; until: Key; x: number; y: number; r?: number; at?: Key[]; every_s?: number; color?: "marker" | "white"; anchor?: string });

export type ChapterFile = {
  schema: "gamelong-chapter/1";
  chapter: number;
  shots: SrcShot[];
  cues?: SrcCue[];
  quotes?: SrcQuote[];
  diagrams?: SrcDiagram[];
  /** VO line ids that get no bottom caption (quote lines never get one). */
  noCaption?: string[];
  /** Full-frame flashes (a one-tick cut marker): full colour from `at` to `until`, then 2 frames out. */
  flashes?: { id: string; at: Key; until: Key; color?: "white" | "marker" }[];
  /** Writer marks drawn by the plate itself (listed for the record). */
  plateDrawn?: string[];
  /** The cut from the chapter before: a key = a dip to black centred there; null = no dip, a plain cut at this
   * file's first shot `from`; left out = a dip in the middle of the gap between the chapters' words. */
  dip?: Key | null;
  /** Last chapter only: the cut to black (default: its last word's end + 1 s); the tail follows. */
  end?: Key;
  /** The part this file belongs to; files of one part follow each other with a plain cut. */
  part?: SrcPart | null;
  /** The card that opens this file's part (only on the part's first file). */
  card?: SrcCard | null;
  corner_tag?: SrcTag | null;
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
  /** The dim eases in-out from `dim` to `to` over frames `from_f`..`to_f` and holds after (motion.ts dimAt). */
  dimRamp?: { from_f: number; to_f: number; to: number } | null;
  /** A still's camera per key: [frame, x, y, zoom] (eased in-out between keys, held past the ends). */
  move: [number, number, number, number][] | null;
  /** Under a part card: from `from_f` on, the plate advances at `k` × its fitted rate (its last frames slowed). */
  slow: { from_f: number; k: number } | null;
  /** The honesty icon of the frame (null: none). */
  mark?: "real" | "render" | null;
  /** A framed proof insert over the plate. */
  inset?: Inset | null;
};

/** A resolved inset: public path, box [cx, cy, w, h] in layout px, frames on the clock (`to_f` exclusive), the clip
 * frame shown at `from_f`, the clip's frame count, the push-in zoom at its end and its icon. */
export type Inset = { src: string; box: [number, number, number, number]; from_f: number; to_f: number; in_f: number; frames: number | null; push: number; mark: "real" | "render" | null };

/** `pinAt`: a card over the trick map itself lights the plate's own pin there (layout px); `pin` is then null. */
export type Card = { id: string; chapter: number; text: L10n; title: L10n | null; from: number; until: number; pin: string | null; pinAt?: { x: number; y: number } | null };
export type Tag = { id: string; chapter: number; text: L10n; from: number; until: number };
export type Part = { key: string; title: string; order: number | null; files: number[]; from_f: number; card_f: number | null };
/** The small trick map inside the cards: a still (public path), its size in px, and its pins in its own px. */
export type CardMap = { src: string; size: [number, number]; pins: Record<string, [number, number]> };

export type Tick = { at: number; label: L10n | null; sub: L10n | null; x: number; color: "marker" | "white" | null };

export type Bar = { at: number; value: number; label: L10n | null; color: "marker" | "white" };

/** `shot`: the shot the diagram starts in (it rides that shot's camera move unless `fixed`). */
export type Diagram = { shot?: string | null; fixed?: boolean } & (
  | { kind: "timeline"; id: string; from: number; until: number; y: number; x: [number, number]; ticks: Tick[] }
  | { kind: "rename"; id: string; from: number; swap: number; until: number; x: number; y: number; a: L10n; b: L10n }
  | { kind: "strike"; id: string; from: number; strike: number; until: number; x: number; y: number; text: L10n }
  | { kind: "path"; id: string; from: number; until: number; d: string; color: "marker" | "white"; draw_s: number; stagger_s?: number }
  | { kind: "image"; id: string; from: number; until: number; src: string; x: number; y: number; h: number; w: number | null; pixelated: boolean; flat?: boolean; bottom?: number | null; anchor?: string; pop?: boolean; drift?: [number, number] }
  | { kind: "badge"; id: string; from: number; pill: number; until: number; box: [number, number, number, number]; text: L10n; write_s: number; fade_s: number }
  | { kind: "cta"; id: string; from: number; like: number; sub: number; bell: number; out: number; until: number; cx: number; cy: number; text: { like: L10n; sub: L10n; done: L10n } }
  | { kind: "bars"; id: string; from: number; until: number; x: number; y: number; w: number; h: number; bars: Bar[]; max: number; grow_s: number }
  | { kind: "counter"; id: string; from: number; until: number; x: number; y: number; value: number; start: number; count_s: number; size: number | null; label: L10n | null; color: "marker" | "white" }
  | { kind: "pulse"; id: string; from: number; until: number; x: number; y: number; r: number; keys: number[]; period_s: number; color: "marker" | "white"; anchor?: string });

/** A named moment of a diagram for the sound (SFX keyed to it): seconds and frame on the clock. */
export type PictureEvent = { id: string; name: string; t: number; f: number };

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
  /** Frames of the dips to black between chapters (their centres); chapters without a dip are a plain cut. */
  dips: number[];
  /** Every cut a label must not live across (s): shot cuts plus cuts inside plates. */
  cuts: number[] | null;
  parts: Part[] | null;
  cards: Card[] | null;
  tags: Tag[] | null;
  cardMap: CardMap | null;
  /** From this frame the picture is black to the end (the tail). */
  blackFrom_f: number;
  shots: Shot[];
  /** Marker notes, GameShort's Cue with seconds; anchors are named `<shot>/<NAME>`. */
  cues: Cue[];
  anchors: Record<string, Anchor>;
  quotes: QuoteCard[];
  diagrams: Diagram[];
  flashes: { id: string; at: number; until: number; color: "white" | "marker" }[];
  /** Named picture moments for the sound (the mid-roll ask's pop, clicks, bell, out). */
  events?: PictureEvent[] | null;
  keepOut: KeepOut[] | null;
  noCaption: string[] | null;
  /** false: the captions are not drawn (a Video dubbed into other languages as separate audio tracks); their data stays
   *  in `vo`. true or absent: drawn. Quote cards, labels, cards and tags are design text and always drawn. */
  showCaptions?: boolean | null;
  /** false: no REAL/RENDER corner icons (every shot's and inset's `mark` is null, so labels no longer keep out of the
   *  icon's box). true or absent: drawn. */
  showMarks?: boolean | null;
  /** Only cues living in these frames are checked (a section render); null checks all. */
  checkRange: [number, number] | null;
  /** true when the clock is the writer's estimate (vo-est-*.json): renders on it are provisional. */
  provisional: boolean;
  /** Which VO file the clock came from (for the record). */
  clock: string;
};
