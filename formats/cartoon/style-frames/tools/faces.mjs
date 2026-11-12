import fs from "node:fs";
import { faceBoxes } from "../../../../overlays/src/toon/faceBoxes.ts";

const [timelinePath, aspect, recordF, durF] = process.argv.slice(2);
if (!timelinePath || !aspect || recordF === undefined || durF === undefined) {
  console.error("usage: node faces.mjs <timeline.json> <9x16|16x9> <record_f> <dur_f>");
  process.exit(2);
}
const style = JSON.parse(fs.readFileSync(new URL("../../style.json", import.meta.url), "utf8"));
const timeline = JSON.parse(fs.readFileSync(timelinePath, "utf8"));
const info = timeline.aspects[aspect];
if (!info) {
  console.error(`aspect ${aspect} is not in the timeline`);
  process.exit(2);
}
const size = [info.reference_width, (info.height * info.reference_width) / info.width];
const boxes = faceBoxes(timeline, aspect, Number(recordF), Number(durF), style.deadprint);
console.log(JSON.stringify({ aspect, size, record_f: Number(recordF), dur_f: Number(durF), boxes }, null, 2));
