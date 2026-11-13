import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { countAt, layoutCard, type CardMeasures } from "./cardLayout.ts";
import type { FaceBox } from "./faceBoxes.ts";
import type { Card } from "./timeline.ts";
import { toonTokens } from "./tokens.ts";

const style = JSON.parse(fs.readFileSync(new URL("../../../formats/cartoon/style.json", import.meta.url), "utf8"));
const tokens = toonTokens(style);
const per = (k: number) => (text: string, size: number) => Array.from(text).length * size * k;
const m: CardMeasures = { header: per(0.4), body: per(0.5), mono: per(0.6), slam: per(0.8) };
const PORTRAIT = { width: 1080, height: 1920 };
const LANDSCAPE = { width: 1920, height: 1080 };

const card = (over: Partial<Card>): Card => ({
  id: "s02.k1",
  kind: "rule",
  header: "TOASTER WARNING",
  body: "Toaster is angry. Stand carefully aside.",
  number: null,
  ink: "#FF4B33",
  at_f: 0,
  dur_f: 60,
  out: "cut",
  anchor: "screen",
  x: null,
  y: null,
  words: 8,
  icon: "alert",
  chip: "11:05",
  foot: "BULLETIN",
  ...over,
});

const face = (cast: string, box: [number, number, number, number]): FaceBox => ({ shot: "s02", cast, box });

test("the SF1 rule card sits at x 180-900, top 288, with a 78 px strip and 50 px header and body", () => {
  const p = layoutCard(card({}), "9x16", PORTRAIT, tokens, m, [], null);
  assert.deepEqual([p.box.x, p.box.y, p.box.w], [180, 288, 720]);
  assert.equal(p.strip, 78);
  assert.equal(p.header[0].size, 50);
  assert.deepEqual(p.body.map((r) => [r.text, r.size]), [["Toaster is angry. Stand", 50], ["carefully aside.", 50]]);
  assert.equal(p.tilt, -1.5);
  assert.ok(p.icon && p.icon.x >= 42 && p.icon.y >= 0 && p.icon.y + p.icon.h <= 78);
  assert.ok(p.chip && p.chip.anchor === "end" && p.chip.x === 720 - 42 && p.chip.y === 39);
  assert.ok(p.foot && p.foot.anchor === "end");
  assert.ok(p.box.y + p.box.h + 8 <= 560);
});

test("a long header shrinks in 2 px steps to fit its strip and throws below the minimum with the card id", () => {
  const fits = layoutCard(card({ header: "TOASTER WARNING FOR ALL" }), "9x16", PORTRAIT, tokens, m, [], null);
  assert.equal(fits.header[0].size, 48);
  assert.throws(
    () => layoutCard(card({ header: "TOASTER WARNING FOR EVERY TOWN" }), "9x16", PORTRAIT, tokens, m, [], null),
    /card s02\.k1 \(9x16\): header does not fit its strip at 38 px/,
  );
});

test("the body breaks into at most 3 lines, shrinks to fit the band, then throws with the card id", () => {
  const three = layoutCard(card({ body: "Toaster is angry. Stand carefully aside. Keep the toast on the plate.", foot: null }), "9x16", PORTRAIT, tokens, m, [], null);
  assert.equal(three.body.length, 3);
  assert.ok(three.body[0].size < 50 && three.body[0].size >= 40);
  assert.ok(three.box.y + three.box.h + 8 <= 560);
  assert.throws(
    () => layoutCard(card({ body: "Toaster is angry. Stand carefully aside. Keep the toast on the plate and step back from every kettle." }), "9x16", PORTRAIT, tokens, m, [], null),
    /card s02\.k1 \(9x16\): body does not fit/,
  );
});

test("a 16:9 card sits left at chip_x, moves right when a face covers the left slot, and throws when every slot is covered", () => {
  const free = layoutCard(card({}), "16x9", LANDSCAPE, tokens, m, [], null);
  assert.deepEqual([free.box.x, free.box.y, free.box.w], [120, 96, 760]);
  const right = layoutCard(card({}), "16x9", LANDSCAPE, tokens, m, [face("milo", [300, 200, 200, 200])], null);
  assert.equal(right.box.x, 1040);
  const centre = layoutCard(card({}), "16x9", LANDSCAPE, tokens, m, [face("milo", [300, 200, 200, 200]), face("vex", [1500, 200, 200, 200])], null);
  assert.equal(centre.box.x, 580);
  assert.throws(
    () => layoutCard(card({}), "16x9", LANDSCAPE, tokens, m, [face("milo", [300, 200, 200, 200]), face("vex", [1500, 200, 200, 200]), face("dog", [900, 200, 100, 100])], null),
    /card s02\.k1: covers the face of milo, dog, vex; reframe/,
  );
});

test("a 9:16 card over a face throws, and one clear of it does not", () => {
  assert.throws(() => layoutCard(card({}), "9x16", PORTRAIT, tokens, m, [face("milo", [440, 500, 200, 200])], null), /card s02\.k1: covers the face of milo; reframe/);
  assert.doesNotThrow(() => layoutCard(card({}), "9x16", PORTRAIT, tokens, m, [face("milo", [440, 600, 200, 200])], null));
});

test("a 9:16 title shrinks to fit_width and tilts -6 degrees, centred inside the band", () => {
  const p = layoutCard(card({ kind: "title", header: "TOASTER", body: null, icon: null, chip: null, foot: null }), "9x16", PORTRAIT, tokens, m, [], null);
  assert.deepEqual(p.header.map((r) => r.text), ["TOASTER"]);
  assert.equal(p.header[0].size, 142);
  assert.equal(p.tilt, -6);
  assert.equal(p.strip, 0);
  assert.ok(p.bounds.y >= 288 && p.bounds.y + p.bounds.h <= 560);
  assert.ok(Math.abs(p.box.x + p.box.w / 2 - 540) < 1e-9);
});

test("a title's slam words break at max_chars_line and keep a body sub-line", () => {
  const p = layoutCard(card({ kind: "title", header: "TOASTERING MACHINES", body: "Now with a portal.", icon: null, chip: null, foot: null }), "16x9", LANDSCAPE, tokens, m, [], null);
  assert.deepEqual(p.header.map((r) => r.text), ["TOASTERING", "MACHINES"]);
  assert.equal(p.body[0].text, "Now with a portal.");
});

test("a 9:16 title shrinks until its tilted box with shadow and sub-line fits y 288 to focus_y - focus_tol", () => {
  const p = layoutCard(card({ kind: "title", header: "TOASTER V2", body: "Now with a portal.", icon: null, chip: null, foot: null }), "9x16", PORTRAIT, tokens, m, [], null);
  assert.deepEqual(p.header.map((r) => r.text), ["TOASTER", "V2"]);
  assert.ok(p.header[0].size < 142 && p.header[0].size >= 90 && p.header[0].size % 2 === 0);
  assert.ok(p.bounds.y >= 288 && p.bounds.y + p.bounds.h <= 680);
  assert.ok(p.bounds.y + p.bounds.h > 560);
});

test("a 9:16 title too tall at 90 px throws with the card id", () => {
  assert.throws(
    () =>
      layoutCard(
        card({ kind: "title", header: "TOASTER V2", body: "Now with a portal, a timer, two slots and a crumb tray that empties itself.", icon: null, chip: null, foot: null }),
        "9x16",
        PORTRAIT,
        tokens,
        m,
        [],
        null,
      ),
    /card s02\.k1 \(9x16\): title too tall for 9:16; shorten the slam or the sub-line/,
  );
});

for (const key of ["focus_y", "focus_tol"] as const) {
  test(`a 9:16 title with no layout.portrait.${key} token throws naming the token`, () => {
    const bare = JSON.parse(JSON.stringify(style));
    delete bare.deadprint.layout.portrait[key];
    assert.throws(
      () => layoutCard(card({ kind: "title", header: "TOASTER V2", body: null, icon: null, chip: null, foot: null }), "9x16", PORTRAIT, toonTokens(bare), m, [], null),
      new RegExp(`cf-toon: no layout\\.portrait\\.${key} for 9x16`),
    );
  });
}

test("card and slam line heights, the count scale, the icon box and the title chip line come from the type and mg.card tokens", () => {
  const s = JSON.parse(JSON.stringify(style));
  s.deadprint.type.card.line_height = 1.5;
  s.deadprint.type.slam.line_height = 1.25;
  s.deadprint.type.number.body_scale = 1;
  s.deadprint.mg.card.icon_box = { w: 0.5, h: 0.25 };
  s.deadprint.mg.card.chip_line_height = 2;
  const t = toonTokens(s);
  const rule = layoutCard(card({}), "9x16", PORTRAIT, t, m, [], null);
  assert.equal(rule.bodyLineH, rule.body[0].size * 1.5);
  assert.deepEqual([rule.icon?.w, rule.icon?.h], [39, 20]);
  const count = layoutCard(card({ kind: "count", number: 42, body: null, icon: null, chip: null, foot: null }), "9x16", PORTRAIT, t, m, [], null);
  assert.equal(count.number?.size, 50);
  const title = layoutCard(card({ kind: "title", header: "TOASTER V2", body: null, icon: null, chip: "11:05", foot: null }), "16x9", LANDSCAPE, t, m, [], null);
  assert.equal(title.lineH, title.header[0].size * 1.25);
  assert.equal(title.chip?.y, 26);
  assert.equal(title.header[0].y, 52 + 16 + title.lineH / 2);
});

test("a card keeps caption_face_clear_px from every face: 10 px away throws, 30 px away does not", () => {
  const free = layoutCard(card({}), "9x16", PORTRAIT, tokens, m, [], null);
  const below = (gap: number) => face("milo", [440, Math.ceil(free.bounds.y + free.bounds.h) + gap, 200, 200]);
  assert.throws(() => layoutCard(card({}), "9x16", PORTRAIT, tokens, m, [below(10)], null), /card s02\.k1: covers the face of milo; reframe/);
  assert.doesNotThrow(() => layoutCard(card({}), "9x16", PORTRAIT, tokens, m, [below(30)], null));
  const slam = card({ kind: "title", header: "TOASTER", body: null, icon: null, chip: null, foot: null });
  const t = layoutCard(slam, "9x16", PORTRAIT, tokens, m, [], null);
  const under = (gap: number) => face("milo", [440, Math.ceil(t.bounds.y + t.bounds.h) + gap, 200, 200]);
  assert.throws(() => layoutCard(slam, "9x16", PORTRAIT, tokens, m, [under(10)], null), /card s02\.k1: covers the face of milo; reframe/);
  assert.doesNotThrow(() => layoutCard(slam, "9x16", PORTRAIT, tokens, m, [under(30)], null));
});

test("a 16:9 title sits at the top-left of the safe zone", () => {
  const p = layoutCard(card({ kind: "title", header: "MAX POWER", body: null, icon: null, chip: "EP 1", foot: null }), "16x9", LANDSCAPE, tokens, m, [], null);
  assert.deepEqual(p.header.map((r) => r.text), ["MAX POWER"]);
  assert.ok(Math.abs(p.bounds.x - 96) < 1e-9 && Math.abs(p.bounds.y - 54) < 1e-9);
  assert.equal(p.chip?.text, "EP 1");
});

test("a world label is a pill centred on its anchor point", () => {
  const p = layoutCard(card({ kind: "label", header: "THE MUG", body: null, icon: null, chip: null, foot: null, anchor: "world", x: 1700, y: 1250 }), "9x16", PORTRAIT, tokens, m, [], [500, 900]);
  assert.equal(p.header[0].size, 50);
  assert.equal(p.box.w, 7 * 0.4 * 50 + 7 + 84);
  assert.equal(p.box.h, 78);
  assert.deepEqual([p.box.x + p.box.w / 2, p.box.y + p.box.h / 2], [500, 900]);
});

test("a count card ticks its number up every counter_tick frames and keeps the target's separators", () => {
  assert.equal(countAt("8,642", 0, 40, 2), "0,000");
  assert.equal(countAt("8,642", 10, 40, 2), "4,321");
  assert.equal(countAt("8,642", 20, 40, 2), "8,642");
  assert.equal(countAt("8,642", 39, 40, 2), "8,642");
  assert.equal(countAt(120, 11, 40, 2), "060");
  const p = layoutCard(card({ kind: "count", header: "MUGS", body: null, icon: null, chip: null, foot: null, number: "8,642" }), "9x16", PORTRAIT, tokens, m, [], null);
  assert.equal(p.number?.text, "8,642");
  assert.equal(p.number?.size, 100);
});
