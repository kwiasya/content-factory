// The writer's chapter files (cues/chNN-<lang>.json, schema duke-build-long/cues-v2) and the motion
// owners' overlay files (cues-motion/chNN-<lang>.<owner>.json, schema gamelong-overlay/1) → one
// gamelong-chapter/1 chapter. The writer's file says what happens when (shots, quotes, marks keyed to
// words); an overlay adds what only the picture's owner knows: anchor positions for Remotion-only shots,
// label placement, a still's move, diagrams, and drops or retimes of the writer's marks. Pure (node --test).

import type { L10n, NoteKind } from "../gameshort/types.ts";
import type { ChapterFile, Key, SrcCard, SrcCue, SrcDiagram, SrcPart, SrcQuote, SrcShot, SrcTag } from "./types.ts";

export type WriterShot = {
  id: string; from: Key; to: Key; plate: string | null; anchors?: string | null; render?: string;
  /** The honesty icon (real | render | null), passed through to the shot. */
  mark?: "real" | "render" | null;
  /** Darken the plate (0..1), passed through. */
  dim?: number;
  [k: string]: unknown;
};
export type WriterCue = { id: string; shot: string | null; kind: string; anchor: string | null; at: Key; until: Key; color: "red" | "white" | "marker"; label?: L10n; [k: string]: unknown };
export type WriterQuote = SrcQuote & { [k: string]: unknown };

export type WriterChapter = {
  schema: "duke-build-long/cues-v2";
  chapter: number;
  /** null (v3): no dip, a plain cut on the first shot; an object: a dip centred on `centre`. */
  dip_in: { centre: Key; length_s: number } | null;
  part?: SrcPart | null;
  card?: (SrcCard & { [k: string]: unknown }) | null;
  corner_tag?: (SrcTag & { [k: string]: unknown }) | null;
  shots: WriterShot[];
  quotes: WriterQuote[];
  cues: WriterCue[];
  /** Diagrams the writer places itself (e.g. the mid-roll `cta`); overlays add theirs after these. */
  diagrams?: SrcDiagram[];
  /** The last chapter only: the video's end key (an overlay's `end` wins). */
  end?: Key;
};

export type CuePatch = Partial<Omit<SrcCue, "id">> & { drop?: boolean };

export type Overlay = {
  schema: "gamelong-overlay/1";
  chapter: number;
  owner?: string;
  /** Per shot id: anchors, move, dim, fit (and plate, to point at another file). */
  shots?: Record<string, Partial<Omit<SrcShot, "id" | "from">>>;
  /** Per writer cue id: fields to change (label_dx, label_dy, rx, ry, until, …) or `drop: true`. */
  cues?: Record<string, CuePatch>;
  add_cues?: SrcCue[];
  diagrams?: SrcDiagram[];
  /** Per writer diagram id: fields to change (a retime of `from`/`until`, a place) or `drop: true`, as for cues. */
  diagram_patches?: Record<string, Record<string, unknown> & { drop?: boolean }>;
  /** Per quoted line id: fields to change (from, to, photo, waveform). */
  quotes?: Record<string, Partial<SrcQuote>>;
  /** The last chapter only: the video's end key in place of its last shot's `to` (e.g. a word end, to meet the mix). */
  end?: Key;
  noCaption?: string[];
};

const KIND: Record<string, NoteKind> = { label: "figure", figure: "figure", stroke: "loop", circle: "loop", loop: "loop", arrow: "arrow", underline: "underline" };

/** Writer kinds drawn in world space by the plate (fill, lines, ticks, dots, hatch, flood, cross, tree, link, line):
 * GameLong draws only their label (as a label on the same anchor); one without a label is the plate's alone. */
export const PLATE_KINDS = new Set(["fill", "lines", "ticks", "dots", "hatch", "flood", "cross", "tree", "link", "line"]);

/** Default placement when neither the writer nor an overlay gives one: a label sits on its anchor;
 * a loop's label sits above the loop. */
const placement = (kind: NoteKind): Partial<SrcCue> =>
  kind === "loop" ? { rx: 120, ry: 80, label_dx: 0, label_dy: -170 } : kind === "arrow" ? { label_dx: 160, label_dy: -120 } : { label_dx: 0, label_dy: 0 };

export const fromWriter = (w: WriterChapter, overlays: Overlay[], last: boolean): ChapterFile => {
  if (w.schema !== "duke-build-long/cues-v2") throw new Error(`gamelong: chapter ${w.chapter} is not duke-build-long/cues-v2`);
  for (const o of overlays) {
    if (o.schema !== "gamelong-overlay/1") throw new Error(`gamelong: an overlay for chapter ${w.chapter} is not gamelong-overlay/1`);
    if (o.chapter !== w.chapter) throw new Error(`gamelong: overlay for chapter ${o.chapter} given to chapter ${w.chapter}`);
  }
  const shotIds = new Set(w.shots.map((s) => s.id));
  const cueIds = new Set(w.cues.map((c) => c.id));
  for (const o of overlays) {
    for (const id of Object.keys(o.shots ?? {})) if (!shotIds.has(id)) throw new Error(`gamelong overlay ${o.owner ?? "?"} ch${w.chapter}: no shot ${id}`);
    for (const id of Object.keys(o.cues ?? {})) if (!cueIds.has(id)) throw new Error(`gamelong overlay ${o.owner ?? "?"} ch${w.chapter}: no cue ${id}`);
    for (const id of Object.keys(o.diagram_patches ?? {})) if (!(w.diagrams ?? []).some((d) => d.id === id)) throw new Error(`gamelong overlay ${o.owner ?? "?"} ch${w.chapter}: no writer diagram ${id}`);
  }
  const shots: SrcShot[] = w.shots.map((s) => {
    const patch = Object.assign({}, ...overlays.map((o) => o.shots?.[s.id] ?? {})) as Partial<SrcShot>;
    // The writer's honesty icon and dim carry through; an overlay may still change either.
    const own: Partial<SrcShot> = {};
    if (s.mark !== undefined) own.mark = s.mark;
    if (typeof s.dim === "number") own.dim = s.dim;
    return { id: s.id, from: s.from, plate: s.plate, ...own, ...patch };
  });
  const cues: SrcCue[] = [];
  const flashes: NonNullable<ChapterFile["flashes"]> = [];
  const plateDrawn: string[] = [];
  for (const c of w.cues) {
    const patch: CuePatch = Object.assign({}, ...overlays.map((o) => o.cues?.[c.id] ?? {}));
    if (patch.drop) continue;
    if (c.kind === "flash") {
      flashes.push({ id: c.id, at: patch.at ?? c.at, until: patch.until ?? c.until, color: c.color === "red" ? "marker" : "white" });
      continue;
    }
    if (PLATE_KINDS.has(c.kind)) {
      plateDrawn.push(c.id);
      if (!c.label) continue;
    }
    const kind = PLATE_KINDS.has(c.kind) ? "figure" : KIND[c.kind];
    if (!kind) throw new Error(`gamelong: chapter ${w.chapter} cue ${c.id} has kind ${c.kind}`);
    const { drop: _d, ...rest } = patch;
    void _d;
    const { beat: _b, ...src } = c;
    void _b;
    cues.push({
      ...placement(kind),
      ...(src as unknown as SrcCue),
      kind,
      anchor: c.anchor ?? "CENTER",
      color: c.color === "white" ? "white" : "marker",
      ...(c.shot ? { shot: c.shot } : {}),
      ...rest,
    } as SrcCue);
  }
  for (const o of overlays) cues.push(...(o.add_cues ?? []));
  const quotes: SrcQuote[] = w.quotes.map((q) => {
    const patch = Object.assign({}, ...overlays.map((o) => o.quotes?.[q.line] ?? {})) as Partial<SrcQuote>;
    // `text` is the source's verbatim wording (the card shows it; the voice may read it differently).
    // `words` (false: a no-text card) and `year` (under the name) carry through when the writer gives them.
    const own: Partial<SrcQuote> = {};
    if (q.words !== undefined) own.words = q.words;
    if (q.year !== undefined) own.year = q.year;
    return { line: q.line, name: q.name, photo: q.photo ?? null, waveform: q.waveform ?? null, from: q.from, to: q.to, text: (q.text as string | undefined) ?? null, ...own, ...patch };
  });
  return {
    schema: "gamelong-chapter/1",
    chapter: w.chapter,
    shots,
    cues,
    quotes,
    diagrams: [
      ...(w.diagrams ?? []).flatMap((d) => {
        const patch = Object.assign({}, ...overlays.map((o) => o.diagram_patches?.[d.id] ?? {})) as Record<string, unknown> & { drop?: boolean };
        if (patch.drop) return [];
        const { drop: _d, ...rest } = patch;
        void _d;
        return [{ ...d, ...rest } as SrcDiagram];
      }),
      ...overlays.flatMap((o) => o.diagrams ?? []),
    ],
    noCaption: overlays.flatMap((o) => o.noCaption ?? []),
    flashes,
    plateDrawn,
    dip: w.dip_in === null ? null : w.dip_in?.centre,
    part: w.part ?? null,
    card: w.card ? { text: w.card.text, title: w.card.title ?? null, from: w.card.from, until: w.card.until, pin: w.card.pin ?? null } : null,
    corner_tag: w.corner_tag ? { text: w.corner_tag.text, from: w.corner_tag.from, until: w.corner_tag.until } : null,
    ...(last && w.shots.length ? { end: overlays.map((o) => o.end).filter((e) => e !== undefined).pop() ?? w.end ?? w.shots[w.shots.length - 1].to } : {}),
  };
};
