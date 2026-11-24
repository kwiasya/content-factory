export type Box = { x: number; y: number; w: number; h: number };
export type LayoutKind = "letterbox" | "full";

type LayoutStyle = {
  layout: { picture: Box };
  layout_full: { picture: Box; frame_window: Box };
};

export const PHONE = { w: 668, h: 1170 };

export const insertBoxes = (style: LayoutStyle, kind: LayoutKind): { area: Box; content: Box } =>
  kind === "full"
    ? { area: style.layout_full.picture, content: style.layout_full.frame_window }
    : { area: style.layout.picture, content: style.layout.picture };

export const phoneFit = (window: Box, titleBottom: number, gap: number, shrink: number): { scale: number; top: number } => {
  const center = window.y + window.h / 2;
  const top = center - PHONE.h / 2;
  if (top >= titleBottom + gap) return { scale: 1, top };
  return { scale: shrink, top: center - (shrink * PHONE.h) / 2 };
};

export const phoneFrame = (box: Box | undefined, scale: number | undefined): { flexShrink?: number; scale?: string } => ({
  ...(box ? { flexShrink: 0 } : {}),
  ...(scale === undefined || scale === 1 ? {} : { scale: String(scale) }),
});
