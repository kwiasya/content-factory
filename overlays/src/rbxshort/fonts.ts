import { staticFile } from "remotion";
import style from "../../../formats/roblox-family/style.json";
import sources from "./font-sources.json";

const { fonts } = style;
const pendingFonts = new Map<boolean, Promise<unknown>>();

export const loadFonts = (local: boolean): Promise<unknown> => {
  const pending = pendingFonts.get(local);
  if (pending) return pending;
  // Title and card use different weights of the same variable font.
  const faces = [
    new FontFace(fonts.title.family, `url("${local ? staticFile(fonts.title.file) : sources.title.url}")`, {
      weight: `${fonts.title.weight} ${fonts.card.weight}`,
    }),
    new FontFace(fonts.emoji.family, `url("${local ? staticFile(fonts.emoji.file) : sources.emoji.url}")`),
  ];
  faces.forEach((face) => document.fonts.add(face));
  const ready = Promise.all(faces.map((face) => face.load()));
  pendingFonts.set(local, ready);
  return ready;
};

export const fontStack = (face: "title" | "card"): string =>
  `"${fonts[face].family}", "${fonts.emoji.family}", sans-serif`;

export const textMeasure = (face: "title" | "card") => {
  const context = document.createElement("canvas").getContext("2d");
  if (!context) throw new Error("Can't measure the Roblox family fonts");
  return (text: string, size: number) => {
    context.font = `${fonts[face].weight} ${size}px ${fontStack(face)}`;
    return context.measureText(text).width;
  };
};
