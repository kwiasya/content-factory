// Quote cards: which voice-over lines are quoted and where a card's parts sit.
// Pure (node --test); GameShort draws them.

import type { GameShortProps, QuoteCard } from "./types.ts";

/** Every quote card of the Video, `quote` first, then `quotes`, in time order; two cards may not
 * quote the same line or overlap in time. */
export const quoteCards = (p: Pick<GameShortProps, "quote" | "quotes">): QuoteCard[] => {
  const all = [...(p.quote ? [p.quote] : []), ...(p.quotes ?? [])].sort((a, b) => a.from - b.from);
  for (let i = 1; i < all.length; i++) {
    if (all[i].line === all[i - 1].line) throw new Error(`gameshort: two quote cards quote line ${all[i].line}`);
    if (all[i].from < all[i - 1].to) throw new Error(`gameshort: quote cards ${all[i - 1].line} and ${all[i].line} overlap in time`);
  }
  return all;
};

export type QuoteTokens = { top_y: number; photo_size: number; photo_gap_px: number; max_w: number };

export type WaveTokens = { wave_h: number; wave_window_f: number; wave_pts_per_f: number };

/** The photo's box on the card: a square of photo_size without a known size; otherwise the image's own aspect,
 * as large as fits in max_w × photo_size. */
export const photoBox = (size: [number, number] | null | undefined, Q: QuoteTokens): { w: number; h: number } => {
  if (!size) return { w: Q.photo_size, h: Q.photo_size };
  const ar = size[0] / size[1];
  const w = Math.min(Q.max_w, Q.photo_size * ar);
  return { w: Math.round(w), h: Math.round(w / ar) };
};

/** Top of the photo (when there is one) and of the quoted words; `photoH` is the photo box's height. */
export const quoteTops = (photoH: number | null, Q: QuoteTokens): { photo: number | null; words: number } =>
  photoH !== null ? { photo: Q.top_y, words: Q.top_y + photoH + Q.photo_gap_px } : { photo: null, words: Q.top_y };

/** Loudness per frame (0..1, normalised to the loudest frame) from mono samples: RMS over each frame's samples,
 * raised to `gamma` so quiet syllables still move the line. */
export const frameEnvelope = (samples: ArrayLike<number>, perFrame: number, gamma = 0.5): number[] => {
  const n = Math.floor(samples.length / perFrame);
  const rms = Array.from({ length: n }, (_, i) => {
    let a = 0;
    for (let k = i * perFrame; k < (i + 1) * perFrame; k++) a += samples[k] * samples[k];
    return Math.sqrt(a / perFrame);
  });
  const top = Math.max(1e-9, ...rms);
  return rms.map((v) => Math.round(Math.pow(v / top, gamma) * 1000) / 1000);
};

/** The waveform as a zigzag across a w × h box, scrolling right to left: the last `wave_window_f` frames up to
 * frame `f`, `wave_pts_per_f` points each, alternating above and below the centre line by that frame's loudness.
 * Before the line starts (or with a silent frame) it is flat; a small floor keeps a visible line. */
export const waveLine = (env: number[], f: number, w: number, h: number, W: WaveTokens): { x: number; y: number }[] => {
  const n = W.wave_window_f * W.wave_pts_per_f;
  const pts: { x: number; y: number }[] = [];
  for (let i = 0; i <= n; i++) {
    const fr = Math.floor(f - W.wave_window_f + i / W.wave_pts_per_f);
    const a = fr >= 0 && fr < env.length ? env[fr] : 0;
    const amp = Math.max(0.03, a) * (h / 2);
    pts.push({ x: (i / n) * w, y: h / 2 + (i % 2 ? -amp : amp) });
  }
  return pts;
};
