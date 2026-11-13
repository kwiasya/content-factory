import React from "react";
import { tokens } from "../theme.ts";
import { CardFrame, Run, usePlacedCard } from "./CardFrame";
import type { CardProps } from "./index.ts";

export const TitleCard: React.FC<CardProps> = (props) => {
  const { card, f, size } = props;
  const got = usePlacedCard(props);
  if (!got) return null;
  const { placed, fonts } = got;
  const dp = tokens.dp;
  const ink = tokens.color("ink");
  const paper = tokens.color("paper");
  const slam = dp.type.slam;
  const hf = dp.type.card_header;
  const [sx, sy] = slam.shadow;
  const mis = dp.splash.misregister_px;
  const inkStroke = { color: ink, width: slam.stroke_px };
  const chip = placed.chip;
  const cl = dp.mg.card[tokens.preset(props.aspect)];
  return (
    <CardFrame placed={placed} f={f} card={card} size={size} shadow={[sx, sy]}>
      {chip ? (
        <g>
          <rect x={dp.mg.shadow[0]} y={dp.mg.shadow[1]} width={chip.w + cl.pad} height={chip.size * dp.mg.card.chip_line_height} rx={dp.mg.radius.chip} fill={ink} />
          <rect width={chip.w + cl.pad} height={chip.size * dp.mg.card.chip_line_height} rx={dp.mg.radius.chip} fill={paper} stroke={ink} strokeWidth={dp.mg.stroke} />
          <Run run={chip} font={fonts.mono} weight={dp.type.number.weight} fill={ink} />
        </g>
      ) : null}
      {placed.header.map((r, i) => (
        <g key={`s${i}`}>
          <Run run={r} font={fonts.slam} weight={slam.weight} fill={ink} stroke={inkStroke} dx={sx} dy={sy} />
          <Run run={r} font={fonts.slam} weight={slam.weight} fill={ink} stroke={inkStroke} />
          <Run run={r} font={fonts.slam} weight={slam.weight} fill={paper} dx={mis} dy={-mis} />
        </g>
      ))}
      {placed.body.map((r, i) => (
        <Run key={`b${i}`} run={r} font={fonts.body} weight={dp.type.card.weight} fill={tokens.color(hf.fill ?? "paper")} stroke={{ color: tokens.color(hf.stroke_color ?? "ink"), width: hf.stroke_px ?? 0 }} />
      ))}
    </CardFrame>
  );
};
