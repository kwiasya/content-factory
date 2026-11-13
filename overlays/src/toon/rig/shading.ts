import { mixHex, type Deadprint } from "../tokens.ts";
import type { ActorEnv } from "../world.ts";
import type { FacePalette } from "./faceParts.ts";

export type Vec = [number, number];

export const lightVector = (keyDeg: number): Vec => {
  const r = (keyDeg * Math.PI) / 180;
  return [Math.sin(r), -Math.cos(r)];
};

const local = (v: Vec, k: number, flip: boolean): Vec => [v[0] * k * (flip ? -1 : 1), v[1] * k];

export const shadowShift = (keyDeg: number, offsetU: number, shade: number, flip: boolean): Vec | null =>
  shade <= 0 ? null : local(lightVector(keyDeg), offsetU * shade, flip);

export const tintFill = (hex: string, env: Pick<ActorEnv, "tint" | "register">): string =>
  env.register === "splash" ? hex : mixHex(hex, env.tint[0], env.tint[1]);

export const facePalette = (skin: string, env: Pick<ActorEnv, "tint" | "register">, dp: Deadprint): FacePalette => ({
  ink: dp.color.ink,
  eye: dp.color.character_palette.eye_white,
  skin: tintFill(skin, env),
  teeth: dp.color.paper,
  tongue: dp.color.character_palette.tongue,
});

export type SplashLook = { halftone: { dot: number; angle: number; ratio: number; color: string; opacity: number }; rimShift: Vec; misregister: Vec };

export const splashLook = (env: Pick<ActorEnv, "splashInk" | "keyDeg">, dp: Deadprint, scale: number, flip: boolean): SplashLook => {
  const m = dp.splash.misregister_px / scale;
  return {
    halftone: {
      dot: dp.splash.halftone_dot,
      angle: dp.splash.halftone_angle,
      ratio: dp.splash.halftone_dot_ratio,
      color: mixHex(env.splashInk, dp.color.ink, dp.splash.halftone_ink_mix),
      opacity: dp.splash.halftone_opacity,
    },
    rimShift: local(lightVector(env.keyDeg), dp.splash.rim_u + dp.character.line_u.outer, flip),
    misregister: [m * (flip ? -1 : 1), m * dp.splash.misregister_y],
  };
};

export const contactShadow = (rig: { contact?: Vec | null }, dp: Deadprint): Vec | null =>
  rig.contact === null ? null : (rig.contact ?? dp.character.shadow.contact_u);
