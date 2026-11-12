import React from "react";
import { AbsoluteFill, useCurrentFrame } from "remotion";
import { cameraAt, type CameraState } from "./camera.ts";
import { CARDS } from "./cards/index.ts";
import { faceBoxes } from "./faceBoxes.ts";
import { Actor, type ActorEnv } from "./layers/Actor";
import { Fx } from "./layers/Fx";
import { Plate } from "./layers/Plate";
import { actorAt } from "./steps.ts";
import { tokens } from "./theme.ts";
import type { Aspect, AspectInfo, Location, PlaneName, Shot, ToonTimeline } from "./timeline.ts";
import { worldColor } from "./world.ts";

export type ToonShotProps = { timeline: ToonTimeline; shotId: string; aspect: Aspect; pass: "picture" | "cards" };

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

export const shotCamera = (t: ToonTimeline, shot: Shot, aspect: Aspect, f: number): CameraState => {
  const cam = shot.camera[aspect];
  if (!cam) throw new Error(`shot ${shot.id} has no camera for ${aspect}`);
  const fc = Math.min(Math.max(f, 0), shot.dur_f);
  return cameraAt(cam, fc, { timing: tokens.dp.timing_f, seed: shot.id, width: aspectInfo(t, aspect).reference_width });
};

const NO_PLATE: Location = { size: [0, 0], planes: {} };

export const shotLocation = (t: ToonTimeline, shot: Shot): Location => (shot.location === null ? NO_PLATE : t.locations[shot.location]);

const seedOf = (s: string) => [...s].reduce((a, c) => (a * 31 + c.charCodeAt(0)) % 9973, 7);

export const ShotPicture: React.FC<{ timeline: ToonTimeline; shot: Shot; aspect: Aspect; f: number }> = ({ timeline, shot, aspect, f }) => {
  const info = aspectInfo(timeline, aspect);
  const cam = shotCamera(timeline, shot, aspect, f);
  const location = shotLocation(timeline, shot);
  const splash = shot.register === "splash";
  const actors: Partial<Record<PlaneName, React.ReactNode[]>> = {};
  shot.actors.forEach((a, i) => {
    const rig = timeline.rigs[a.rig];
    const state = actorAt(a, rig, f, shot.dur_f, tokens.dp.steps.character, tokens.dp.timing_f);
    const plane = splash ? "stage" : a.plane;
    const env: ActorEnv = {
      tint: shot.key.tint,
      keyDeg: shot.key.key_deg,
      register: shot.register,
      rim: shot.key.rim ?? null,
      silhouette: plane === "fg" ? worldColor(tokens.color("ink_soft"), "fg", shot.key, tokens.dp) : null,
      deadpanFrom: shot.deadpan_from_f,
    };
    (actors[plane] ??= []).push(<Actor key={`${a.cast}-${i}`} rig={rig} state={state} scale={a.scale} env={env} />);
  });
  return (
    <AbsoluteFill style={{ backgroundColor: tokens.color("paper") }}>
      <RefCanvas info={info}>
        <Plate id={`${shot.id}-${aspect}`} location={location} sceneKey={shot.key} cam={cam} size={refSize(info)} actors={actors} />
        <Fx id={`${shot.id}-${aspect}`} seed={seedOf(shot.id)} />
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

export const ToonShot: React.FC<ToonShotProps> = ({ timeline, shotId, aspect, pass }) => {
  const frame = useCurrentFrame();
  const shot = findShot(timeline, shotId);
  const f = frame - timeline.handles_f;
  return pass === "cards" ? (
    <AbsoluteFill>
      <ShotCards timeline={timeline} shot={shot} aspect={aspect} f={f} />
    </AbsoluteFill>
  ) : (
    <ShotPicture timeline={timeline} shot={shot} aspect={aspect} f={f} />
  );
};
