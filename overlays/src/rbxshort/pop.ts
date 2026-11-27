import { Easing, interpolate } from "remotion";

export type PopTokens = { pop_f: number; out_f: number };

export const bubbleScale = (local: number, frames: number, swapIn: boolean, swapOut: boolean, tokens: PopTokens) => {
  const grow = interpolate(local, [0, swapIn ? tokens.out_f : tokens.pop_f], [swapIn ? 0.85 : 0, 1], {
    easing: Easing.out(Easing.back(1.8)), extrapolateRight: "clamp",
  });
  const shrink = swapOut ? 1 : interpolate(local, [frames - tokens.out_f, frames], [1, 0], {
    easing: Easing.in(Easing.quad), extrapolateLeft: "clamp", extrapolateRight: "clamp",
  });
  return { scale: grow * shrink, opacity: shrink };
};
