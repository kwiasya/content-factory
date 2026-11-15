/**
 * Config for GameShort renders (gameshort.mjs): no global ProRes defaults, so PNG
 * sequences and WAV audio render as asked. remotion.config.ts stays the Overlay default.
 */
import { Config } from "@remotion/cli/config";

Config.setRspack(true);
Config.setOverwriteOutput(true);
Config.setColorSpace("bt709");
