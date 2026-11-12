import type { Shot, Transition } from "./timeline.ts";

export type SpanFrame = { side: "from" | "to"; shot: string; f: number; cover: number };

export const transitionSpan = (t: Transition, shots: Shot[]): SpanFrame[] => {
  const from = shots.find((s) => s.id === t.from);
  const to = shots.find((s) => s.id === t.to);
  if (!from || !to) throw new Error(`transition ${t.id}: unknown shot`);
  const before = t.cut_f - t.record_f;
  const after = t.dur_f - before;
  return Array.from({ length: t.dur_f }, (_, i) => {
    const r = t.record_f + i;
    return r < t.cut_f
      ? { side: "from" as const, shot: from.id, f: r - from.record_f, cover: (i + 1) / before }
      : { side: "to" as const, shot: to.id, f: r - to.record_f, cover: (t.dur_f - i) / after };
  });
};

export type BlendFrame = { side: "from" | "to"; p: number; from: { shot: string; f: number }; to: { shot: string; f: number } };

export const blendSpan = (t: Transition, shots: Shot[]): BlendFrame[] => {
  const from = shots.find((s) => s.id === t.from);
  const to = shots.find((s) => s.id === t.to);
  if (!from || !to) throw new Error(`transition ${t.id}: unknown shot`);
  return transitionSpan(t, shots).map((s, i) => {
    const r = t.record_f + i;
    return { side: s.side, p: (i + 1) / (t.dur_f + 1), from: { shot: from.id, f: r - from.record_f }, to: { shot: to.id, f: r - to.record_f } };
  });
};
