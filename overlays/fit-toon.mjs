#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import { estimatedMeasures, fitEpisode } from "./src/toon/episodeFit.ts";
import { assertTimeline } from "./src/toon/timeline.ts";
import { toonTokens } from "./src/toon/tokens.ts";

const HERE = path.dirname(new URL(import.meta.url).pathname);
const USAGE = "usage: node fit-toon.mjs --timeline <video>/toon/timeline.json [--aspect 9x16|16x9|both]";

const die = (code, msg) => {
  console.error(`fit-toon.mjs: ${msg}`);
  process.exit(code);
};

const args = { aspect: "both" };
const argv = process.argv.slice(2);
for (let i = 0; i < argv.length; i++) {
  if (argv[i] === "--timeline") args.timeline = argv[++i];
  else if (argv[i] === "--aspect") args.aspect = argv[++i];
  else if (argv[i] === "-h" || argv[i] === "--help") die(2, USAGE);
  else die(2, `unknown argument ${argv[i]}\n${USAGE}`);
}
if (!args.timeline) die(2, USAGE);
if (!["9x16", "16x9", "both"].includes(args.aspect)) die(2, "--aspect must be 9x16, 16x9 or both");

const file = path.resolve(process.env.INIT_CWD || process.cwd(), args.timeline);
let timeline;
try {
  timeline = assertTimeline(JSON.parse(fs.readFileSync(file, "utf8")));
} catch (e) {
  die(2, `bad timeline ${file}: ${e.message}`);
}
const tokens = toonTokens(JSON.parse(fs.readFileSync(path.join(HERE, "../formats/cartoon/style.json"), "utf8")));
const aspects = args.aspect === "both" ? Object.keys(timeline.aspects) : [args.aspect];
const failures = aspects.flatMap((a) => fitEpisode(timeline, a, tokens, estimatedMeasures).map((f) => `${a} ${f}`));
for (const f of failures) console.log(f);
process.exit(failures.length ? 1 : 0);
