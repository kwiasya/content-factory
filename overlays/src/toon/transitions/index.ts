import type React from "react";
import type { Aspect, ToonTimeline, Transition, TransitionKind } from "../timeline.ts";
import { HalftoneDither } from "./HalftoneDither";
import { InkWipe } from "./InkWipe";
import { PanelSlide } from "./PanelSlide";
import { SpotFlash } from "./SpotFlash";

export type TransitionProps = { timeline: ToonTimeline; tr: Transition; aspect: Aspect; i: number };

export const TRANSITIONS: Record<TransitionKind, React.FC<TransitionProps>> = {
  ink_wipe: InkWipe,
  panel_slide: PanelSlide,
  halftone_dither: HalftoneDither,
  spot_flash: SpotFlash,
};
