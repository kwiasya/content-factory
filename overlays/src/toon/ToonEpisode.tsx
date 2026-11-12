import React from "react";
import { AbsoluteFill, Sequence, useCurrentFrame, useVideoConfig } from "remotion";
import { Caption } from "./Caption";
import { faceBoxes } from "./faceBoxes.ts";
import { aspectInfo, RefCanvas, refSize, ShotCards, ShotPicture } from "./ToonShot";
import { tokens } from "./theme.ts";
import type { Aspect, Shot, ToonTimeline } from "./timeline.ts";
import { TRANSITIONS } from "./transitions/index.ts";

export type ToonEpisodeProps = { timeline: ToonTimeline };

const ShotAt: React.FC<{ timeline: ToonTimeline; shot: Shot; aspect: Aspect; layer: "picture" | "cards" }> = ({ timeline, shot, aspect, layer }) => {
  const f = useCurrentFrame();
  return layer === "picture" ? (
    <ShotPicture timeline={timeline} shot={shot} aspect={aspect} f={f} />
  ) : (
    <ShotCards timeline={timeline} shot={shot} aspect={aspect} f={f} />
  );
};

const TransitionAt: React.FC<{ timeline: ToonTimeline; index: number; aspect: Aspect }> = ({ timeline, index, aspect }) => {
  const i = useCurrentFrame();
  const tr = timeline.transitions[index];
  const Kind = TRANSITIONS[tr.kind];
  return <Kind timeline={timeline} tr={tr} aspect={aspect} i={i} />;
};

export const ToonEpisode: React.FC<ToonEpisodeProps & { aspect: Aspect }> = ({ timeline, aspect }) => {
  const { fps } = useVideoConfig();
  const info = aspectInfo(timeline, aspect);
  const shots = timeline.shots.filter((s) => s.in_slice);
  const inSlice = new Set(shots.map((s) => s.id));
  return (
    <AbsoluteFill style={{ backgroundColor: tokens.color("paper") }}>
      {shots.map((s) => (
        <Sequence key={`p-${s.id}`} name={`${s.id} picture`} from={s.record_f} durationInFrames={s.dur_f} premountFor={fps}>
          <ShotAt timeline={timeline} shot={s} aspect={aspect} layer="picture" />
        </Sequence>
      ))}
      {timeline.transitions.map((tr, index) =>
        inSlice.has(tr.from) && inSlice.has(tr.to) ? (
          <Sequence key={`t-${tr.id}`} name={tr.id} from={tr.record_f} durationInFrames={tr.dur_f} premountFor={fps}>
            <TransitionAt timeline={timeline} index={index} aspect={aspect} />
          </Sequence>
        ) : null,
      )}
      {shots
        .filter((s) => s.has_cards)
        .map((s) => (
          <Sequence key={`c-${s.id}`} name={`${s.id} cards`} from={s.record_f} durationInFrames={s.dur_f} premountFor={fps}>
            <ShotAt timeline={timeline} shot={s} aspect={aspect} layer="cards" />
          </Sequence>
        ))}
      {timeline.captions
        .filter((c) => c.aspects.includes(aspect) && inSlice.has(c.shot))
        .map((c) => (
          <Sequence key={`k-${c.id}`} name={c.id} from={c.record_f} durationInFrames={c.dur_f} premountFor={fps}>
            <RefCanvas info={info}>
              <Caption caption={c} aspect={aspect} width={refSize(info).width} faces={faceBoxes(timeline, aspect, c.record_f, c.dur_f, tokens.dp)} />
            </RefCanvas>
          </Sequence>
        ))}
    </AbsoluteFill>
  );
};

export const ToonEpisode9x16: React.FC<ToonEpisodeProps> = ({ timeline }) => <ToonEpisode timeline={timeline} aspect="9x16" />;
export const ToonEpisode16x9: React.FC<ToonEpisodeProps> = ({ timeline }) => <ToonEpisode timeline={timeline} aspect="16x9" />;
