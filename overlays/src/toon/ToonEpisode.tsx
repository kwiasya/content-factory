import React from "react";
import { AbsoluteFill, Sequence, useCurrentFrame, useVideoConfig } from "remotion";
import { Caption } from "./Caption";
import { LineSub } from "./LineSub";
import { episodeLayers, type EpisodeLayers } from "./episodeLayers.ts";
import { faceBoxes } from "./faceBoxes.ts";
import { aspectInfo, RefCanvas, refSize, ShotCards, ShotPicture, type ShotDebug } from "./ToonShot";
import { tokens } from "./theme.ts";
import type { Aspect, Shot, ToonTimeline } from "./timeline.ts";
import { TRANSITIONS } from "./transitions/index.ts";

export type ToonEpisodeProps = { timeline: ToonTimeline; layers?: EpisodeLayers };

const ShotAt: React.FC<{ timeline: ToonTimeline; shot: Shot; aspect: Aspect; layer: "picture" | "cards"; debug?: ShotDebug }> = ({ timeline, shot, aspect, layer, debug }) => {
  const f = useCurrentFrame();
  return layer === "picture" ? (
    <ShotPicture timeline={timeline} shot={shot} aspect={aspect} f={f} debug={debug} />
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

export const ToonEpisode: React.FC<ToonEpisodeProps & { aspect: Aspect }> = ({ timeline, aspect, layers = "all" }) => {
  const { fps } = useVideoConfig();
  const plan = episodeLayers(layers);
  const info = aspectInfo(timeline, aspect);
  const shots = timeline.shots.filter((s) => s.in_slice);
  const inSlice = new Set(shots.map((s) => s.id));
  return (
    <AbsoluteFill style={{ backgroundColor: tokens.color("paper") }}>
      {shots.map((s) => (
        <Sequence key={`p-${s.id}`} name={`${s.id} picture`} from={s.record_f} durationInFrames={s.dur_f} premountFor={fps}>
          <ShotAt timeline={timeline} shot={s} aspect={aspect} layer="picture" debug={plan.debug} />
        </Sequence>
      ))}
      {timeline.transitions.map((tr, index) =>
        plan.transitions && inSlice.has(tr.from) && inSlice.has(tr.to) ? (
          <Sequence key={`t-${tr.id}`} name={tr.id} from={tr.record_f} durationInFrames={tr.dur_f} premountFor={fps}>
            <TransitionAt timeline={timeline} index={index} aspect={aspect} />
          </Sequence>
        ) : null,
      )}
      {shots
        .filter((s) => plan.cards && s.has_cards)
        .map((s) => (
          <Sequence key={`c-${s.id}`} name={`${s.id} cards`} from={s.record_f} durationInFrames={s.dur_f} premountFor={fps}>
            <ShotAt timeline={timeline} shot={s} aspect={aspect} layer="cards" />
          </Sequence>
        ))}
      {timeline.captions
        .filter((c) => plan.captions && c.aspects.includes(aspect) && inSlice.has(c.shot))
        .map((c) => (
          <Sequence key={`k-${c.id}`} name={c.id} from={c.record_f} durationInFrames={c.dur_f} premountFor={fps}>
            <RefCanvas info={info}>
              <Caption caption={c} aspect={aspect} width={refSize(info).width} faces={faceBoxes(timeline, aspect, c.record_f, c.dur_f, tokens.dp)} />
            </RefCanvas>
          </Sequence>
        ))}
      {(timeline.subs ?? [])
        .filter((s) => plan.captions && inSlice.has(s.shot))
        .map((s) => (
          <Sequence key={`s-${s.id}`} name={s.id} from={s.record_f} durationInFrames={s.dur_f} premountFor={fps}>
            <RefCanvas info={info}>
              <LineSub sub={s} aspect={aspect} width={refSize(info).width} faces={faceBoxes(timeline, aspect, s.record_f, s.dur_f, tokens.dp)} />
            </RefCanvas>
          </Sequence>
        ))}
    </AbsoluteFill>
  );
};

export const ToonEpisode9x16: React.FC<ToonEpisodeProps> = ({ timeline, layers }) => <ToonEpisode timeline={timeline} aspect="9x16" layers={layers} />;
export const ToonEpisode16x9: React.FC<ToonEpisodeProps> = ({ timeline, layers }) => <ToonEpisode timeline={timeline} aspect="16x9" layers={layers} />;
