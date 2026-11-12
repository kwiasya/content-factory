import type { RigPart, Shape } from "./timeline.ts";

export type Dir = "up" | "down";

export const partBox = (shape: Shape, dir: Dir) => {
  const w = shape.w ?? 0;
  const h = shape.h ?? 0;
  return { x: -w / 2, y: dir === "up" ? -h : 0, w, h };
};

export const partDirections = (parts: RigPart[]): Record<string, Dir> => {
  const byId = new Map(parts.map((p) => [p.id, p]));
  const out: Record<string, Dir> = {};
  const dirOf = (p: RigPart): Dir => {
    if (out[p.id]) return out[p.id];
    const parent = p.parent ? byId.get(p.parent) : undefined;
    let dir: Dir = "up";
    if (parent) {
      const pd = dirOf(parent);
      const h = parent.shape.h ?? 0;
      const y = p.pivot[1];
      const atFar = pd === "up" ? y <= -h : y >= h;
      dir = atFar ? pd : "down";
    }
    out[p.id] = dir;
    return dir;
  };
  parts.forEach(dirOf);
  return out;
};
