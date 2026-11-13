import type { EpisodeLayers } from "./episodeLayers.ts";
import { faceBoxes, type Box4 } from "./faceBoxes.ts";
import { fileName, jobHash } from "./hash.ts";
import hashFields from "./hash-fields.json" with { type: "json" };
import type { Deadprint } from "./tokens.ts";
import type { Actor, Aspect, Card, Caption, EntryKind, Shot, ToonTimeline, Transition } from "./timeline.ts";
import { transitionSpan } from "./transitionsMath.ts";

type Classified<T> = Record<keyof T, string | string[]>;

export const HASH_FIELDS = hashFields satisfies {
  Shot: Classified<Shot>;
  Actor: Classified<Actor>;
  Card: Classified<Card>;
  Caption: Classified<Caption>;
  Transition: Classified<Transition>;
};

export type Codec = "prores_4444" | "png" | "h264";

export type Job = {
  id: string;
  kind: EntryKind;
  aspect: Aspect;
  shot?: string;
  transitionId?: string;
  caption?: string;
  compositionId: string;
  inputProps: Record<string, unknown>;
  frames: number;
  width: number;
  height: number;
  codec: Codec;
  alpha: boolean;
  out: string;
  hash: string;
};

export type JobOptions = { outDir: string; preview: boolean; engineHash: string; dp: Deadprint; only?: string[] };

const EXT: Record<Codec, string> = { prores_4444: "mov", png: "png", h264: "mp4" };

const pictureSlice = (t: ToonTimeline, s: Shot, aspect: Aspect) => ({
  id: s.id,
  dur_f: s.dur_f,
  key: s.key,
  register: s.register,
  deadpan_from_f: s.deadpan_from_f,
  motion: s.motion,
  camera: s.camera[aspect],
  actors: s.actors,
  rigs: Object.fromEntries([...new Set(s.actors.map((a) => a.rig))].sort().map((r) => [r, t.rigs[r]])),
  location: s.location === null ? null : t.locations[s.location],
});

const faces = (t: ToonTimeline, aspect: Aspect, record_f: number, dur_f: number, dp: Deadprint): Box4[] =>
  faceBoxes(t, aspect, record_f, dur_f, dp)
    .map((f) => f.box)
    .sort((a, b) => a[0] - b[0] || a[1] - b[1] || a[2] - b[2] || a[3] - b[3]);

const cardsSlice = (t: ToonTimeline, s: Shot, aspect: Aspect, dp: Deadprint) => {
  const world = s.cards.some((c) => c.anchor === "world");
  return {
    dur_f: s.dur_f,
    cards: s.cards.map((c: Card) => ({ ...c, faces: faces(t, aspect, s.record_f + c.at_f, c.dur_f, dp) })),
    camera: world ? s.camera[aspect] : null,
    location: world && s.location !== null ? t.locations[s.location].size : null,
  };
};

const captionSlice = (t: ToonTimeline, c: Caption, aspect: Aspect, dp: Deadprint) => ({
  text: c.text,
  lines: c.lines,
  key_span: c.key_span,
  ink: c.ink,
  faces: faces(t, aspect, c.record_f, c.dur_f, dp),
});

const transitionSlice = (t: ToonTimeline, tr: Transition, from: Shot, to: Shot, aspect: Aspect) => ({
  kind: tr.kind,
  chip: tr.chip ?? null,
  ink: tr.ink,
  span: transitionSpan(tr, t.shots),
  from: pictureSlice(t, from, aspect),
  to: pictureSlice(t, to, aspect),
});

const previewSlice = (t: ToonTimeline, aspect: Aspect, dp: Deadprint) => ({
  duration_f: t.duration_f,
  shots: t.shots.map((s) => ({ picture: pictureSlice(t, s, aspect), cards: cardsSlice(t, s, aspect, dp), in_slice: s.in_slice, record_f: s.record_f })),
  transitions: t.transitions,
  captions: t.captions
    .filter((c) => c.aspects.includes(aspect))
    .map((c) => ({ ...captionSlice(t, c, aspect, dp), shot: c.shot, record_f: c.record_f, dur_f: c.dur_f })),
  ...(t.subs !== undefined ? { subs: t.subs } : {}),
});

export const renderJobs = (t: ToonTimeline, aspects: Aspect[], opts: JobOptions): Job[] => {
  const wanted = (id: string) => !opts.only || opts.only.includes(id);
  const shots = t.shots.filter((s) => s.in_slice);
  const byId = new Map(shots.map((s) => [s.id, s]));
  const jobs: Job[] = [];
  for (const aspect of aspects) {
    const info = t.aspects[aspect];
    if (!info) throw new Error(`aspect ${aspect} is not in the timeline`);
    const base = { aspect, aspectInfo: info, fps: t.fps, handles_f: t.handles_f, style: t.style.version };
    const add = (
      id: string,
      kind: EntryKind,
      compositionId: string,
      props: Record<string, unknown>,
      frames: number,
      codec: Codec,
      slice: unknown,
      ref: Partial<Pick<Job, "shot" | "transitionId" | "caption">>,
    ) => {
      const hash = jobHash({ ...base, kind, slice }, opts.engineHash);
      jobs.push({
        id,
        kind,
        aspect,
        ...ref,
        compositionId,
        inputProps: { timeline: t, aspect, ...props },
        frames,
        width: info.width,
        height: info.height,
        codec,
        alpha: kind === "cards" || kind === "caption",
        out: `${opts.outDir}/${fileName(id, hash, EXT[codec])}`,
        hash,
      });
    };
    const span = (s: Shot) => s.dur_f + 2 * t.handles_f;
    for (const s of shots.filter((x) => wanted(x.id)))
      add(`${s.id}.picture.${aspect}`, "picture", "ToonShot", { shotId: s.id, pass: "picture" }, span(s), "prores_4444", pictureSlice(t, s, aspect), { shot: s.id });
    for (const s of shots.filter((x) => x.has_cards && wanted(x.id)))
      add(`${s.id}.cards.${aspect}`, "cards", "ToonShot", { shotId: s.id, pass: "cards" }, span(s), "prores_4444", cardsSlice(t, s, aspect, opts.dp), { shot: s.id });
    for (const tr of t.transitions) {
      const from = byId.get(tr.from);
      const to = byId.get(tr.to);
      if (!from || !to || !(wanted(tr.from) || wanted(tr.to))) continue;
      add(`${tr.id}.${aspect}`, "transition", "ToonTransition", { transitionId: tr.id }, tr.dur_f, "prores_4444",
        transitionSlice(t, tr, from, to, aspect), { transitionId: tr.id });
    }
    for (const c of t.captions) {
      if (!c.aspects.includes(aspect) || !byId.has(c.shot) || !wanted(c.shot)) continue;
      add(`${c.id}.${aspect}`, "caption", "ToonCaption", { captionId: c.id }, 1, "png", captionSlice(t, c, aspect, opts.dp), { caption: c.id });
    }
    if (opts.preview)
      add(`preview.${aspect}`, "preview", `Toon-${aspect}`, {}, t.duration_f, "h264", previewSlice(t, aspect, opts.dp), {});
  }
  return jobs;
};

export type PreviewOnlyOptions = { outDir: string; layers: EpisodeLayers; frames: [number, number] | null; codec?: "h264" | "png" };

export type PreviewOnlyJob = Pick<Job, "id" | "compositionId" | "inputProps" | "frames" | "width" | "height" | "codec" | "alpha" | "out"> & {
  frameRange: [number, number] | null;
};

export const previewOnlyJob = (t: ToonTimeline, aspect: Aspect, opts: PreviewOnlyOptions): PreviewOnlyJob => {
  const info = t.aspects[aspect];
  if (!info) throw new Error(`aspect ${aspect} is not in the timeline`);
  const r = opts.frames;
  if (r && !(r[0] >= 0 && r[0] < r[1] && r[1] <= t.duration_f)) throw new Error(`--frames ${r[0]}:${r[1]} is not inside 0:${t.duration_f}`);
  const stem = [`preview-${aspect}`, ...(opts.layers === "all" ? [] : [opts.layers]), ...(r ? [`${r[0]}-${r[1]}`] : [])].join("-");
  return {
    id: `preview.${aspect}`,
    compositionId: `Toon-${aspect}`,
    inputProps: { timeline: t, aspect, layers: opts.layers },
    frames: r ? r[1] - r[0] : t.duration_f,
    frameRange: r ? [r[0], r[1] - 1] : null,
    width: info.width,
    height: info.height,
    codec: opts.codec ?? "h264",
    alpha: false,
    out: opts.codec === "png" ? `${opts.outDir}/${stem}-png` : `${opts.outDir}/${stem}.${EXT.h264}`,
  };
};
