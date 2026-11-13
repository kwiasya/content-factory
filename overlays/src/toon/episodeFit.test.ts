import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { planeTransform, shotCameraAt } from "./camera.ts";
import { captionBand, captionPieces, fitCaption } from "./captionFit.ts";
import { layoutCard, type CardMeasures } from "./cardLayout.ts";
import { faceBoxes } from "./faceBoxes.ts";
import type { Aspect, ToonTimeline } from "./timeline.ts";
import { toonTokens } from "./tokens.ts";

const style = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8"));
const tokens = toonTokens(style);
const dp = tokens.dp;

const EPISODES = {
  demo: "../../../formats/cartoon/demo/timeline.json",
  full: "../../../tests/fixtures/toon/full/timeline.json",
  "style-frames": "../../../formats/cartoon/style-frames/timeline.json",
};

const per = (k: number) => (text: string, size: number) => Array.from(text).length * size * k;
const m: CardMeasures = { header: per(0.5), body: per(0.5), mono: per(0.6), slam: per(0.95) };
const captionMeasure = per(0.5);

const failures = (t: ToonTimeline, aspect: Aspect): string[] => {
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
    const location = shot.location === null ? { size: [0, 0] } : t.locations[shot.location];
    for (const card of shot.cards) {
      const faces = faceBoxes(t, aspect, shot.record_f + card.at_f, card.dur_f, dp);
      const seen = new Set<string>();
      for (let fc = 0; fc < card.dur_f; fc++) {
        let anchor: [number, number] | null = null;
        if (card.anchor === "world" && card.x !== null && card.y !== null) {
          const cam = shotCameraAt(shot, aspect, info, card.at_f + fc, dp);
          const tr = planeTransform(cam, dp.planes.stage, size, [location.size[0] / 2, location.size[1] / 2]);
          anchor = [card.x * tr.scale + tr.tx, card.y * tr.scale + tr.ty];
        }
        const key = JSON.stringify(anchor);
        if (seen.has(key)) continue;
        seen.add(key);
        attempt(`${shot.id} card ${card.id} f${fc}`, () => layoutCard(card, aspect, size, tokens, m, faces, anchor));
      }
    }
  }
  for (const c of t.captions.filter((x) => x.aspects.includes(aspect))) {
    const faces = faceBoxes(t, aspect, c.record_f, c.dur_f, dp);
    attempt(`caption ${c.id}`, () =>
      fitCaption(captionPieces(c), captionMeasure, captionBand(tokens, aspect, size.width), dp.type.caption, aspect, faces, c.id),
    );
  }
  return [...new Set(out.map((s) => s.replace(/ f\d+:/, ":")))];
};

for (const [name, rel] of Object.entries(EPISODES)) {
  for (const aspect of ["9x16", "16x9"] as const) {
    test(`every card and caption of the committed ${name} episode fits and clears every face in ${aspect} (estimated advance widths, exact for the mono faces)`, () => {
      const t: ToonTimeline = JSON.parse(fs.readFileSync(new URL(rel, import.meta.url), "utf8"));
      assert.deepEqual(failures(t, aspect), []);
    });
  }
}
