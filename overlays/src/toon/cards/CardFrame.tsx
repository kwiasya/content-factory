import React, { useMemo } from "react";
import { planeTransform } from "../camera.ts";
import { layoutCard, type PlacedCard, type TextRun } from "../cardLayout.ts";
import { stampScale } from "../ease.ts";
import { tokens } from "../theme.ts";
import { canvasMeasure, useFaces } from "../useFonts.ts";
import type { CardProps } from "./index.ts";

export type CardFonts = { header: string; body: string; mono: string; slam: string };

const peelPoints = (p: number, w: number, h: number): string => {
  const k = 1 - 2 * p;
  const pts =
    k >= 0
      ? [[0, 0], [k * w, 0], [w, (1 - k) * h], [w, h], [0, h]]
      : [[0, -k * h], [(1 + k) * w, h], [0, h]];
  return pts.map(([x, y]) => `${x},${y}`).join(" ");
};

export const usePlacedCard = ({ card, aspect, size, cam, location, faces }: CardProps): { placed: PlacedCard; fonts: CardFonts } | null => {
  const dp = tokens.dp;
  const faceList = [dp.type.card_header, dp.type.card, dp.type.number, dp.type.slam];
  const { fonts, ready } = useFaces(faceList);
  return useMemo(() => {
    if (!ready) return null;
    const [header, body, mono, slam] = fonts;
    const m = {
      header: canvasMeasure(header, dp.type.card_header.weight),
      body: canvasMeasure(body, dp.type.card.weight),
      mono: canvasMeasure(mono, dp.type.number.weight),
      slam: canvasMeasure(slam, dp.type.slam.weight),
    };
    let anchor: [number, number] | null = null;
    if (card.anchor === "world" && card.x !== null && card.y !== null) {
      const tr = planeTransform(cam, dp.planes.stage, size, [location.size[0] / 2, location.size[1] / 2]);
      anchor = [card.x * tr.scale + tr.tx, card.y * tr.scale + tr.ty];
    }
    const placed = layoutCard(card, aspect, size, tokens, m, faces, anchor);
    return { placed, fonts: { header: header.css, body: body.css, mono: mono.css, slam: slam.css } };
  }, [ready, fonts, card, aspect, size, cam, location, faces, dp]);
};

export const Run: React.FC<{ run: TextRun; font: string; weight: number; fill: string; stroke?: { color: string; width: number }; dx?: number; dy?: number }> = ({
  run,
  font,
  weight,
  fill,
  stroke,
  dx = 0,
  dy = 0,
}) => (
  <text
    x={run.x + dx}
    y={run.y + dy}
    textAnchor={run.anchor}
    dominantBaseline="central"
    fill={fill}
    stroke={stroke?.color}
    strokeWidth={stroke?.width}
    strokeLinejoin="round"
    paintOrder="stroke"
    style={{ fontFamily: font, fontWeight: weight, fontSize: run.size, whiteSpace: "pre", fontKerning: "normal" }}
  >
    {run.text}
  </text>
);

export const CardFrame: React.FC<{ placed: PlacedCard; f: number; card: CardProps["card"]; size: CardProps["size"]; shadow: [number, number]; children: React.ReactNode }> = ({
  placed,
  f,
  card,
  size,
  shadow,
  children,
}) => {
  const t = tokens.dp.timing_f;
  const { box, tilt } = placed;
  const peeling = card.out === "peel" && f >= card.dur_f - t.peel_out;
  const p = peeling ? Math.min(1, (f - (card.dur_f - t.peel_out) + 1) / t.peel_out) : 0;
  const s = stampScale(f, t);
  const cx = box.w / 2;
  const cy = box.h / 2;
  const clipId = `peel-${card.id}`;
  return (
    <svg width={size.width} height={size.height} style={{ position: "absolute", left: 0, top: 0, overflow: "visible" }}>
      {peeling ? (
        <defs>
          <clipPath id={clipId}>
            <polygon points={peelPoints(p, box.w + shadow[0], box.h + shadow[1])} />
          </clipPath>
        </defs>
      ) : null}
      <g transform={`translate(${box.x} ${box.y}) rotate(${tilt} ${cx} ${cy}) translate(${cx} ${cy}) scale(${s}) translate(${-cx} ${-cy})`}>
        <g clipPath={peeling ? `url(#${clipId})` : undefined}>{children}</g>
      </g>
    </svg>
  );
};
