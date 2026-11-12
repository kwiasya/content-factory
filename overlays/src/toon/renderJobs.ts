import { fileName, jobHash } from "./hash.ts";
import type { Aspect, EntryKind, Shot, ToonTimeline } from "./timeline.ts";

export type Codec = "prores_hq" | "prores_4444" | "png" | "h264";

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

const EXT: Record<Codec, string> = { prores_hq: "mov", prores_4444: "mov", png: "png", h264: "mp4" };

const shotWorld = (t: ToonTimeline, s: Shot) => ({
  shot: s,
  rigs: Object.fromEntries([...new Set(s.actors.map((a) => a.rig))].sort().map((r) => [r, t.rigs[r]])),
  location: t.locations[s.location],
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
        alpha: codec === "prores_4444" || codec === "png",
        out: `${opts.outDir}/${fileName(id, hash, EXT[codec])}`,
        hash,
      });
    };
    const span = (s: Shot) => s.dur_f + 2 * t.handles_f;
    for (const s of shots.filter((x) => wanted(x.id)))
      add(`${s.id}.picture.${aspect}`, "picture", "ToonShot", { shotId: s.id, pass: "picture" }, span(s), "prores_hq", shotWorld(t, s), { shot: s.id });
    for (const s of shots.filter((x) => x.has_cards && wanted(x.id)))
      add(`${s.id}.cards.${aspect}`, "cards", "ToonShot", { shotId: s.id, pass: "cards" }, span(s), "prores_4444", s, { shot: s.id });
    for (const tr of t.transitions) {
      const from = byId.get(tr.from);
      const to = byId.get(tr.to);
      if (!from || !to || !(wanted(tr.from) || wanted(tr.to))) continue;
      add(`${tr.id}.${aspect}`, "transition", "ToonTransition", { transitionId: tr.id }, tr.dur_f, "prores_hq",
        { tr, from: shotWorld(t, from), to: shotWorld(t, to) }, { transitionId: tr.id });
    }
    for (const c of t.captions) {
      if (!c.aspects.includes(aspect) || !byId.has(c.shot) || !wanted(c.shot)) continue;
      add(`${c.id}.${aspect}`, "caption", "ToonCaption", { captionId: c.id }, 1, "png", c, { caption: c.id });
    }
    if (opts.preview)
      add(`preview.${aspect}`, "preview", `Toon-${aspect}`, {}, t.duration_f, "h264", t, {});
  }
  return jobs;
};
