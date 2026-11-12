import React from "react";
import { planeTransform } from "../camera.ts";
import { stampScale } from "../ease.ts";
import { tokens } from "../theme.ts";
import { canvasMeasure, useFaces } from "../useFonts.ts";
import type { CardProps } from "./index.ts";

const peelClip = (p: number): string => {
  const k = 1 - 2 * p;
  if (k >= 0) return `polygon(0% 0%, ${k * 100}% 0%, 100% ${(1 - k) * 100}%, 100% 100%, 0% 100%)`;
  return `polygon(0% ${-k * 100}%, ${(1 + k) * 100}% 100%, 0% 100%)`;
};

export const TitleCard: React.FC<CardProps> = ({ card, f, aspect, size, cam, location }) => {
  const dp = tokens.dp;
  const ink = tokens.color("ink");
  const headerFace = dp.type.card_header;
  const bodyFace = dp.type.card;
  const { fonts, ready } = useFaces([headerFace, bodyFace]);
  const layout = tokens.layout(aspect);
  const safe = tokens.safeZone(aspect);
  const preset = tokens.preset(aspect);
  const bodySize = bodyFace.size[preset];
  const pad = dp.mg.header_h / 2;
  const width = layout.caption_max_w;
  let left = size.width / 2 - width / 2;
  let top = layout.card_band ? layout.card_band[0] : safe.top;
  if (card.anchor === "world" && card.x !== null && card.y !== null) {
    const tr = planeTransform(cam, dp.planes.stage, size, [location.size[0] / 2, location.size[1] / 2]);
    left = card.x * tr.scale + tr.tx - width / 2;
    top = card.y * tr.scale + tr.ty;
  }
  const t = dp.timing_f;
  const peeling = card.out === "peel" && f >= card.dur_f - t.peel_out;
  const p = peeling ? (f - (card.dur_f - t.peel_out) + 1) / t.peel_out : 0;
  const [sx, sy] = dp.mg.shadow;
  if (!ready) return null;
  const header = card.header.toUpperCase();
  const headerMax = dp.mg.header_h * 0.72;
  const headerW = canvasMeasure(fonts[0], headerFace.weight)(header, headerMax);
  const headerSize = Math.min(headerMax, (headerMax * (width - 2 * pad)) / headerW);
  return (
    <div
      style={{
        position: "absolute",
        left,
        top,
        width,
        scale: String(stampScale(f, t)),
        transformOrigin: "50% 50%",
        clipPath: peeling ? peelClip(Math.min(p, 1)) : undefined,
      }}
    >
      <div
        style={{
          backgroundColor: tokens.color("paper"),
          border: `${dp.mg.stroke}px solid ${ink}`,
          borderRadius: dp.mg.radius.card,
          boxShadow: `${sx}px ${sy}px 0 ${ink}`,
          overflow: "hidden",
        }}
      >
        <div
          style={{
            height: dp.mg.header_h,
            backgroundColor: card.ink,
            borderBottom: `${dp.mg.stroke}px solid ${ink}`,
            display: "flex",
            alignItems: "center",
            paddingLeft: pad,
            paddingRight: pad,
            fontFamily: fonts[0].css,
            fontWeight: headerFace.weight,
            fontSize: headerSize,
            whiteSpace: "pre",
            color: ink,
            lineHeight: 1,
          }}
        >
          {header}
        </div>
        {card.body ? (
          <div style={{ padding: pad, fontFamily: fonts[1].css, fontWeight: bodyFace.weight, fontSize: bodySize, lineHeight: 1.1, color: ink }}>
            {card.body}
          </div>
        ) : null}
      </div>
    </div>
  );
};
