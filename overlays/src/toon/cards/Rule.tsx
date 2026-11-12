import React from "react";
import { countAt, type Rect } from "../cardLayout.ts";
import { tokens } from "../theme.ts";
import { CardFrame, Run, usePlacedCard } from "./CardFrame";
import type { CardProps } from "./index.ts";

const AlertIcon: React.FC<{ r: Rect; ink: string; paper: string }> = ({ r, ink, paper }) => {
  const u = r.h / 42;
  const cx = r.x + r.w / 2;
  return (
    <g>
      <path d={`M${r.x},${r.y + r.h}L${cx},${r.y}L${r.x + r.w},${r.y + r.h}Z`} fill={paper} stroke={ink} strokeWidth={4 * u} strokeLinejoin="round" />
      <rect x={cx - 3 * u} y={r.y + 12 * u} width={6 * u} height={16 * u} rx={3 * u} fill={ink} />
      <circle cx={cx} cy={r.y + 35 * u} r={3.4 * u} fill={ink} />
    </g>
  );
};

export const RuleCard: React.FC<CardProps> = (props) => {
  const { card, f, size } = props;
  const got = usePlacedCard(props);
  if (!got) return null;
  const { placed, fonts } = got;
  const dp = tokens.dp;
  const ink = tokens.color("ink");
  const paper = tokens.color("paper");
  const hf = dp.type.card_header;
  const { box, strip } = placed;
  const shadow: [number, number] = [dp.mg.shadow[0], dp.mg.shadow[1]];
  const radius = dp.mg.radius.card;
  const stroke = dp.mg.stroke;
  const clipId = `face-${card.id}`;
  const number = placed.number ? { ...placed.number, text: countAt(placed.number.text, f, card.dur_f, dp.timing_f.counter_tick) } : null;
  return (
    <CardFrame placed={placed} f={f} card={card} size={size} shadow={shadow}>
      <defs>
        <clipPath id={clipId}>
          <rect width={box.w} height={box.h} rx={radius} />
        </clipPath>
      </defs>
      <rect x={shadow[0]} y={shadow[1]} width={box.w} height={box.h} rx={radius} fill={ink} />
      <rect width={box.w} height={box.h} rx={radius} fill={paper} />
      <rect width={box.w} height={strip} fill={card.ink} clipPath={`url(#${clipId})`} />
      <path d={`M0,${strip}H${box.w}`} stroke={ink} strokeWidth={stroke} />
      <rect width={box.w} height={box.h} rx={radius} fill="none" stroke={ink} strokeWidth={stroke} />
      {placed.icon ? <AlertIcon r={placed.icon} ink={ink} paper={paper} /> : null}
      {placed.header.map((r, i) => (
        <Run key={`h${i}`} run={r} font={fonts.header} weight={hf.weight} fill={tokens.color(hf.fill ?? "paper")} stroke={{ color: tokens.color(hf.stroke_color ?? "ink"), width: hf.stroke_px ?? 0 }} />
      ))}
      {placed.chip ? <Run run={placed.chip} font={fonts.mono} weight={dp.type.number.weight} fill={ink} /> : null}
      {number ? <Run run={number} font={fonts.mono} weight={dp.type.number.weight} fill={ink} /> : null}
      {placed.body.map((r, i) => (
        <Run key={`b${i}`} run={r} font={fonts.body} weight={dp.type.card.weight} fill={ink} />
      ))}
      {placed.foot ? <Run run={placed.foot} font={fonts.mono} weight={dp.type.number.weight} fill={tokens.color("ink_soft")} /> : null}
    </CardFrame>
  );
};
