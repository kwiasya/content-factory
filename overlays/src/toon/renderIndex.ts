import type { Job } from "./renderJobs.ts";
import type { RenderIndexEntry } from "./timeline.ts";

export const jobEntry = (job: Job, status: "rendered" | "cached"): RenderIndexEntry => ({
  id: job.id,
  kind: job.kind,
  aspect: job.aspect,
  ...(job.shot ? { shot: job.shot } : {}),
  // eslint-disable-next-line @remotion/non-pure-animation -- the cf-toon-render-index/1 field name, not a CSS transition
  ...(job.transitionId ? { transition: job.transitionId } : {}),
  ...(job.caption ? { caption: job.caption } : {}),
  file: job.out,
  frames: job.frames,
  width: job.width,
  height: job.height,
  codec: job.codec,
  alpha: job.alpha,
  hash: job.hash,
  status,
});

export const mergeEntries = (
  existing: RenderIndexEntry[],
  fresh: RenderIndexEntry[],
  current: Map<string, string>,
  exists: (file: string) => boolean,
): RenderIndexEntry[] => {
  const byId = new Map<string, RenderIndexEntry>();
  for (const e of existing)
    if (current.get(e.id) === e.hash && exists(e.file)) byId.set(e.id, { ...e, status: "cached" });
  for (const e of fresh) byId.set(e.id, e);
  return [...byId.values()].sort((a, b) => (a.id < b.id ? -1 : a.id > b.id ? 1 : 0));
};
