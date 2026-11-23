import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { URL } from "node:url";
import { chapterMetadata, validateOverlays } from "./assembly.mjs";

const tokens = JSON.parse(readFileSync(new URL("../../../formats/roblox-family-long/style.json", import.meta.url)));
const props = { total_frames: 100, inserts: [], cards: [] };
const card = { text: "One Two Three Four 💀", at: 64, frames: 36 };
const insert = { type: "phone_screen", at: 99, frames: 1 };

test("FFmetadata preserves reserved characters and uses the next start or total as the exclusive end", () => {
  const chapters = [
    { title: "Door #1; key=red\\blue\r\nNext", start_frame: 0 },
    { title: "The end", start_frame: 47 },
  ];
  assert.equal(chapterMetadata({ chapters, total_frames: 100, fps: 30 }), [
    ";FFMETADATA1", "[CHAPTER]", "TIMEBASE=1/30", "START=0", "END=47",
    "title=Door \\#1\\; key\\=red\\\\blue\\", "Next", "[CHAPTER]", "TIMEBASE=1/30", "START=47", "END=100",
    "title=The end", "",
  ].join("\n"));
});

test("chapters start at frame zero and their ranges increase within the picture", () => {
  for (const starts of [[1], [0, 0], [0, 50, 49], [0, 100], [0, 2.5]]) {
    const chapters = starts.map((start_frame) => ({ title: "Chapter", start_frame }));
    assert.throws(() => chapterMetadata({ chapters, total_frames: 100, fps: 30 }), /Invalid chapter/);
  }
});

test("chapter cards accept both emoji and an exact end on the last frame", () => {
  for (const text of [card.text, "Lost 😭"]) {
    validateOverlays({ ...props, cards: [{ ...card, text }] }, tokens.chapter_card);
  }
});

test("chapter cards require a legal span, token duration and one to four words followed by the emoji", () => {
  for (const change of [{ frames: 35 }, { at: 65 }, { at: -1 }, { at: 0.5 }, { text: "💀" },
    { text: "One two three four five 😭" }, { text: "Lost" }, { text: "Lost 😶" }, { text: null }]) {
    assert.throws(() => validateOverlays({ ...props, cards: [{ ...card, ...change }] }, tokens.chapter_card),
      /card|timeline/i);
  }
});

test("phone screens allow optional text and images and all four picture inserts can end on the cut", () => {
  for (const fields of [{}, { text: "A", image: "phone.webp" }, { type: "time_card", text: "Later" },
    { type: "shatter_card" }, { type: "day_night" }]) {
    validateOverlays({ ...props, inserts: [{ ...insert, ...fields }] }, tokens.chapter_card);
  }
});

test("picture inserts reject unknown kinds, invalid spans and fields the insert cannot draw", () => {
  for (const fields of [{ type: "chapter_card" }, { type: "unknown" }, { at: -1 }, { frames: 0 },
    { frames: 0.5 }, { frames: 2 }, { type: "time_card" }, { text: "  " }, { image: "" },
    { type: "day_night", text: "Hi" }, { type: "shatter_card", image: "phone.png" }]) {
    assert.throws(() => validateOverlays({ ...props, inserts: [{ ...insert, ...fields }] }, tokens.chapter_card),
      /insert|timeline/i);
  }
});

const pov = { text: "POV: lil bro knows Mom is watching 💀", at: 0, frames: 60, still: 60 };
const povProps = { ...props, pov_cards: [pov] };

test("a pov card may open on frame zero for 30 to 75 frames over the moving picture", () => {
  for (const change of [{}, { text: "When the WiFi dies for 5 minutes 😭", frames: 30, still: 30 },
    { text: "POV: you have to turn off the last light 😭", at: 20, frames: 75, still: 95 }]) {
    validateOverlays({ ...povProps, pov_cards: [{ ...pov, ...change }] }, tokens.chapter_card, tokens.pov_card);
  }
  validateOverlays(props, tokens.chapter_card, tokens.pov_card);
});

test("pov cards need their token duration, a still after the card and a short pov line with the emoji", () => {
  for (const change of [{ frames: 29, still: 29 }, { frames: 76, still: 76 }, { still: 59 }, { still: 100 },
    { at: 50, still: 110 }, { text: "POV: big bro locks you out of the living room 💀" }, { text: "POV: lights" },
    { text: "💀" }, { text: null }]) {
    assert.throws(() => validateOverlays({ ...povProps, pov_cards: [{ ...pov, ...change }] },
      tokens.chapter_card, tokens.pov_card), /pov card|timeline/i);
  }
});
