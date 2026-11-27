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

export const bubblePlace = (
  head: (Head | null)[], count: number, style: BubbleStyle, sideAt?: "left" | "right",
): BubbleFrame[] => {
  const first = head.find((box) => box !== null);
  if (!first) throw new Error("A bubble has no head on any frame");
  let last = first;
  const held = head.map((box) => (last = box ?? last));
  const { w, h } = bubbleSize(count, style);
  const popX = centreX(first);
  const room = { left: popX - style.box.x0, right: style.box.x1 - popX };
  const side = sideAt ?? (room.right >= w || room.right >= room.left ? "right" : "left");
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

export type BubbleInput = { at: number; frames: number; count: number; head: (Head | null)[]; follows?: number };

const hits = (a: BubbleFrame, b: BubbleFrame, gap: number) =>
  a.x0 < b.x1 + gap && b.x0 < a.x1 + gap && a.y0 < b.y1 + gap && b.y0 < a.y1 + gap;

const moveClear = (frame: BubbleFrame, other: BubbleFrame, style: BubbleStyle): BubbleFrame => {
  const h = frame.y1 - frame.y0;
  const up = other.y0 - style.gap_px - h;
  const down = other.y1 + style.gap_px;
  const fitsUp = up >= style.box.y0;
  const fitsDown = down + h <= style.box.y1;
  const above = frame.y0 + frame.y1 <= other.y0 + other.y1;
  const top = (above ? fitsUp || !fitsDown : !fitsDown && fitsUp)
    ? Math.max(up, style.box.y0)
    : Math.min(down, style.box.y1 - h);
  return { ...frame, y0: top, y1: top + h };
};

const pickSide = (
  chain: (Head | null)[], own: number, count: number, style: BubbleStyle,
  clashes: (frames: BubbleFrame[]) => number, side?: "left" | "right",
): BubbleFrame[] => {
  const preferred = bubblePlace(chain, count, style, side).slice(-own);
  const other = bubblePlace(chain, count, style, preferred[0].side === "right" ? "left" : "right").slice(-own);
  return clashes(preferred) > 0 && clashes(other) < clashes(preferred) ? other : preferred;
};

export const bubblesPlace = (bubbles: BubbleInput[], style: BubbleStyle): BubbleFrame[][] => {
  const order = bubbles.map((_, index) => index).sort((a, b) => bubbles[a].at - bubbles[b].at || a - b);
  const placed: BubbleFrame[][] = [];
  const chains: (Head | null)[][] = [];
  const done: number[] = [];
  for (const index of order) {
    const { at, count, head, follows } = bubbles[index];
    const earlier = (frame: number) => done
      .map((other) => placed[other][at + frame - bubbles[other].at])
      .filter((box): box is BubbleFrame => box !== undefined);
    const clashes = (frames: BubbleFrame[]) =>
      frames.filter((frame, i) => earlier(i).some((other) => hits(frame, other, style.gap_px))).length;
    chains[index] = follows === undefined ? head : [...chains[follows], ...head];
    const sided = pickSide(chains[index], head.length, count, style, clashes,
      follows === undefined ? undefined : placed[follows][0].side);
    placed[index] = sided.map((frame, i) => earlier(i).reduce(
      (box, prior) => (hits(box, prior, style.gap_px) ? moveClear(box, prior, style) : box), frame,
    ));
    done.push(index);
  }
  return placed;
};

export const burnedTitle = ({ format, title }: { format?: string; title: string | null }): string | null =>
  format === "roblox-world" ? null : title;

type Stacked = { shot: string; role: string; at: number; frames: number };

export const bubbleFollows = (bubbles: Stacked[]): number[] =>
  bubbles.map(({ shot, role, at }) => bubbles.findIndex(
    (other) => other.shot === shot && other.role === role && other.at + other.frames === at,
  ));
