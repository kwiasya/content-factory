import { stepFrame } from "../steps.ts";
import type { Timing } from "../tokens.ts";

type IdleTiming = Pick<Timing, "blink" | "blink_gap" | "breath_pct" | "breath_period">;

const hash = (s: string): number => {
  let h = 2166136261;
  for (const c of s) h = Math.imul(h ^ c.codePointAt(0)!, 16777619);
  return h >>> 0;
};

const rng = (seed: string) => {
  let a = hash(seed);
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
};

const pick = (r: () => number, lo: number, hi: number, step: number): number => {
  const a = Math.ceil(lo / step);
  const b = Math.floor(hi / step);
  return (a + Math.floor(r() * (b - a + 1))) * step;
};

export const blinkStarts = (seed: string, untilF: number, timing: IdleTiming, step: number): number[] => {
  const r = rng(`blink|${seed}`);
  const [lo, hi] = timing.blink_gap;
  const out: number[] = [];
  for (let s = pick(r, lo / 4, lo, step); s < untilF; s += pick(r, lo, hi, step)) out.push(s);
  return out;
};

export const isBlinking = (seed: string, f: number, timing: IdleTiming, step: number): boolean => {
  const fa = Math.max(f, 0);
  return blinkStarts(seed, fa + 1, timing, step).some((s) => fa >= s && fa < s + timing.blink);
};

export type BreathGate = { inCycle: boolean; deadpanFrom: number | null };

export const breath = (seed: string, f: number, gate: BreathGate, timing: IdleTiming, step: number): number => {
  const fa = stepFrame(Math.max(f, 0), step);
  if (gate.inCycle || (gate.deadpanFrom !== null && fa >= gate.deadpanFrom)) return 0;
  const phase = rng(`breath|${seed}`)();
  return (timing.breath_pct / 200) * Math.sin(2 * Math.PI * (fa / timing.breath_period + phase));
};
