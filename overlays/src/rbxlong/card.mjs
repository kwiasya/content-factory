export const POV_SLIDE_F = 5;

export function povCardStrength(offset, frames, slideFrames) {
  return Math.min(1, Math.max(0, Math.min(offset + 1, frames - offset) / (slideFrames + 1)));
}

export function povBarTop(offset, frames, height) {
  return height * (povCardStrength(offset, frames, POV_SLIDE_F) - 1);
}
