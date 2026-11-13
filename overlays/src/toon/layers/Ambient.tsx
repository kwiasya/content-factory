import React from "react";
import type { Prim } from "../motion.ts";

export const AmbientPrims: React.FC<{ prims: Prim[]; world: (hex: string) => string; id: string }> = ({ prims, world, id }) => (
  <>
    {prims.map((p, i) =>
      p.el === "ellipse" ? (
        <ellipse key={`${id}-${i}`} cx={p.cx} cy={p.cy} rx={p.rx} ry={p.ry} fill={world(p.fill)} opacity={p.opacity} />
      ) : (
        <path key={`${id}-${i}`} d={p.d} fill={world(p.fill)} opacity={p.opacity} />
      ),
    )}
  </>
);
