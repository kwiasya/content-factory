// The section encoder's constant rate (x264 HRD CBR with filler): style.json long_16x9.section by default, or a
// draft override (`gamelong.mjs section --bitrate 16M`) that sets b:v, minrate and maxrate to the one value and
// the VBV buffer to twice it. Pure, so the Remotion config and the helper share it and `npm test` covers it.

export type SectionRate = { video_bitrate: string; minrate: string; maxrate: string; bufsize: string };

/** `16M`, `16`, `12.5M` or `8000k` → a SectionRate; undefined or "" keeps the style's rate. */
export const sectionRate = (style: SectionRate, override?: string): SectionRate => {
  if (override === undefined || override === "") {
    return { video_bitrate: style.video_bitrate, minrate: style.minrate, maxrate: style.maxrate, bufsize: style.bufsize };
  }
  const m = /^(\d+(?:\.\d+)?)([MmKk]?)$/.exec(override.trim());
  if (!m) throw new Error(`--bitrate must be like 16M, 12.5M or 8000k (got ${override})`);
  const kbps = Number(m[1]) * (m[2].toLowerCase() === "k" ? 1 : 1000);
  if (!(kbps >= 1000 && kbps <= 200000)) throw new Error(`--bitrate must be between 1M and 200M (got ${override})`);
  const r = `${Math.round(kbps)}k`;
  return { video_bitrate: r, minrate: r, maxrate: r, bufsize: `${Math.round(kbps * 2)}k` };
};

/** The environment variable that carries the override from gamelong.mjs into remotion.gamelong.config.ts. */
export const RATE_ENV = "GAMELONG_SECTION_BITRATE";
