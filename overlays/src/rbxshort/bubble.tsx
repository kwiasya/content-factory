import { Easing, interpolate } from "remotion";
import world from "../../../formats/roblox-world/style.json";
import { bubblesPlace } from "./layout";
import type { BubbleFrame } from "./layout";
import type { Bubble } from "./types";

const tokens = world.bubble;
const emojiFamily = world.fonts.emoji.family;

const replaced = (bubbles: Bubble[], { role, at }: Bubble) =>
  bubbles.findIndex((other) => other.role === role && other.at + other.frames === at);

export const placeBubbles = (bubbles: Bubble[]): { place: BubbleFrame[]; swapIn: boolean; swapOut: boolean }[] => {
  const follows = bubbles.map((bubble) => replaced(bubbles, bubble));
  const placed = bubblesPlace(bubbles.map(({ at, frames, emoji, head }, index) => ({
    at, frames, count: emoji.length, head, ...(follows[index] >= 0 ? { follows: follows[index] } : {}),
  })), tokens);
  return placed.map((place, index) => ({
    place, swapIn: follows[index] >= 0, swapOut: follows.includes(index),
  }));
};

export const EmojiBubble = ({ bubble, place, swapIn, swapOut, frame }: {
  bubble: Bubble;
  place: BubbleFrame[];
  swapIn: boolean;
  swapOut: boolean;
  frame: number;
}) => {
  const local = frame - bubble.at;
  const { x0, y0, x1, y1, tip } = place[local];
  const w = x1 - x0;
  const h = y1 - y0;
  const radius = h / 2;
  const baseX = Math.min(Math.max(tip[0], x0 + radius), x1 - radius);
  const half = tokens.tail_px * 0.6;
  const tail = tip[1] > y1 ? `${baseX - half},${y1 - 2} ${baseX + half},${y1 - 2} ${tip[0]},${tip[1]}` : null;
  const grow = interpolate(local, [0, swapIn ? tokens.out_f : tokens.pop_f], [swapIn ? 0.85 : 0, 1], {
    easing: Easing.out(Easing.back(1.8)), extrapolateRight: "clamp",
  });
  const shrink = swapOut ? 1 : interpolate(local, [bubble.frames - tokens.out_f, bubble.frames], [1, 0], {
    easing: Easing.in(Easing.quad), extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });
  const scale = Math.min(grow, shrink);
  const stroke = tokens.outline_px * 2;

  return (
    <div style={{
      position: "absolute", inset: 0, scale: String(scale), opacity: shrink,
      transformOrigin: `${tip[0]}px ${tip[1]}px`, filter: `drop-shadow(${tokens.shadow})`,
    }}>
      <svg width="100%" height="100%" style={{ position: "absolute", inset: 0, overflow: "visible" }}>
        <rect x={x0} y={y0} width={w} height={h} rx={radius} fill={tokens.outline} stroke={tokens.outline} strokeWidth={stroke} />
        {tail && <polygon points={tail} fill={tokens.outline} stroke={tokens.outline} strokeWidth={stroke} strokeLinejoin="round" />}
        <rect x={x0} y={y0} width={w} height={h} rx={radius} fill={tokens.fill} />
        {tail && <polygon points={tail} fill={tokens.fill} />}
      </svg>
      <div style={{
        position: "absolute", left: x0, top: y0, width: w, height: h, boxSizing: "border-box", padding: tokens.pad_px,
        display: "flex", gap: tokens.gap_px, alignItems: "center", justifyContent: "center",
      }}>
        {bubble.emoji.map((emoji, index) => (
          <span key={index} style={{
            width: tokens.emoji_px, height: tokens.emoji_px, display: "flex", alignItems: "center",
            justifyContent: "center", fontFamily: `"${emojiFamily}"`, fontSize: tokens.emoji_px * 0.86, lineHeight: 1,
          }}>{emoji}</span>
        ))}
      </div>
    </div>
  );
};
