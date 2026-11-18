// Assemble full GameShort props for one Video and language from the writer's cue fragment
// (cues-<lang>.json), the voice-over (vo-<lang>.json) and the plate's per-frame anchors.
// Pure (node --test); gameshort.mjs `props` reads the files and writes the result.

import { keyAnchors, type AnchorRow } from "./anchors.ts";
import type { Cue, GameShortProps, KeepOut, Lang, Vo } from "./types.ts";

export type CueFragment = Pick<GameShortProps, "title" | "quote" | "quotes" | "question" | "cues">;

export type BuildInput = {
  lang: Lang;
  fps: number;
  durationInFrames: number;
  fragment: CueFragment;
  vo: Vo;
  rows: AnchorRow[];
  /** Note fade (s), from style.json note.fade_s: the anchor is keyed until the note is gone. */
  noteFade: number;
  plate: NonNullable<GameShortProps["plate"]>;
  explosion?: GameShortProps["explosion"];
  music?: GameShortProps["music"];
  cuts?: number[];
  /** Caption-only word times (same line ids and words as `vo`, e.g. realigned to the voice):
   * they replace the words' s/e that captions and the quote card build from. Scene cues keep
   * their own times. */
  captions?: Vo;
  /** false: the composition draws no bottom captions (video.json `"captions": false` or --no-captions). */
  showCaptions?: boolean;
};

const same = (a: unknown, b: unknown): boolean => JSON.stringify(a ?? null) === JSON.stringify(b ?? null);

/** One label whose text changes in place: consecutive cues on the same anchor with the same
 * kind and placement, each starting exactly when the one before ends, become one cue with
 * `steps` (its id is the shared id without the trailing "-<n>"). Other cues pass through. */
export const mergeSwaps = (cues: Cue[]): Cue[] => {
  const out: Cue[] = [];
  const ids: string[][] = [];
  for (const c of [...cues].sort((a, b) => a.at - b.at)) {
    const k = out.findIndex((p) => {
      const end = p.until;
      return Math.abs(end - c.at) < 1e-6 && p.anchor === c.anchor && p.kind === c.kind && p.label_dx === c.label_dx && p.label_dy === c.label_dy
        && p.rx === c.rx && p.ry === c.ry && p.rot === c.rot && p.color === c.color && same(p.seed, c.seed) && !c.steps && !!c.label;
    });
    if (k < 0) {
      out.push({ ...c });
      ids.push([c.id]);
      continue;
    }
    const p = out[k];
    out[k] = { ...p, until: c.until, steps: [...(p.steps ?? []), { at: c.at, label: c.label! }] };
    ids[k].push(c.id);
  }
  return out.map((c, i) => {
    if (ids[i].length < 2) return c;
    const stem = ids[i].map((id) => id.replace(/-\d+$/, ""));
    return stem.every((x) => x === stem[0]) ? { ...c, id: stem[0] } : c;
  });
};

/** Keep-out boxes from the anchors file: one entry per run of frames with the same box. */
export const keepOutFrom = (rows: AnchorRow[]): KeepOut[] => {
  const out: KeepOut[] = [];
  const open = new Map<string, KeepOut>();
  for (const r of rows) {
    const here = new Set<string>();
    for (const b of r.boxes ?? []) {
      const key = `${b.cls}|${b.r.join(",")}`;
      here.add(key);
      const cur = open.get(key);
      if (cur && cur.to_f === r.frame - 1) cur.to_f = r.frame;
      else {
        const k: KeepOut = { what: b.cls, from_f: r.frame, to_f: r.frame, box: [...b.r] as KeepOut["box"] };
        out.push(k);
        open.set(key, k);
      }
    }
    for (const key of [...open.keys()]) if (!here.has(key)) open.delete(key);
  }
  return out;
};

/** `vo` with every word's s/e taken from `captions`; lines and words must match one to one. */
export const withCaptionTimes = (vo: Vo, captions: Vo): Vo => {
  const by = new Map(captions.lines.map((l) => [l.id, l]));
  return {
    ...vo,
    lines: vo.lines.map((l) => {
      const c = by.get(l.id);
      if (!c) throw new Error(`gameshort props: caption times have no line ${l.id}`);
      if (c.words.length !== l.words.length) throw new Error(`gameshort props: line ${l.id} has ${l.words.length} words, its caption times ${c.words.length}`);
      return {
        ...l,
        words: l.words.map((w, i) => {
          const cw = c.words[i];
          if (cw.w !== w.w) throw new Error(`gameshort props: line ${l.id} word ${i} is "${w.w}", its caption time is for "${cw.w}"`);
          if (!(cw.e >= cw.s)) throw new Error(`gameshort props: line ${l.id} word ${i} ends before it starts`);
          return { ...w, s: cw.s, e: cw.e };
        }),
      };
    }),
  };
};

/** Frames during which a note is drawn: from `at` to the end of its fade, one frame of margin. */
export const cueFrames = (c: Cue, fps: number, fade: number, last: number): { from: number; to: number } => ({
  from: Math.max(0, Math.floor(c.at * fps) - 1),
  to: Math.min(last, Math.ceil((c.until + fade) * fps) + 1),
});

export const buildProps = (x: BuildInput): GameShortProps => {
  if (x.captions && x.vo.lines.length !== x.captions.lines.length)
    throw new Error(`gameshort props: vo has ${x.vo.lines.length} lines, the caption times ${x.captions.lines.length}`);
  if (x.rows.length !== x.durationInFrames)
    throw new Error(`gameshort props: anchors have ${x.rows.length} rows, the Video has ${x.durationInFrames} frames`);
  const cues = mergeSwaps(x.fragment.cues);
  const keepOut = keepOutFrom(x.rows);
  const uses = cues.map((c) => ({ anchor: c.anchor, what: `note ${c.id}`, ...cueFrames(c, x.fps, x.noteFade, x.durationInFrames - 1) }));
  // Every optional field is written, null when absent: Remotion would otherwise fill a
  // missing one from the Studio's default props (types.ts OPTIONAL_PROPS).
  const props: GameShortProps = {
    lang: x.lang,
    durationInFrames: x.durationInFrames,
    plate: x.plate,
    vo: { [x.lang]: x.captions ? withCaptionTimes(x.vo, x.captions) : x.vo },
    anchors: keyAnchors(x.rows, uses),
    cues,
    keepOut: keepOut.length ? keepOut : null,
    title: x.fragment.title ?? null,
    quote: x.fragment.quote ?? null,
    quotes: x.fragment.quotes?.length ? x.fragment.quotes : null,
    question: x.fragment.question ?? null,
    explosion: x.explosion ?? null,
    music: x.music ?? null,
    cuts: x.cuts?.length ? [...x.cuts].sort((a, b) => a - b) : null,
    noCaption: null,
    showCaptions: x.showCaptions ?? true,
  };
  return props;
};
