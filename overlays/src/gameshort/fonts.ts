// The two OFL faces of the Marker style, served from overlays/public/fonts/ (licences
// next to them). Loaded as FontFace so text can be measured before layout.
import { staticFile } from "remotion";
import { gs } from "./tokens";
import type { Measure } from "./captionFit";

export type FaceKey = keyof typeof gs.fonts;

let ready: Promise<unknown> | null = null;

export const loadGsFonts = (): Promise<unknown> => {
  if (ready) return ready;
  const faces = (Object.keys(gs.fonts) as FaceKey[]).map((k) => {
    const f = gs.fonts[k];
    const face = new FontFace(f.family, `url(${staticFile(f.file)})`, { weight: String(f.weight), style: "normal" });
    document.fonts.add(face);
    return face.load();
  });
  ready = Promise.all(faces);
  return ready;
};

export const css = (k: FaceKey): string => `"${gs.fonts[k].family}"`;

let ctx: CanvasRenderingContext2D | null = null;

/** Width of text in face k at size px (after loadGsFonts resolved). */
export const measureWith = (k: FaceKey): Measure => {
  const f = gs.fonts[k];
  return (text, size) => {
    if (!ctx) ctx = document.createElement("canvas").getContext("2d");
    if (!ctx) throw new Error("gameshort: no 2d canvas to measure text");
    ctx.font = `${f.weight} ${size}px "${f.family}"`;
    return ctx.measureText(text).width;
  };
};
