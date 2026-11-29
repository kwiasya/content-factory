// Props of the GameShort composition (game-mechanics short, Marker style).
// Times are seconds on the Video's clock unless a name ends in _f (frames).

export const LANGS = ["ru", "en", "de"] as const;
export type Lang = (typeof LANGS)[number];

/** One string per language; the active language must be present. */
export type L10n = Partial<Record<Lang, string>>;

/** Voice-over timing in the archive format (vo.json). */
export type VoWord = { w: string; s: number; e: number };
export type VoLine = { id: string; text: string; start: number; end: number; words: VoWord[] };
export type Vo = { lines: VoLine[]; audio?: string };

/** A named scene point. Static `{x, y}` or keyed `{keys: [[frame, x, y], ...]}` (linear between keys). */
export type Anchor = { x: number; y: number } | { keys: [number, number, number][] };

export type NoteKind = "loop" | "arrow" | "underline" | "figure";

/** One marker note. `at` is when it starts to draw, `until` when it starts to fade. */
export type Cue = {
  id: string;
  kind: NoteKind;
  anchor: string;
  at: number;
  until: number;
  label?: L10n;
  /** loop: radii and tilt around the anchor; underline: half length in rx. */
  rx?: number;
  ry?: number;
  rot?: number;
  /** Label centre relative to the anchor (px). */
  label_dx?: number;
  label_dy?: number;
  seed?: number;
  /** The label's text changes in place at these times (no fade, no rewrite): one label that
   * follows the game's state ("1 in 3" → "1 in 6"). Times lie inside (at, until). */
  steps?: { at: number; label: L10n }[];
  /** Stroke colour of a loop, arrow or underline: red-orange (`marker`, default) for what the
   * voice points at now, `white` for structure. */
  color?: "marker" | "white";
};

/** A screen box labels must not cover (a counter drawn in the plate), frames from..to inclusive. */
export type KeepOut = { what: string; from_f: number; to_f: number; box: [number, number, number, number] };

export type Timed = { from: number; to: number };

/** Optional top-level fields may be null. Remotion merges input props over the Studio's
 * default props, so a field left out of a render's props would come back from the sample;
 * real props (props.ts buildProps) write every optional field, null when absent. */
export const OPTIONAL_PROPS = ["plate", "explosion", "music", "title", "quote", "quotes", "question", "cuts", "keepOut", "noCaption", "showCaptions"] as const;

/** One quote card: the quoted person's voice-over line built word by word, the name in handwriting
 * and, optionally, their photo above the words (a public path; a silhouette when none exists). */
export type QuoteCard = Timed & {
  name: L10n;
  line: string;
  photo?: string | null;
  /** The photo's own size in pixels (gameshort.mjs props reads it): the card keeps its aspect, so a wide image
   * such as a 1996 FAQ header fits. Without it the photo is cropped to a square. */
  photoSize?: [number, number] | null;
  /** Scale the photo with nearest-neighbour sampling (a small old image blown up). */
  photoPixelated?: boolean | null;
  /** A live voice waveform in white marker where the photo would be (for a person with no usable photo).
   * In the cue fragment `true`; gameshort.mjs props replaces it with the line's loudness per frame
   * (`env`, 0..1, frame 0 = `from`). Takes precedence over `photo`. */
  waveform?: boolean | { env: number[] } | null;
  /** GameLong: show the quoted words (default: the style's `quote.words`; long_16x9 has false, a no-text card of
   * the name, the year and the waveform, so the voice carries the words). */
  words?: boolean | null;
  /** GameLong: the year under the name (a no-text card's second line). */
  year?: string | number | null;
};

/** Loop numbers of one explosion clip, over style.json `loop` (frames of the clip). */
export type LoopOverride = { seam_frame?: number; start_until_frame?: number; start_from_frame?: number; plate_rise?: number[]; plate_fall?: number[]; plate?: boolean };

export type GameShortProps = {
  lang: Lang;
  durationInFrames: number;
  vo: Partial<Record<Lang, Vo>>;
  cues: Cue[];
  anchors: Record<string, Anchor>;
  plate?: { src: string; kind: "image" | "video" } | null;
  /** `audio`: the boom as PCM with `audioPadFrames` (>= 2) silent frames in front (see seam.ts boomParts).
   * `coverage`: gameshort-coverage/1 map of the keyed video (gameshort.mjs coverage); required with a title. */
  explosion?: {
    video: string; audio?: string; audioPadFrames?: number; seamFrame?: number; coverage?: string;
    /** This clip's own loop numbers (style.json `loop` holds the creeper clip's). */
    loop?: LoopOverride | null;
    /** Scale the clip with nearest-neighbour sampling (a pixel-art sprite). */
    pixelated?: boolean | null;
  } | null;
  music?: { src: string } | null;
  title?: (Timed & { text: L10n }) | null;
  quote?: QuoteCard | null;
  /** More quote cards (each its own line); `quote` and `quotes` add up. */
  quotes?: QuoteCard[] | null;
  question?: (Timed & { text: L10n }) | null;
  /** Scene cuts (s), such as dips to black: no note lives across one, and a caption page
   * leaves or arrives on the cut instead of a moment beside it (cues.ts). */
  cuts?: number[] | null;
  /** Screen boxes labels must not cover (plate counters), from the anchors file's `boxes`. */
  keepOut?: KeepOut[] | null;
  /** Word-level display overrides are already in vo; these ids get no bottom caption. */
  noCaption?: string[] | null;
  /** false: no bottom captions are drawn (a Video dubbed into other languages as separate audio tracks); the caption
   * data stays in vo, and the quote card, labels and title still draw. Default (null or absent): drawn. */
  showCaptions?: boolean | null;
};

export const pick = (t: L10n, lang: Lang, what: string): string => {
  const v = t[lang];
  if (v === undefined || v === "") throw new Error(`gameshort: no ${lang} text for ${what}`);
  return v;
};
