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

/** Master video codecs (`--master-codec`). `png` (the default) is lossless RGB, about 1.07 bytes per pixel on game
 * textures (8.85 MB a 2160×3840 frame); `prores_hq` is ProRes 422 HQ, 10-bit 4:2:2, BT.709 limited range, for a 4K
 * master that would not fit on disk as PNG. */
export const MASTER_CODECS = ["png", "prores_hq"] as const;
export type MasterCodec = (typeof MASTER_CODECS)[number];

export const masterCodec = (v: string | undefined): MasterCodec => {
  const c = v ?? "png";
  if (!(MASTER_CODECS as readonly string[]).includes(c)) throw new Error(`--master-codec must be ${MASTER_CODECS.join(" or ")} (got ${v})`);
  return c as MasterCodec;
};

/** ffmpeg output options for the master's video stream. The ProRes path converts the RGB frames with the BT.709
 * matrix to limited range with accurate rounding (swscale's default rounding darkens every channel by about 1.8/255)
 * and tags primaries, transfer and matrix on the frames (`setparams`: the encoder takes them from the frames, the
 * -color_* options alone leave transfer and primaries unknown), so every encode made from it stays BT.709. */
export const masterVideoArgs = (codec: MasterCodec): string[] =>
  codec === "png"
    ? ["-c:v", "png", "-pix_fmt", "rgb24"]
    : ["-vf", "scale=in_range=full:out_color_matrix=bt709:out_range=tv:flags=accurate_rnd+full_chroma_int,format=yuv422p10le,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv", "-c:v", "prores_ks", "-profile:v", "3", "-vendor", "apl0",
       "-pix_fmt", "yuv422p10le", "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"];

/** Bytes per output pixel used by the disk pre-check, from measured renders with some headroom:
 * PNG master and PNG temp frames 1.1 (8.85 MB a 4K Minecraft frame), ProRes 422 HQ 0.47 (3.59 MB a frame measured, 0.43),
 * H.264 CRF 12 0.16 (the 4K Minecraft plate 0.146), CRF 18 0.1. */
export const BYTES_PER_PX = { png: 1.1, prores_hq: 0.47, crf12: 0.16, crf18: 0.1 } as const;

export type MasterPlanInput = {
  codec: MasterCodec; w: number; h: number; frames: number; fps: number;
  chunk?: number; x2?: boolean; upload?: boolean; uploadBitrate?: number;
};

/** Estimated bytes the master job writes: `out` (master and MP4s, in the output folder) and `temp` (the PNG frames
 * waiting to be muxed, every frame without --chunk, plus the WAV). */
export const masterPlan = (p: MasterPlanInput): { master: number; out: number; temp: number } => {
  const px = p.w * p.h, secs = p.frames / p.fps;
  const master = px * p.frames * BYTES_PER_PX[p.codec];
  const mp4 = px * p.frames * BYTES_PER_PX.crf12;
  const upload = !p.upload ? 0 : p.uploadBitrate ? (p.uploadBitrate * 1.25 * 1e6 / 8) * secs : px * p.frames * BYTES_PER_PX.crf18;
  const out = master + mp4 + (p.x2 ? 2 * mp4 : 0) + upload;
  const temp = px * BYTES_PER_PX.png * (p.chunk ? Math.min(p.chunk, p.frames) : p.frames) + secs * 48000 * 2 * 4;
  return { master, out, temp };
};

const GB = (b: number) => (b / 2 ** 30).toFixed(1) + " GiB";

/** A message when the job does not fit (with 2 GiB to spare on each volume), null when it does. `sameVolume`: the
 * output and temp folders share one disk, so their needs add up. */
export const diskShortfall = (plan: { master: number; out: number; temp: number }, freeOut: number, freeTemp: number, sameVolume: boolean, codec: MasterCodec): string | null => {
  const spare = 2 * 2 ** 30;
  const hint = codec === "png" ? " Try --master-codec prores_hq (about 0.4 of the PNG size) and/or a smaller --chunk." : " Free some space, use a smaller --chunk or leave out --x2.";
  if (sameVolume) {
    const need = plan.out + plan.temp + spare;
    return freeOut >= need ? null : `master job needs about ${GB(need)} (master ${GB(plan.master)}, all outputs ${GB(plan.out)}, temp ${GB(plan.temp)}, 2 GiB spare) but only ${GB(freeOut)} is free.${hint}`;
  }
  if (freeOut < plan.out + spare) return `master job needs about ${GB(plan.out + spare)} in the output folder (master ${GB(plan.master)}) but only ${GB(freeOut)} is free.${hint}`;
  if (freeTemp < plan.temp + spare) return `master job needs about ${GB(plan.temp + spare)} in the temp folder but only ${GB(freeTemp)} is free.${hint}`;
  return null;
};

/** `--frames a-b` of the master: a test master of frames a..b (inclusive) of the full composition, so the props keep
 * their real length (the loop rules hold) while only part is rendered. No value: every frame. */
export const frameRange = (v: string | undefined, total: number): [number, number] => {
  if (v === undefined) return [0, total - 1];
  const m = /^(\d+)-(\d+)$/.exec(v);
  if (!m || Number(m[1]) > Number(m[2]) || Number(m[2]) > total - 1) throw new Error(`--frames must be a-b inside 0-${total - 1} (got ${v})`);
  return [Number(m[1]), Number(m[2])];
};
