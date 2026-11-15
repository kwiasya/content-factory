// Style tokens of the game-mechanics short. The only source of colours, sizes and
// timings is formats/game-mechanics-short/style.json; no hex literal lives in this folder.
import styleJson from "../../../formats/game-mechanics-short/style.json" with { type: "json" };

export type GsStyle = typeof styleJson;

export const gs: GsStyle = styleJson;

export const dbToGain = (db: number): number => Math.pow(10, db / 20);
