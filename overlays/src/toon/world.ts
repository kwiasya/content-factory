import { mixHex, type Deadprint } from "./tokens.ts";
import type { Actor, PlaneName, SceneKey, Shot } from "./timeline.ts";

export const worldColor = (hex: string, plane: PlaneName, key: Pick<SceneKey, "haze" | "tint">, dp: Deadprint): string => {
  const pt = dp.planes[plane];
  const hazed = key.haze ? mixHex(hex, key.haze, pt.haze) : hex;
  const tinted = mixHex(hazed, key.tint[0], key.tint[1]);
  return pt.darken ? mixHex(tinted, dp.color.ink, pt.darken) : tinted;
};

export const isSilhouette = (actor: Pick<Actor, "plane">, shot: Pick<Shot, "register">): boolean => shot.register === "flat" && actor.plane === "fg";

export const splashInk = (key: Pick<SceneKey, "tint_ink">, dp: Deadprint): string => key.tint_ink ?? dp.color.ink_soft;

export type ActorEnv = {
  painted?: boolean;
  f: number;
  seed: string;
  tint: [string, number];
  keyDeg: number;
  register: "flat" | "splash";
  rim: string | null;
  silhouette: string | null;
  deadpanFrom: number | null;
  splashInk: string;
};

export const actorEnv = (shot: Shot, actor: Actor, index: number, f: number, dp: Deadprint): ActorEnv => ({
  f,
  seed: `${shot.id}|${actor.cast}|${index}`,
  tint: shot.key.tint,
  keyDeg: shot.key.key_deg,
  register: shot.register,
  rim: shot.key.rim ?? null,
  silhouette: isSilhouette(actor, shot) ? worldColor(dp.color.ink_soft, "fg", shot.key, dp) : null,
  deadpanFrom: shot.deadpan_from_f,
  splashInk: splashInk(shot.key, dp),
});
