export function povCardStrength(offset, frames, fadeFrames) {
  return Math.min(1, Math.max(0, (frames - offset) / (fadeFrames + 1)));
}
