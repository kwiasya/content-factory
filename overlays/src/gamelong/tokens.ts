// Style tokens of GameLong: the game-mechanics short's Marker style (colours, fonts, hand text)
// with the 16:9 layout of style.json `long_16x9` over it. No hex literal lives in this folder.
import styleJson from "../../../formats/game-mechanics-short/style.json" with { type: "json" };

const L = styleJson.long_16x9;

export const gl = {
  color: styleJson.color,
  fonts: styleJson.fonts,
  hand_text: styleJson.hand_text,
  canvas: L.canvas,
  safe: L.safe,
  caption: { ...styleJson.caption, ...L.caption },
  quote: { ...styleJson.quote, ...L.quote },
  note: { ...styleJson.note, ...L.note },
  timeline: L.timeline,
  diagram: L.diagram,
  chapter: L.chapter,
  card: L.card,
  cta: L.cta,
  corner_tag: L.corner_tag,
  mark: L.mark,
  inset: L.inset,
  tail: L.tail,
  plate: L.plate,
  section: L.section,
};

export type GlStyle = typeof gl;
