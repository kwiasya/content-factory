// Test and Studio fixture: a two-chapter VO on a 150 wpm clock and chapter files that use every
// diagram kind, a note on a static anchor and a paged quote. Media-free.
import type { Vo } from "../gameshort/types.ts";
import type { ChapterFile } from "./types.ts";

/** A VO clock from text at `wpm`, with `gap` s before each line (the writer's vo-est is the same shape). */
export const estVo = (lines: { id: string; text: string; gap: number }[], wpm = 150, t0 = 0.6): Vo => {
  let t = t0;
  const per = 60 / wpm;
  return {
    lines: lines.map((l, i) => {
      if (i > 0) t += l.gap;
      const words = l.text.split(/\s+/).filter(Boolean).map((w) => {
        const s = Math.round(t * 1000) / 1000;
        t += per;
        return { w, s, e: Math.round((t - 0.05) * 1000) / 1000 };
      });
      return { id: l.id, text: l.text, start: words[0].s, end: words[words.length - 1].e, words };
    }),
  };
};

export const fixtureVo: Vo = estVo([
  { id: "c10.l01", text: "Ken started the engine in 1993 and called it construction.", gap: 0 },
  { id: "c10.l02", text: "Apogee shortened that to Build.", gap: 0.25 },
  { id: "c10.q01", text: "I wrote the first version of Build on my own, at home, and it took far longer than any of us thought it would, nearly three years of evenings.", gap: 0.6 },
  { id: "c10.l03", text: "It was never a raycaster.", gap: 0.6 },
  { id: "c11.l01", text: "Modern ports draw it with true tilt.", gap: 1.2 },
  { id: "c11.l02", text: "But the mirror is still a hole in the wall.", gap: 0.5 },
]);

export const fixtureChapters: ChapterFile[] = [
  {
    schema: "gamelong-chapter/1",
    chapter: 10,
    shots: [
      { id: "c10s01", from: "c10.l01", plate: null, anchors: { KEN: { x: 960, y: 300 } } },
      { id: "c10s02", from: "c10.l03", plate: null },
    ],
    cues: [{ id: "ken", kind: "figure", anchor: "KEN", at: "c10.l01@Ken", until: "c10.l01$", label: { en: "Ken Silverman" }, label_dx: 0, label_dy: 0 }],
    diagrams: [
      { kind: "timeline", id: "dates", from: "c10.l01@engine", until: "c10.l02$", range: [1991, 1997], ticks: [{ at: "c10.l01@1993", label: { en: "1993" }, sub: { en: "Build" }, year: 1993 }, { at: "c10.l02@Build", label: { en: "1996" }, year: 1996 }] },
      { kind: "rename", id: "rename", from: "c10.l01@construction", swap: "c10.l02@Build", until: "c10.l02$+0.3", x: 960, y: 800, a: { en: "construction" }, b: { en: "Build" } },
      { kind: "strike", id: "raycaster", from: "c10.l03@raycaster", strike: "c10.l03@raycaster~e", until: "c10.l03$+0.4", x: 960, y: 500, text: { en: "raycaster" } },
    ],
    quotes: [{ line: "c10.q01", name: { en: "Ken Silverman" }, photo: null }],
  },
  {
    schema: "gamelong-chapter/1",
    chapter: 11,
    shots: [{ id: "c11s01", from: "c11.l01", plate: null, anchors: { CAM: { x: 700, y: 420 } } }],
    cues: [{ id: "tilt", kind: "loop", anchor: "CAM", at: "c11.l01@true", until: "c11.l01$+0.4", label: { en: "true tilt" }, label_dx: 380, label_dy: -40, rx: 150, ry: 90 }],
    end: "c11.l02$+0.8",
  },
];

export const fixtureTokens = {
  noteFade: 0.2,
  quotePadBefore: 0.3,
  quotePadAfter: 0.45,
  rateTolerance: 0.08,
  tailBlack: 2,
  timelineX: [220, 1700] as [number, number],
  timelineY: 540,
};
