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

export type Head = [number, number, number, number];

export type BubbleStyle = {
  box: { x0: number; y0: number; x1: number; y1: number };
  emoji_px: number;
  pad_px: number;
  gap_px: number;
  tail_px: number;
  smooth_f: number;
};

export type BubbleFrame = {
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  side: "left" | "right";
  tip: [number, number];
};

export const bubbleSize = (count: number, style: BubbleStyle): { w: number; h: number } => ({
  w: count * style.emoji_px + (count - 1) * style.gap_px + 2 * style.pad_px,
  h: style.emoji_px + 2 * style.pad_px,
});

const clamp = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high);

const centreX = ([x0, , x1]: Head) => (x0 + x1) / 2;

export const bubblePlace = (head: (Head | null)[], count: number, style: BubbleStyle): BubbleFrame[] => {
  const first = head.find((box) => box !== null);
  if (!first) throw new Error("A bubble has no head on any frame");
  let last = first;
  const held = head.map((box) => (last = box ?? last));
  const { w, h } = bubbleSize(count, style);
  const popX = centreX(first);
  const room = { left: popX - style.box.x0, right: style.box.x1 - popX };
  const side = room.right >= w || room.right >= room.left ? "right" : "left";
  const anchors = held.map((box): [number, number] => [centreX(box), box[1]]);
  return anchors.map((_, i) => {
    const recent = anchors.slice(Math.max(0, i - style.smooth_f + 1), i + 1);
    const cx = recent.reduce((sum, [x]) => sum + x, 0) / recent.length;
    const y0 = recent.reduce((sum, [, y]) => sum + y, 0) / recent.length;
    const x0 = clamp(side === "right" ? cx : cx - w, style.box.x0, style.box.x1 - w);
    const top = clamp(y0 - style.tail_px - h, style.box.y0, style.box.y1 - h);
    return { x0, y0: top, x1: x0 + w, y1: top + h, side, tip: [cx, y0] };
  });
};

export const burnedTitle = ({ format, title }: { format?: string; title: string | null }): string | null =>
  format === "roblox-world" ? null : title;
