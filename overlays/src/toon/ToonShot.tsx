import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { planeTransform, shotCameraAt, type CameraState } from "./camera.ts";
import { CARDS } from "./cards/index.ts";
import { faceBoxes } from "./faceBoxes.ts";
import { burstCenter, whipStreaks } from "./fxMath.ts";
import { Actor } from "./layers/Actor";
import { Fx } from "./layers/Fx";
import { Plate } from "./layers/Plate";
import { SplashBurst } from "./layers/SplashBurst";
import { WhipStreaks } from "./layers/WhipStreaks";
import { shotActorAt } from "./steps.ts";
import { tokens } from "./theme.ts";
import type { Aspect, AspectInfo, Location, PlaneName, Shot, ToonTimeline } from "./timeline.ts";
import { actorEnv } from "./world.ts";

export type ShotDebug = { actors?: boolean; fx?: boolean };

export type ToonShotProps = { timeline: ToonTimeline; shotId: string; aspect: Aspect; pass: "picture" | "cards"; debug?: ShotDebug };

export const aspectInfo = (t: ToonTimeline, aspect: Aspect): AspectInfo => {
  const info = t.aspects[aspect];
  if (!info) throw new Error(`aspect ${aspect} is not in the timeline`);
  return info;
};

export const findShot = (t: ToonTimeline, id: string): Shot => {
  const s = t.shots.find((x) => x.id === id);
  if (!s) throw new Error(`unknown shot ${id}`);
  return s;
};

export const refSize = (info: AspectInfo) => {
  const s = info.width / info.reference_width;
  return { width: info.reference_width, height: info.height / s, scale: s };
};

export const RefCanvas: React.FC<{ info: AspectInfo; children: React.ReactNode }> = ({ info, children }) => {
  const r = refSize(info);
  return (
    <div style={{ position: "absolute", left: 0, top: 0, width: r.width, height: r.height, overflow: "hidden", transformOrigin: "0 0", scale: String(r.scale) }}>
      {children}
    </div>
  );
};

export const shotCamera = (t: ToonTimeline, shot: Shot, aspect: Aspect, f: number): CameraState =>
  shotCameraAt(shot, aspect, aspectInfo(t, aspect), f, tokens.dp);

const NO_PLATE: Location = { size: [0, 0], planes: {} };

export const shotLocation = (t: ToonTimeline, shot: Shot): Location => (shot.location === null ? NO_PLATE : t.locations[shot.location]);

const seedOf = (s: string) => [...s].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 9973, 7);

export const ShotPicture: React.FC<{ timeline: ToonTimeline; shot: Shot; aspect: Aspect; f: number; debug?: ShotDebug }> = ({ timeline, shot, aspect, f, debug }) => {
  const dp = tokens.dp;
  const info = aspectInfo(timeline, aspect);
  const size = refSize(info);
  const cam = shotCamera(timeline, shot, aspect, f);
  const splash = shot.register === "splash";
  const actors: Partial<Record<PlaneName, React.ReactNode[]>> = {};
  if (debug?.actors !== false)
    shot.actors.forEach((a, i) => {
      const rig = timeline.rigs[a.rig];
      const state = shotActorAt(shot, i, rig, f, dp);
      const plane = splash ? "stage" : a.plane;
      const env = actorEnv(shot, a, i, f, dp);
      env.painted = shot.location !== null && Object.values(timeline.locations[shot.location].planes).some((items) => items.some((item) => item.type === "image"));
      const actor = <Actor rig={rig} state={state} scale={a.scale} env={env} />;
      const clipId = `actor-clip-${shot.id}-${aspect}-${i}`;
      (actors[plane] ??= []).push(a.clip ? (
        <g key={`${a.cast}-${i}`}>
          <defs><clipPath id={clipId}><rect x={a.clip[0]} y={a.clip[1]} width={a.clip[2]} height={a.clip[3]} /></clipPath></defs>
          <g clipPath={`url(#${clipId})`}>{actor}</g>
        </g>
      ) : <React.Fragment key={`${a.cast}-${i}`}>{actor}</React.Fragment>);
    });
  const fx = debug?.fx !== false;
  const whip = fx && shot.camera[aspect]?.move?.kind === "whip";
  const streaks = whip ? whipStreaks(shotCamera(timeline, shot, aspect, f - 1), cam, size, dp.whip, `${shot.id}|${f}`) : [];
  const id = `${shot.id}-${aspect}`;
  const stage = planeTransform(cam, dp.planes.stage, size, [0, 0]);
  return (
    <AbsoluteFill style={{ backgroundColor: tokens.color("paper") }}>
      <RefCanvas info={info}>
        {splash ? (
          <>
            <SplashBurst id={id} sceneKey={shot.key} center={burstCenter(shot, timeline.rigs, cam, size, f, dp)} size={size} />
            <svg width={size.width} height={size.height} style={{ position: "absolute", left: 0, top: 0 }}>
              <g transform={`translate(${stage.tx} ${stage.ty}) scale(${stage.scale})`}>{actors.stage}</g>
            </svg>
          </>
        ) : (
          <Plate
            id={id}
            location={shotLocation(timeline, shot)}
            sceneKey={shot.key}
            cam={cam}
            size={size}
            actors={actors}
            f={f}
            durF={shot.dur_f}
            motion={shot.motion}
            seed={shot.id}
            deadpanFrom={shot.deadpan_from_f}
          />
        )}
        <WhipStreaks streaks={streaks} size={size} />
        {fx ? <Fx id={id} seed={seedOf(shot.id)} /> : null}
      </RefCanvas>
    </AbsoluteFill>
  );
};

export const ShotCards: React.FC<{ timeline: ToonTimeline; shot: Shot; aspect: Aspect; f: number }> = ({ timeline, shot, aspect, f }) => {
  const info = aspectInfo(timeline, aspect);
  const cam = shotCamera(timeline, shot, aspect, f);
  const location = shotLocation(timeline, shot);
  return (
    <RefCanvas info={info}>
      {shot.cards.map((card) => {
        const fc = f - card.at_f;
        if (fc < 0 || fc >= card.dur_f) return null;
        const Card = CARDS[card.kind];
        const faces = faceBoxes(timeline, aspect, shot.record_f + card.at_f, card.dur_f, tokens.dp);
        return <Card key={card.id} card={card} f={fc} aspect={aspect} size={refSize(info)} cam={cam} location={location} faces={faces} />;
      })}
    </RefCanvas>
  );
};

export const ToonShot: React.FC<ToonShotProps> = ({ timeline, shotId, aspect, pass, debug }) => {
  const frame = useCurrentFrame();
  const shot = findShot(timeline, shotId);
  const f = frame - timeline.handles_f;
  return pass === "cards" ? (
    <AbsoluteFill>
      <ShotCards timeline={timeline} shot={shot} aspect={aspect} f={f} />
    </AbsoluteFill>
  ) : (
    <ShotPicture timeline={timeline} shot={shot} aspect={aspect} f={f} debug={debug} />
  );
};
