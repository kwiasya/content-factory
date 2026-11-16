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
