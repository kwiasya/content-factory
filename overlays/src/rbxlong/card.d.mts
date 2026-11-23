export const POV_FADE_F: number;
export function povCardStrength(offset: number, frames: number, fadeFrames: number): number;
export function povCardLayers(offset: number, frames: number, token: { still_dim: number; still_blur_px: number }): { dim: number; blur: number; text: number };
