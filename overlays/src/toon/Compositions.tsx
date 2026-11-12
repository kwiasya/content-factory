import React from "react";
import { Composition, type CalculateMetadataFunction } from "remotion";
import demo from "../../../formats/cartoon/demo/timeline.json";
import { findRig, rigSheetHeight, ToonRigSheet, type ToonRigSheetProps } from "./RigSheet";
import { assertTimeline, type ToonTimeline } from "./timeline.ts";
import { ToonCaption, type ToonCaptionProps } from "./ToonCaption";
import { ToonEpisode16x9, ToonEpisode9x16, type ToonEpisodeProps } from "./ToonEpisode";
import { aspectInfo, findShot, ToonShot, type ToonShotProps } from "./ToonShot";
import { findTransition, ToonTransition, type ToonTransitionProps } from "./ToonTransition";

const timeline = demo as unknown as ToonTimeline;

const canvas = (t: ToonTimeline, aspect: "9x16" | "16x9") => {
  const info = aspectInfo(t, aspect);
  return { width: info.width, height: info.height, fps: t.fps };
};

const shotMeta: CalculateMetadataFunction<ToonShotProps> = ({ props }) => {
  const t = assertTimeline(props.timeline);
  const shot = findShot(t, props.shotId);
  return { ...canvas(t, props.aspect), durationInFrames: shot.dur_f + 2 * t.handles_f };
};

const transitionMeta: CalculateMetadataFunction<ToonTransitionProps> = ({ props }) => {
  const t = assertTimeline(props.timeline);
  return { ...canvas(t, props.aspect), durationInFrames: findTransition(t, props.transitionId).dur_f };
};

const captionMeta: CalculateMetadataFunction<ToonCaptionProps> = ({ props }) => {
  const t = assertTimeline(props.timeline);
  return { ...canvas(t, props.aspect), durationInFrames: 1 };
};

const episodeMeta =
  (aspect: "9x16" | "16x9"): CalculateMetadataFunction<ToonEpisodeProps> =>
  ({ props }) => {
    const t = assertTimeline(props.timeline);
    return { ...canvas(t, aspect), durationInFrames: t.duration_f };
  };

const rigSheetMeta: CalculateMetadataFunction<ToonRigSheetProps> = ({ props }) => {
  const t = assertTimeline(props.timeline);
  return { width: 1920, height: Math.ceil(rigSheetHeight(findRig(t, props.rigId)) / 2) * 2, fps: t.fps, durationInFrames: 1 };
};

export const ToonCompositions: React.FC = () => (
  <>
    <Composition
      id="ToonShot"
      component={ToonShot}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={1}
      defaultProps={{ timeline, shotId: "s01", aspect: "9x16", pass: "picture" } as ToonShotProps}
      calculateMetadata={shotMeta}
    />
    <Composition
      id="ToonTransition"
      component={ToonTransition}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={1}
      defaultProps={{ timeline, transitionId: "t-s03", aspect: "9x16" } as ToonTransitionProps}
      calculateMetadata={transitionMeta}
    />
    <Composition
      id="ToonCaption"
      component={ToonCaption}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={1}
      defaultProps={{ timeline, captionId: "s01.c1", aspect: "9x16" } as ToonCaptionProps}
      calculateMetadata={captionMeta}
    />
    <Composition
      id="Toon-9x16"
      component={ToonEpisode9x16}
      width={1080}
      height={1920}
      fps={30}
      durationInFrames={1}
      defaultProps={{ timeline }}
      calculateMetadata={episodeMeta("9x16")}
    />
    <Composition
      id="Toon-16x9"
      component={ToonEpisode16x9}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={1}
      defaultProps={{ timeline }}
      calculateMetadata={episodeMeta("16x9")}
    />
    <Composition
      id="ToonRigSheet"
      component={ToonRigSheet}
      width={1920}
      height={1080}
      fps={30}
      durationInFrames={1}
      defaultProps={{ timeline, rigId: "milo" } as ToonRigSheetProps}
      calculateMetadata={rigSheetMeta}
    />
  </>
);
