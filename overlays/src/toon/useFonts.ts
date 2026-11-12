import { useEffect, useMemo, useState } from "react";
import { cancelRender, useDelayRender } from "remotion";
import { loadFace, type LoadedFont } from "../fonts";
import type { Measure } from "./captionFit.ts";

export type Face = { family: string; weight: number };

export const useFaces = (faces: Face[]): { fonts: LoadedFont[]; ready: boolean } => {
  const key = faces.map((f) => `${f.family}|${f.weight}`).join(",");
  const fonts = useMemo(() => key.split(",").map((k) => {
    const [family, weight] = k.split("|");
    return loadFace(family, Number(weight));
  }), [key]);
  const { delayRender, continueRender } = useDelayRender();
  const [handle] = useState(() => delayRender(`cf-toon fonts ${key}`));
  const [ready, setReady] = useState(false);
  useEffect(() => {
    Promise.all(fonts.map((f) => f.ready)).then(
      () => {
        setReady(true);
        continueRender(handle);
      },
      (err) => cancelRender(new Error(`cf-toon font did not load (${key}): ${err}`)),
    );
  }, [fonts, handle, continueRender, key]);
  return { fonts, ready };
};

export const canvasMeasure = (font: LoadedFont, weight: number): Measure => {
  const ctx = document.createElement("canvas").getContext("2d");
  if (!ctx) throw new Error("cf-toon: no 2D canvas to measure text");
  return (text, size) => {
    ctx.font = `${weight} ${size}px ${font.css}`;
    return ctx.measureText(text).width;
  };
};
