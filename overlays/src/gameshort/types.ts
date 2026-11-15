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
};

export type Timed = { from: number; to: number };

export type GameShortProps = {
  lang: Lang;
  durationInFrames: number;
  vo: Partial<Record<Lang, Vo>>;
  cues: Cue[];
  anchors: Record<string, Anchor>;
  plate?: { src: string; kind: "image" | "video" };
  /** `audio`: the boom as PCM with `audioPadFrames` (>= 2) silent frames in front (see seam.ts boomParts).
   * `coverage`: gameshort-coverage/1 map of the keyed video (gameshort.mjs coverage); required with a title. */
  explosion?: { video: string; audio?: string; audioPadFrames?: number; seamFrame?: number; coverage?: string };
  music?: { src: string };
  title?: Timed & { text: L10n };
  quote?: Timed & { name: L10n; line: string };
  question?: Timed & { text: L10n };
  /** Scene cuts (s), such as dips to black: no note lives across one, and a caption page
   * leaves or arrives on the cut instead of a moment beside it (cues.ts). */
  cuts?: number[];
  /** Word-level display overrides are already in vo; these ids get no bottom caption. */
  noCaption?: string[];
};

export const pick = (t: L10n, lang: Lang, what: string): string => {
  const v = t[lang];
  if (v === undefined || v === "") throw new Error(`gameshort: no ${lang} text for ${what}`);
  return v;
};
