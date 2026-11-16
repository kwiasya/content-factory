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

export type QuoteTokens = { top_y: number; photo_size: number; photo_gap_px: number };

/** Top of the photo (when there is one) and of the quoted words. */
export const quoteTops = (photo: string | null | undefined, Q: QuoteTokens): { photo: number | null; words: number } =>
  photo ? { photo: Q.top_y, words: Q.top_y + Q.photo_size + Q.photo_gap_px } : { photo: null, words: Q.top_y };
