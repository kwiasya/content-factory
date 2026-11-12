import type React from "react";
import type { CameraState } from "../camera.ts";
import type { FaceBox } from "../faceBoxes.ts";
import type { Aspect, Card, Location } from "../timeline.ts";
import { CountCard } from "./Count";
import { LabelCard } from "./Label";
import { RuleCard } from "./Rule";
import { TitleCard } from "./TitleCard";

export type CardProps = {
  card: Card;
  f: number;
  aspect: Aspect;
  size: { width: number; height: number };
  cam: CameraState;
  location: Location;
  faces: FaceBox[];
};

export const CARDS: Record<Card["kind"], React.FC<CardProps>> = {
  title: TitleCard,
  label: LabelCard,
  count: CountCard,
  rule: RuleCard,
};
