import type { Ease, PlaneName } from "./timeline.ts";

export type MotionItem = { plane: PlaneName; i: number; pivot: [number, number] };
export type MotionKey = { at_f: number; opacity?: number; dx?: number; dy?: number; rot?: number; scale?: [number, number]; fill?: string; ease: Ease };
export type MotionEntry =
  | { kind: "sway"; items: MotionItem[]; deg: number; period_f: number }
  | { kind: "key"; items: MotionItem[]; keys: MotionKey[]; loop_f: number | null; stagger_f: number }
  | { kind: "smoke"; plane: PlaneName; at: [number, number]; fill: string; n: number; rise: number; drift: number; r: [number, number]; period_f: number; opacity: number }
  | { kind: "flock"; plane: PlaneName; from: [number, number]; to: [number, number]; at_f: number; dur_f: number; n: number; size: number; spread: number; flap_f: number; fill: string }
  | { kind: "drift"; plane: PlaneName; box: [number, number, number, number]; n: number; r: [number, number]; vel: [number, number]; wobble: number; fill: string; opacity: number; twinkle: boolean }
  | { kind: "flow"; plane: PlaneName; path: [number, number][]; n: number; speed: number; r: number; fill: string; opacity: number };
export type Motion = MotionEntry[];
