import { fileName, jobHash } from "./hash.ts";
import type { Aspect, Caption, EntryKind, Shot, ToonTimeline, Transition } from "./timeline.ts";
import { transitionSpan } from "./transitionsMath.ts";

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

export type JobOptions = { outDir: string; preview: boolean; engineHash: string; only?: string[] };

const EXT: Record<Codec, string> = { prores_4444: "mov", png: "png", h264: "mp4" };

const pictureSlice = (t: ToonTimeline, s: Shot, aspect: Aspect) => ({
  id: s.id,
  dur_f: s.dur_f,
  key: s.key,
  register: s.register,
  camera: s.camera[aspect],
  actors: s.actors,
  rigs: Object.fromEntries([...new Set(s.actors.map((a) => a.rig))].sort().map((r) => [r, t.rigs[r]])),
  location: t.locations[s.location],
});

const cardsSlice = (t: ToonTimeline, s: Shot, aspect: Aspect) => {
  const world = s.cards.some((c) => c.anchor === "world");
  return {
    dur_f: s.dur_f,
    cards: s.cards,
    camera: world ? s.camera[aspect] : null,
    location: world ? t.locations[s.location].size : null,
  };
};

const captionSlice = (c: Caption) => ({ text: c.text, lines: c.lines, key_span: c.key_span, ink: c.ink });

const transitionSlice = (t: ToonTimeline, tr: Transition, from: Shot, to: Shot, aspect: Aspect) => ({
  kind: tr.kind,
  chip: tr.chip ?? null,
  span: transitionSpan(tr, t.shots),
  from: pictureSlice(t, from, aspect),
  to: pictureSlice(t, to, aspect),
});

const previewSlice = (t: ToonTimeline, aspect: Aspect) => ({
  duration_f: t.duration_f,
  shots: t.shots.map((s) => ({ picture: pictureSlice(t, s, aspect), cards: cardsSlice(t, s, aspect), in_slice: s.in_slice, record_f: s.record_f })),
  transitions: t.transitions,
  captions: t.captions.filter((c) => c.aspects.includes(aspect)).map((c) => ({ ...captionSlice(c), shot: c.shot, record_f: c.record_f, dur_f: c.dur_f })),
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
      add(`${s.id}.cards.${aspect}`, "cards", "ToonShot", { shotId: s.id, pass: "cards" }, span(s), "prores_4444", cardsSlice(t, s, aspect), { shot: s.id });
    for (const tr of t.transitions) {
      const from = byId.get(tr.from);
      const to = byId.get(tr.to);
      if (!from || !to || !(wanted(tr.from) || wanted(tr.to))) continue;
      add(`${tr.id}.${aspect}`, "transition", "ToonTransition", { transitionId: tr.id }, tr.dur_f, "prores_4444",
        transitionSlice(t, tr, from, to, aspect), { transitionId: tr.id });
    }
    for (const c of t.captions) {
      if (!c.aspects.includes(aspect) || !byId.has(c.shot) || !wanted(c.shot)) continue;
      add(`${c.id}.${aspect}`, "caption", "ToonCaption", { captionId: c.id }, 1, "png", captionSlice(c), { caption: c.id });
    }
    if (opts.preview)
      add(`preview.${aspect}`, "preview", `Toon-${aspect}`, {}, t.duration_f, "h264", previewSlice(t, aspect), {});
  }
  return jobs;
};
