// Render options of gameshort.mjs (stills, master) as pure functions: the output scale and the H.264 rate control.

/** `--scale 2` renders the 1080×1920 composition at 2160×3840: the same layout, every pixel doubled
 * (Remotion `--scale`). Only whole factors 1–4, so every element lands on whole output pixels. */
export const scaleArgs = (scale: string | number | undefined): string[] => {
  if (scale === undefined) return [];
  const s = Number(scale);
  if (!Number.isInteger(s) || s < 1 || s > 4) throw new Error(`--scale must be 1, 2, 3 or 4 (got ${scale})`);
  return s === 1 ? [] : [`--scale=${s}`];
};

/** H.264 rate control: a CRF (quality-bound, the default) or, with `bitrate` (Mbit/s), an average bitrate
 * capped at 1.25× with a 2 s buffer, as an upload service expects of a 4K file. */
export const rateArgs = (o: { crf?: string; bitrate?: string }): string[] => {
  if (o.bitrate !== undefined) {
    const b = Number(o.bitrate);
    if (!(b > 0)) throw new Error(`--upload-bitrate must be a positive number of Mbit/s (got ${o.bitrate})`);
    return ["-b:v", `${b}M`, "-maxrate", `${b * 1.25}M`, "-bufsize", `${b * 2}M`];
  }
  return ["-crf", o.crf ?? "12"];
};

/** H.264 level for the frame size: 5.1 covers 2160×3840 at 30 fps, 4.2 a 1080×1920 frame. */
export const levelFor = (w: number, h: number): string => (w * h > 1920 * 1088 ? "5.1" : "4.2");

/** Frame ranges of at most `n` frames covering 0..total-1, as Remotion `--frames=a-b` values. */
export const chunks = (total: number, n: number): [number, number][] => {
  if (!(n > 0)) throw new Error(`chunk size must be positive (got ${n})`);
  const out: [number, number][] = [];
  for (let a = 0; a < total; a += n) out.push([a, Math.min(total, a + n) - 1]);
  return out;
};
