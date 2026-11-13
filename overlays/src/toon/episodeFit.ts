import { shotCameraAt } from "./camera.ts";
import { captionBand, captionPieces, fitCaption, type Measure } from "./captionFit.ts";
import { layoutCard, worldAnchor, type CardMeasures } from "./cardLayout.ts";
import { faceBoxes } from "./faceBoxes.ts";
import type { Aspect, ToonTimeline } from "./timeline.ts";
import type { ToonTokens } from "./tokens.ts";

export type FitMeasures = { card: CardMeasures; caption: Measure };

const perGlyph = (k: number): Measure => (text, size) => Array.from(text).length * size * k;

export const estimatedMeasures: FitMeasures = {
  card: { header: perGlyph(0.5), body: perGlyph(0.5), mono: perGlyph(0.6), slam: perGlyph(0.95) },
  caption: perGlyph(0.5),
};

export const fitEpisode = (t: ToonTimeline, aspect: Aspect, tokens: ToonTokens, m: FitMeasures): string[] => {
  const dp = tokens.dp;
  const info = t.aspects[aspect];
  if (!info) return [];
  const size = { width: info.reference_width, height: (info.height * info.reference_width) / info.width };
  const out: string[] = [];
  const attempt = (what: string, run: () => unknown) => {
    try {
      run();
    } catch (e) {
      out.push(`${what}: ${(e as Error).message}`);
    }
  };
  for (const shot of t.shots) {
    const locationSize: [number, number] = shot.location === null ? [0, 0] : t.locations[shot.location].size;
    for (const card of shot.cards) {
      const faces = faceBoxes(t, aspect, shot.record_f + card.at_f, card.dur_f, dp);
      const seen = new Set<string>();
      for (let fc = 0; fc < card.dur_f; fc++) {
        const anchor = worldAnchor(card, shotCameraAt(shot, aspect, info, card.at_f + fc, dp), size, locationSize, dp.planes.stage);
        const key = JSON.stringify(anchor);
        if (seen.has(key)) continue;
        seen.add(key);
        attempt(`${shot.id} card ${card.id}`, () => layoutCard(card, aspect, size, tokens, m.card, faces, anchor));
      }
    }
  }
  for (const c of t.captions.filter((x) => x.aspects.includes(aspect))) {
    const faces = faceBoxes(t, aspect, c.record_f, c.dur_f, dp);
    attempt(`caption ${c.id}`, () => fitCaption(captionPieces(c), m.caption, captionBand(tokens, aspect, size.width), dp.type.caption, aspect, faces, c.id));
  }
  return [...new Set(out)];
};
