// Assemble full GameShort props for one Video and language from the writer's cue fragment
// (cues-<lang>.json), the voice-over (vo-<lang>.json) and the plate's per-frame anchors.
// Pure (node --test); gameshort.mjs `props` reads the files and writes the result.

import { keyAnchors, type AnchorRow } from "./anchors.ts";
import type { Cue, GameShortProps, Lang, Vo } from "./types.ts";

export type CueFragment = Pick<GameShortProps, "title" | "quote" | "question" | "cues">;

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
  const uses = x.fragment.cues.map((c) => ({ anchor: c.anchor, what: `note ${c.id}`, ...cueFrames(c, x.fps, x.noteFade, x.durationInFrames - 1) }));
  const props: GameShortProps = {
    lang: x.lang,
    durationInFrames: x.durationInFrames,
    plate: x.plate,
    vo: { [x.lang]: x.captions ? withCaptionTimes(x.vo, x.captions) : x.vo },
    anchors: keyAnchors(x.rows, uses),
    cues: x.fragment.cues,
    ...(x.fragment.title ? { title: x.fragment.title } : {}),
    ...(x.fragment.quote ? { quote: x.fragment.quote } : {}),
    ...(x.fragment.question ? { question: x.fragment.question } : {}),
    ...(x.explosion ? { explosion: x.explosion } : {}),
    ...(x.music ? { music: x.music } : {}),
    ...(x.cuts?.length ? { cuts: [...x.cuts].sort((a, b) => a - b) } : {}),
  };
  return props;
};
