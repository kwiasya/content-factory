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
  last_word_before_end_s: number;
  title_readable_by_s: number;
};

export type SeamFrame = { src: number | null; plate: number };

const lerp01 = (v: number, a: number, b: number): number => (v <= a ? 0 : v >= b ? 1 : (v - a) / (b - a));

/** Start segment length in frames (source seam..until inclusive). */
export const startLen = (t: LoopTokens, seam = t.seam_frame): number => t.start_until_frame - seam + 1;
/** End segment length in frames (source 0..seam inclusive). */
export const endLen = (t: LoopTokens, seam = t.seam_frame): number => seam + 1;

export const seamAt = (f: number, dur: number, t: LoopTokens, seam = t.seam_frame): SeamFrame => {
  const endFrom = dur - endLen(t, seam);
  if (f >= endFrom) {
    const src = f - endFrom;
    return { src, plate: lerp01(src, t.plate_rise[0], t.plate_rise[1]) };
  }
  if (f < startLen(t, seam)) {
    const src = seam + f;
    return { src, plate: 1 - lerp01(src, t.plate_fall[0], t.plate_fall[1]) };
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

export type TimelineFacts = {
  fps: number;
  dur: number;
  words: { s: number; e: number; line: string }[];
  /** Times (s) when on-screen text elements are fully gone. */
  textOff: { what: string; t: number }[];
  titleIn: number | null;
};

/** Loop rules that hold for every Video of the Format; returns problems, empty when fine. */
export const checkLoop = (x: TimelineFacts, t: LoopTokens, seam = t.seam_frame): string[] => {
  const out: string[] = [];
  const T = x.dur / x.fps;
  const endStart = (x.dur - endLen(t, seam)) / x.fps;
  if (x.dur < startLen(t, seam) + endLen(t, seam)) out.push(`duration ${x.dur} f is shorter than both explosion segments`);
  const lastE = Math.max(0, ...x.words.map((w) => w.e));
  if (x.words.length && lastE > T - t.last_word_before_end_s + 1e-9)
    out.push(`last word ends at ${lastE.toFixed(3)} s, later than ${t.last_word_before_end_s} s before the end (${(T - t.last_word_before_end_s).toFixed(3)} s)`);
  for (const w of x.words) {
    if (w.e > T - t.voice_clear_before_s + 1e-9 || w.s < t.voice_clear_after_s - 1e-9)
      out.push(`voice in ${w.line} at ${w.s.toFixed(3)}–${w.e.toFixed(3)} s falls in the seam's quiet window`);
  }
  for (const o of x.textOff) if (o.t > endStart + 1e-9) out.push(`${o.what} is still on screen at ${o.t.toFixed(3)} s, after the end explosion starts at ${endStart.toFixed(3)} s`);
  if (x.titleIn !== null && x.titleIn > t.title_readable_by_s + 1e-9) out.push(`hook title is fully in at ${x.titleIn.toFixed(3)} s, later than ${t.title_readable_by_s} s`);
  return out;
};
