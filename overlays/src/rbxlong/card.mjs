export function povCardStrength(offset, frames, fadeFrames) {
  return Math.min(1, Math.max(0, (frames - offset) / (fadeFrames + 1)));
}

export function povCardLayers(offset, frames, token) {
  const strength = povCardStrength(offset, frames, 5);
  return { dim: token.still_dim * strength, blur: token.still_blur_px * strength, text: strength };
}
