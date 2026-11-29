import { constants, copyFileSync, linkSync, mkdirSync, readdirSync, statSync } from "node:fs";
import { dirname, join, resolve } from "node:path";

export const isText = (value) => typeof value === "string" && value.trim().length > 0;

export const FINAL_CANVAS = "final";

// The Remotion --scale of a named canvas in a Format's style.json canvases: final (the default, 2x the 1080
// layout: 2160x3840 or 3840x2160) or preview (1x). Remotion renders the DOM at that device scale, so text and
// cards stay vector-sharp and Blender frames rendered at 2x land on the picture pixel for pixel.
export function canvasScale(canvases, name = FINAL_CANVAS, format = "?") {
  const scale = canvases?.[name ?? FINAL_CANVAS]?.scale;
  if (!Number.isFinite(scale)) {
    const names = Object.keys(canvases ?? {}).filter((key) => !key.startsWith("$"));
    throw new Error(`--canvas ${name ?? FINAL_CANVAS}: formats/${format}/style.json has canvases ${names.join(", ") || "none"}`);
  }
  return scale;
}
const isObject = (value) => value && typeof value === "object" && !Array.isArray(value);

export function listFrames(directory) {
  const files = readdirSync(directory).filter((file) => !file.startsWith(".") && /\.png$/i.test(file));
  if (!files.length) throw new Error(`No PNG frames in ${directory}`);

  const ordered = files.map((file) => {
    const match = /^(.*?)(\d+)\.png$/i.exec(file);
    const number = Number(match?.[2]);
    if (!match || !Number.isSafeInteger(number)) throw new Error(`Expected a frame number at the end of ${file}`);
    return { prefix: match[1], number, file };
  }).sort((a, b) => a.number - b.number);

  const first = ordered[0];
  return ordered.map(({ prefix, number, file }, index) => {
    if (prefix !== first.prefix) throw new Error(`PNG frame names must share a prefix: ${first.file}, ${file}`);
    if (number !== first.number + index) {
      throw new Error(`Expected frame number ${first.number + index}, got ${file}`);
    }
    return filePath(directory, file, "PNG frame");
  });
}

export function filePath(directory, input, label) {
  if (!isText(input)) throw new Error(`${label} must name a file`);
  const file = resolve(directory, input);
  if (!statSync(file).isFile()) throw new Error(`${label} must name a file: ${file}`);
  return file;
}

export function readInputs(data, directory, insertKinds) {
  if (!isObject(data)) throw new Error("Props must be an object");
  const { title, fps, frames: framesDir, inserts, audio, layout = "letterbox", format = "roblox-family", bubbles } = data;
  if (format !== "roblox-family" && format !== "roblox-world") throw new Error("format must be roblox-family or roblox-world");
  const world = format === "roblox-world";
  if (world && title !== null) throw new Error("title must be null: roblox-world burns no title");
  if (!world && (!isText(title) || /[\r\n\u2028\u2029]/u.test(title))) throw new Error("title must be non-empty and on one line");
  if (!world && bubbles !== undefined) throw new Error("bubbles are only for roblox-world");
  if (world && !Array.isArray(bubbles)) throw new Error("bubbles must be an array");
  if (fps !== 30 && fps !== 60) throw new Error("fps must be 30 or 60");
  if (!isText(framesDir)) throw new Error("frames must name the PNG sequence directory");
  if (!Array.isArray(inserts)) throw new Error("inserts must be an array");
  if (layout !== "letterbox" && layout !== "full") throw new Error("layout must be letterbox or full");

  const frames = listFrames(resolve(directory, framesDir));
  const resolvedInserts = inserts.map((insert, index) => {
    const label = `inserts[${index}]`;
    if (!isObject(insert)) throw new Error(`${label} must be an object`);
    const { type, at, frames: length, text, image } = insert;
    if (!insertKinds.includes(type)) throw new Error(`${label}.type must be one of ${insertKinds.join(", ")}`);
    if (!Number.isSafeInteger(at) || at < 0 ||
        !Number.isSafeInteger(length) || length < 1 || at + length > frames.length) {
      throw new Error(`${label} must cover at least one frame within 0..${frames.length - 1}`);
    }
    if (type === "time_card" && !isText(text)) throw new Error(`${label}.text is required for time_card`);
    if (text !== undefined && !((type === "phone_screen" || type === "time_card") && isText(text))) {
      throw new Error(`${label}.text must be non-empty and used on phone_screen or time_card`);
    }
    if (image !== undefined && type !== "phone_screen") throw new Error(`${label}.image is only for phone_screen`);

    const resolvedImage = image === undefined ? undefined : filePath(directory, image, `${label}.image`);
    return { type, at, frames: length, text, image: resolvedImage };
  });
  const resolvedBubbles = (bubbles ?? []).map((bubble, index) => {
    const label = `bubbles[${index}]`;
    if (!isObject(bubble)) throw new Error(`${label} must be an object`);
    const { at, frames: length, shot, role, emoji, head } = bubble;
    if (!Number.isSafeInteger(at) || at < 0 ||
        !Number.isSafeInteger(length) || length < 1 || at + length > frames.length) {
      throw new Error(`${label} must cover at least one frame within 0..${frames.length - 1}`);
    }
    if (!isText(shot)) throw new Error(`${label}.shot must name the shot`);
    if (!isText(role)) throw new Error(`${label}.role must name the cast member`);
    if (!Array.isArray(emoji) || !emoji.length || !emoji.every(isText)) throw new Error(`${label}.emoji must list emoji`);
    const isBox = (box) => Array.isArray(box) && box.length === 4 && box.every(Number.isFinite);
    if (!Array.isArray(head) || head.length !== length || !head.every((box) => box === null || isBox(box))) {
      throw new Error(`${label}.head must hold one head box or null per frame`);
    }
    if (!head.some(isBox)) throw new Error(`${label} has no head on any frame`);
    return { at, frames: length, shot, role, emoji, head };
  });
  return {
    format,
    title,
    bubbles: resolvedBubbles,
    fps,
    layout,
    frames,
    inserts: resolvedInserts,
    audio: audio == null ? null : filePath(directory, audio, "audio"),
  };
}

export function stageFile(source, publicDir, asset) {
  const path = join(publicDir, asset);
  mkdirSync(dirname(path), { recursive: true });
  try {
    linkSync(source, path);
  } catch (error) {
    if (error.code !== "EXDEV") throw error;
    copyFileSync(source, path, constants.COPYFILE_EXCL);
  }
  return asset;
}
