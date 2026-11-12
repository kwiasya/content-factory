import React from "react";
import { planeTransform, type CameraState } from "../camera.ts";
import { mixHex } from "../tokens.ts";
import { PLANES, type Location, type PlaneItem, type PlaneName, type SceneKey } from "../timeline.ts";
import { tokens } from "../theme.ts";

export type PlateProps = {
  id: string;
  location: Location;
  sceneKey: SceneKey;
  cam: CameraState;
  size: { width: number; height: number };
  actors: Partial<Record<PlaneName, React.ReactNode>>;
};

const Item: React.FC<{ item: PlaneItem; fill: string; gradient: string | null }> = ({ item, fill, gradient }) => {
  const paint = gradient ? `url(#${gradient})` : fill;
  if (item.type === "ellipse")
    return <ellipse cx={(item.x ?? 0) + (item.w ?? 0) / 2} cy={(item.y ?? 0) + (item.h ?? 0) / 2} rx={(item.w ?? 0) / 2} ry={(item.h ?? 0) / 2} fill={paint} />;
  if (item.type === "path") return <path d={item.d} fill={paint} />;
  return <rect x={item.x ?? 0} y={item.y ?? 0} width={item.w ?? 0} height={item.h ?? 0} fill={paint} />;
};

export const Plate: React.FC<PlateProps> = ({ id, location, sceneKey, cam, size, actors }) => {
  const dp = tokens.dp;
  const center: [number, number] = [location.size[0] / 2, location.size[1] / 2];
  const [tint, tintA] = sceneKey.tint;
  const world = (hex: string, plane: PlaneName) => {
    const pt = dp.planes[plane];
    const hazed = mixHex(mixHex(hex, sceneKey.haze, pt.haze), tint, tintA);
    return pt.darken ? mixHex(hazed, tokens.color("ink"), pt.darken) : hazed;
  };
  return (
    <>
      {PLANES.map((plane) => {
        const pt = dp.planes[plane];
        const tr = planeTransform(cam, pt, size, center);
        const items = location.planes[plane] ?? [];
        const m = pt.blur * 3;
        return (
          <svg
            key={plane}
            width={size.width + 2 * m}
            height={size.height + 2 * m}
            style={{ position: "absolute", left: -m, top: -m, filter: pt.blur ? `blur(${pt.blur}px)` : undefined }}
          >
            <defs>
              {items.map((item, i) =>
                item.fill === "sky" ? (
                  <linearGradient key={i} id={`sky-${id}-${plane}-${i}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0" stopColor={world(sceneKey.sky[0], plane)} />
                    <stop offset="1" stopColor={world(sceneKey.sky[1], plane)} />
                  </linearGradient>
                ) : null,
              )}
            </defs>
            <g transform={`translate(${tr.tx + m} ${tr.ty + m}) scale(${tr.scale})`}>
              {items.map((item, i) => (
                <Item
                  key={i}
                  item={item}
                  fill={world(item.fill === "haze" ? sceneKey.haze : item.fill, plane)}
                  gradient={item.fill === "sky" ? `sky-${id}-${plane}-${i}` : null}
                />
              ))}
              {actors[plane]}
            </g>
          </svg>
        );
      })}
    </>
  );
};
