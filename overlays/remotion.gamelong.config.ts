/**
 * Config for GameLong section renders (gamelong.mjs section): H.264 straight from Remotion, with the
 * same encoder settings for every section so the concat demuxer joins them with -c copy. Remotion's own
 * flags set the bitrate, preset and colour space; the override pins the level and a closed fixed GOP
 * (style.json long_16x9.section) so every section starts on an IDR frame with identical SPS/PPS, and makes the
 * rate constant (HRD CBR with filler) so a black or still section still carries the delivery bitrate.
 */
import { Config } from "@remotion/cli/config";
import styleJson from "../formats/game-mechanics-short/style.json";
import { RATE_ENV, sectionRate } from "./src/gamelong/rate";

const S = styleJson.long_16x9.section;
// `gamelong.mjs section --bitrate 16M` (drafts) passes its rate in the environment; otherwise the style's.
const R = sectionRate(S, process.env[RATE_ENV]);

Config.setRspack(true);
Config.setOverwriteOutput(true);
Config.setColorSpace("bt709");
Config.overrideFfmpegCommand(({ type, args }) => {
  if (type !== "pre-stitcher" && type !== "stitcher") return args;
  if (!args.includes("libx264")) return args;
  const out = args[args.length - 1];
  return [
    ...args.slice(0, -1),
    "-profile:v", "high", "-level:v", S.level,
    "-g", String(S.gop), "-keyint_min", String(S.gop), "-sc_threshold", "0", "-flags", "+cgop",
    // Remotion 4.0.534 does not pass --encoding-max-rate/--encoding-buffer-size to this encoder: set the VBV here.
    "-b:v", R.video_bitrate, "-minrate", R.minrate, "-maxrate", R.maxrate, "-bufsize", R.bufsize,
    "-x264-params", "open-gop=0:nal-hrd=cbr:filler=1",
    "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709",
    out,
  ];
});
