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
};

/** Frames during which a note is drawn: from `at` to the end of its fade, one frame of margin. */
export const cueFrames = (c: Cue, fps: number, fade: number, last: number): { from: number; to: number } => ({
  from: Math.max(0, Math.floor(c.at * fps) - 1),
  to: Math.min(last, Math.ceil((c.until + fade) * fps) + 1),
});

export const buildProps = (x: BuildInput): GameShortProps => {
  if (x.rows.length !== x.durationInFrames)
    throw new Error(`gameshort props: anchors have ${x.rows.length} rows, the Video has ${x.durationInFrames} frames`);
  const uses = x.fragment.cues.map((c) => ({ anchor: c.anchor, what: `note ${c.id}`, ...cueFrames(c, x.fps, x.noteFade, x.durationInFrames - 1) }));
  const props: GameShortProps = {
    lang: x.lang,
    durationInFrames: x.durationInFrames,
    plate: x.plate,
    vo: { [x.lang]: x.vo },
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
