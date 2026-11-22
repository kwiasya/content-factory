import { isText } from "../rbxshort/assembly.mjs";

function checkSpan({ at, frames }, total) {
  if (!Number.isSafeInteger(at) || at < 0 || !Number.isSafeInteger(frames) || frames < 1 || at + frames > total) {
    throw new Error(`Insert at ${at} for ${frames} frames exceeds the episode timeline`);
  }
}

function povWords(text) {
  const words = isText(text) ? text.trim().split(/\s+/u) : [];
  return words[0] === "POV:" ? words.slice(1) : words;
}

export function validateOverlays({ cards, inserts, pov_cards: povCards = [], total_frames }, tokens, povTokens) {
  if (!Array.isArray(cards) || !Array.isArray(inserts) || !Array.isArray(povCards)) {
    throw new Error("Expected cards, pov_cards and inserts arrays");
  }
  for (const card of povCards) {
    checkSpan(card, total_frames);
    const words = povWords(card.text);
    const emoji = words.pop();
    const [lo, hi] = povTokens.frames;
    if (card.frames < lo || card.frames > hi || card.still !== card.at + card.frames || card.still >= total_frames
      || !povTokens.emoji.includes(emoji) || words.length < 1 || words.length > povTokens.max_words) {
      throw new Error(`Invalid pov card at frame ${card.at}: ${card.text}`);
    }
  }
  for (const card of cards) {
    checkSpan(card, total_frames);
    const words = isText(card.text) ? card.text.trim().split(/\s+/u) : [];
    const emoji = words.pop();
    if (card.frames !== tokens.frames || !tokens.emoji.includes(emoji)
      || words.length < 1 || words.length > tokens.max_words) {
      throw new Error(`Invalid chapter card at frame ${card.at}: ${card.text}`);
    }
  }
  for (const insert of inserts) {
    checkSpan(insert, total_frames);
    const { type, text, image } = insert;
    if (!["phone_screen", "time_card", "day_night", "shatter_card"].includes(type)) {
      throw new Error(`Unknown insert type: ${type}`);
    }
    if (type === "time_card" && !isText(text)) throw new Error("time_card insert requires text");
    if (text !== undefined && (!isText(text) || !["phone_screen", "time_card"].includes(type))) {
      throw new Error(`Invalid text for ${type} insert`);
    }
    if (image !== undefined && (type !== "phone_screen" || !isText(image))) {
      throw new Error(`Invalid image for ${type} insert`);
    }
  }
}

export function chapterMetadata({ chapters, total_frames, fps }) {
  const lines = [";FFMETADATA1"];
  for (const [i, { title, start_frame: start }] of chapters.entries()) {
    const end = chapters[i + 1]?.start_frame ?? total_frames;
    if (typeof title !== "string" || !title.trim() || !Number.isSafeInteger(start) || (i === 0 && start !== 0)
      || end <= start || end > total_frames) throw new Error(`Invalid chapter at index ${i}`);
    const escaped = title.replace(/\r\n?/g, "\n").replace(/[\\=;#\n]/g, (char) => "\\" + char);
    lines.push("[CHAPTER]", `TIMEBASE=1/${fps}`, `START=${start}`, `END=${end}`, `title=${escaped}`);
  }
  return lines.join("\n") + "\n";
}
