import { mixHex, type Deadprint } from "./tokens.ts";
import type { PlaneName, SceneKey } from "./timeline.ts";

export const worldColor = (hex: string, plane: PlaneName, key: Pick<SceneKey, "haze" | "tint">, dp: Deadprint): string => {
  const pt = dp.planes[plane];
  const hazed = key.haze ? mixHex(hex, key.haze, pt.haze) : hex;
  const tinted = mixHex(hazed, key.tint[0], key.tint[1]);
  return pt.darken ? mixHex(tinted, dp.color.ink, pt.darken) : tinted;
};
