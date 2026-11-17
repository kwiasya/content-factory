// Pure loop-seam math. The Video loops through the creeper explosion: source frame
// `seam` is both the last frame and frame 0. Start: source seam..until from frame 0.
// End: source 0..seam over the last seam+1 frames. A flat smoke plate covers the seam
// frame fully (the explosion alone leaves a few percent of the frame open).

export type LoopTokens = {
  seam_frame: number;
  start_until_frame: number;
  plate_rise: number[];
  plate_fall: number[];
  voice_clear_before_s: number;
  voice_clear_after_s: number;
  /** The last word ends at least this long before the end explosion starts. */
  last_word_before_explosion_s: number;
  title_readable_by_s: number;
  title_cover_max: number;
  /** false: no flat smoke plate at the seam (a clip that covers the whole frame by itself). */
  plate?: boolean;
  /** Source frame shown on frame 0 (default seam_frame). seam_frame + 1 shows the seam frame only once, at the end:
   * for a clip that holds each picture n frames, the seam picture then holds n frames, not n + 1. */
  start_from_frame?: number;
};

/** style.json `loop` with one clip's own numbers over it (types.ts LoopOverride). */
export const loopFor = (base: LoopTokens, o?: Partial<Pick<LoopTokens, "seam_frame" | "start_until_frame" | "plate_rise" | "plate_fall" | "plate" | "start_from_frame">> | null): LoopTokens => {
  const t = { ...base, ...Object.fromEntries(Object.entries(o ?? {}).filter(([, v]) => v !== undefined && v !== null)) };
  if (t.start_until_frame <= t.seam_frame) throw new Error(`gameshort: loop start_until_frame ${t.start_until_frame} is not after seam_frame ${t.seam_frame}`);
  return t;
};

export type SeamFrame = { src: number | null; plate: number };

const lerp01 = (v: number, a: number, b: number): number => (v <= a ? 0 : v >= b ? 1 : (v - a) / (b - a));

/** Start segment length in frames (source seam..until inclusive). */
export const startLen = (t: LoopTokens, seam = t.seam_frame): number => t.start_until_frame - startFrom(t, seam) + 1;
/** Source frame shown on frame 0. */
export const startFrom = (t: LoopTokens, seam = t.seam_frame): number => t.start_from_frame ?? seam;
/** End segment length in frames (source 0..seam inclusive). */
export const endLen = (t: LoopTokens, seam = t.seam_frame): number => seam + 1;

export const seamAt = (f: number, dur: number, t: LoopTokens, seam = t.seam_frame): SeamFrame => {
  const endFrom = dur - endLen(t, seam);
  const on = t.plate !== false;
  if (f >= endFrom) {
    const src = f - endFrom;
    return { src, plate: on ? lerp01(src, t.plate_rise[0], t.plate_rise[1]) : 0 };
  }
  if (f < startLen(t, seam)) {
    const src = startFrom(t, seam) + f;
    return { src, plate: on ? 1 - lerp01(src, t.plate_fall[0], t.plate_fall[1]) : 0 };
  }
  return { src: null, plate: 0 };
};

/** The boom audio, in output frames: the tail (source seam..) starts the mix, the attack
 * (source 0..seam) ends it, so the two halves join sample-exactly across the loop.
 * Remotion delays an audio asset by whole milliseconds, so the attack must start on a
 * frame whose time is a whole millisecond (at 30 fps, a multiple of 3). The audio file
 * carries `pad` silent frames in front (pad >= 2 covers every case); trims count them. */
export const boomParts = (dur: number, seam: number, pad: number, fps = 30) => {
  if (fps !== 30) throw new Error(`gameshort: boom alignment is worked out for 30 fps, not ${fps}`);
  const want = dur - seam;
  const k = want % 3;
  if (k > pad) throw new Error(`gameshort: the boom audio needs ${k} silent frames in front, it has ${pad}`);
  return {
    tail: { from: 0, trimBefore: pad + seam },
    attack: { from: want - k, durationInFrames: seam + k, trimBefore: pad - k, trimAfter: pad + seam },
  };
};

export type Box = { x0: number; y0: number; x1: number; y1: number };

/** Explosion alpha per source frame on a coarse grid of the output canvas (values 0..255). */
export type CoverageMap = { grid: [number, number]; canvas: [number, number]; frames: Uint8Array[] };

/** Mean explosion alpha (0..1) over a box of the output canvas at a source frame. */
export const boxCoverage = (m: CoverageMap, src: number, b: Box): number => {
  const [gw, gh] = m.grid;
  const cw = m.canvas[0] / gw;
  const ch = m.canvas[1] / gh;
  const a = m.frames[src];
  if (!a) return 0;
  let tot = 0;
  let acc = 0;
  for (let j = 0; j < gh; j++) {
    const oy = Math.max(0, Math.min(b.y1, (j + 1) * ch) - Math.max(b.y0, j * ch));
    if (!oy) continue;
    for (let i = 0; i < gw; i++) {
      const ox = Math.max(0, Math.min(b.x1, (i + 1) * cw) - Math.max(b.x0, i * cw));
      const w = ox * oy;
      tot += w;
      acc += (w * a[j * gw + i]) / 255;
    }
  }
  return tot ? acc / tot : 0;
};

export type TimelineFacts = {
  fps: number;
  dur: number;
  words: { s: number; e: number; line: string }[];
  /** Times (s) when on-screen text elements are fully gone. */
  textOff: { what: string; t: number }[];
  titleIn: number | null;
  /** When the first text above the explosion (the first caption page) starts to show. */
  firstTextOn?: number | null;
  /** The hook title's ink box and the time it starts to fade; with the coverage map, the
   * title must be clear of the explosion from title_readable_by_s on. */
  title?: { box: Box; outAt: number } | null;
  coverage?: CoverageMap | null;
};

/** Loop rules that hold for every Video of the Format; returns problems, empty when fine. */
export const checkLoop = (x: TimelineFacts, t: LoopTokens, seam = t.seam_frame): string[] => {
  const out: string[] = [];
  const T = x.dur / x.fps;
  const endStart = (x.dur - endLen(t, seam)) / x.fps;
  // The opening smoke plate is gone on the first frame whose source frame reaches plate_fall's end.
  const plateGone = t.plate === false ? 0 : (t.plate_fall[1] - seam) / x.fps;
  if (x.dur < startLen(t, seam) + endLen(t, seam)) out.push(`duration ${x.dur} f is shorter than both explosion segments`);
  const lastE = Math.max(0, ...x.words.map((w) => w.e));
  if (x.words.length && lastE > endStart - t.last_word_before_explosion_s + 1e-9)
    out.push(`last word ends at ${lastE.toFixed(3)} s, later than ${t.last_word_before_explosion_s} s before the end explosion starts (${endStart.toFixed(3)} s)`);
  if (x.firstTextOn !== undefined && x.firstTextOn !== null && x.firstTextOn < plateGone - 1e-9)
    out.push(`text is on screen at ${x.firstTextOn.toFixed(3)} s, before the opening smoke plate is gone (${plateGone.toFixed(3)} s): the seam frame must be fully covered`);
  for (const w of x.words) {
    if (w.e > T - t.voice_clear_before_s + 1e-9 || w.s < t.voice_clear_after_s - 1e-9)
      out.push(`voice in ${w.line} at ${w.s.toFixed(3)}–${w.e.toFixed(3)} s falls in the seam's quiet window`);
  }
  for (const o of x.textOff) if (o.t > endStart + 1e-9) out.push(`${o.what} is still on screen at ${o.t.toFixed(3)} s, after the end explosion starts at ${endStart.toFixed(3)} s`);
  if (x.titleIn !== null && x.titleIn > t.title_readable_by_s + 1e-9) out.push(`hook title is fully in at ${x.titleIn.toFixed(3)} s, later than ${t.title_readable_by_s} s`);
  if (x.title) {
    if (!x.coverage) out.push("hook title: no explosion coverage map to check the title area (gameshort.mjs coverage)");
    else {
      const from = Math.round(t.title_readable_by_s * x.fps);
      const to = Math.min(Math.round(x.title.outAt * x.fps), startLen(t, seam) - 1);
      for (let f = from; f <= to; f++) {
        const c = boxCoverage(x.coverage, seamAt(f, x.dur, t, seam).src ?? -1, x.title.box);
        if (c > t.title_cover_max) {
          out.push(`hook title area is ${(c * 100).toFixed(1)} % covered by the explosion at frame ${f}, over ${(t.title_cover_max * 100).toFixed(1)} % after ${t.title_readable_by_s} s`);
          break;
        }
      }
    }
  }
  return out;
};
