import React from "react";
import { tokens } from "../theme.ts";
import { CardFrame, Run, usePlacedCard } from "./CardFrame";
import type { CardProps } from "./index.ts";

export const LabelCard: React.FC<CardProps> = (props) => {
  const { card, f, size } = props;
  const got = usePlacedCard(props);
  if (!got) return null;
  const { placed, fonts } = got;
  const dp = tokens.dp;
  const ink = tokens.color("ink");
  const hf = dp.type.card_header;
  const { box } = placed;
  const shadow: [number, number] = [dp.mg.shadow[0], dp.mg.shadow[1]];
  const radius = dp.mg.radius.chip;
  return (
    <CardFrame placed={placed} f={f} card={card} size={size} shadow={shadow}>
      <rect x={shadow[0]} y={shadow[1]} width={box.w} height={box.h} rx={radius} fill={ink} />
      <rect width={box.w} height={box.h} rx={radius} fill={card.ink} stroke={ink} strokeWidth={dp.mg.stroke} />
      <Run run={placed.header[0]} font={fonts.header} weight={hf.weight} fill={tokens.color(hf.fill ?? "paper")} stroke={{ color: tokens.color(hf.stroke_color ?? "ink"), width: hf.stroke_px ?? 0 }} />
    </CardFrame>
  );
};
