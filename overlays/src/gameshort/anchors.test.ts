import assert from "node:assert/strict";
import { test } from "node:test";
import { anchorAt, keyAnchors, parseAnchorRows, type AnchorRow } from "./anchors.ts";

const row = (f: number, pts: AnchorRow["points"]): AnchorRow => ({ frame: f, points: pts });
const rows = Array.from({ length: 10 }, (_, f) => row(f, { A: { x: 100 + f * 3.333, y: 200 - f, ok: true }, B: { x: 5, y: 5, ok: f < 6 } }));

test("parseAnchorRows reads JSONL and rejects rows out of order", () => {
  const text = rows.map((r) => JSON.stringify(r)).join("\n") + "\n";
  assert.equal(parseAnchorRows(text).length, 10);
  assert.throws(() => parseAnchorRows([rows[1], rows[0]].map((r) => JSON.stringify(r)).join("\n")), /row 0 is frame 1/);
});

test("keyAnchors keys every frame of every use and merges uses per name", () => {
  const a = keyAnchors(rows, [{ anchor: "A", from: 2, to: 3, what: "n1" }, { anchor: "A", from: 7, to: 8, what: "n2" }]);
  assert.deepEqual(a.A, { keys: [[2, 106.67, 198], [3, 110, 197], [7, 123.33, 193], [8, 126.66, 192]] });
});

test("keyAnchors names the note when a point is behind the camera or missing", () => {
  assert.throws(() => keyAnchors(rows, [{ anchor: "B", from: 4, to: 7, what: "note x" }]), /"B" is behind the camera on frame 6 \(note x\)/);
  assert.throws(() => keyAnchors(rows, [{ anchor: "C", from: 0, to: 1, what: "note y" }]), /no point "C" on frame 0 \(note y\)/);
  assert.throws(() => keyAnchors(rows, [{ anchor: "A", from: 8, to: 12, what: "note z" }]), /outside the plate/);
});

test("anchorAt follows keys exactly on key frames, linearly between them, held past the ends", () => {
  const a = keyAnchors(rows, [{ anchor: "A", from: 0, to: 9, what: "n" }]).A;
  for (let f = 0; f < 10; f++) {
    const p = anchorAt(a, "A", f);
    assert.ok(Math.abs(p.x - rows[f].points.A.x) <= 0.01 && Math.abs(p.y - rows[f].points.A.y) <= 0.01, `frame ${f}`);
  }
  assert.deepEqual(anchorAt({ keys: [[0, 0, 0], [10, 10, 20]] }, "k", 5), { x: 5, y: 10 });
  assert.deepEqual(anchorAt({ keys: [[4, 1, 2], [6, 3, 4]] }, "k", 0), { x: 1, y: 2 });
  assert.deepEqual(anchorAt({ keys: [[4, 1, 2], [6, 3, 4]] }, "k", 99), { x: 3, y: 4 });
  assert.deepEqual(anchorAt({ x: 7, y: 8 }, "s", 3), { x: 7, y: 8 });
  assert.throws(() => anchorAt(undefined, "nope", 0), /no anchor "nope"/);
});
