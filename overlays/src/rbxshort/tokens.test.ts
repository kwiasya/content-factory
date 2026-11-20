import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import { test } from "node:test";

test("draws colours only from style.json tokens", () => {
  const dir = new URL(".", import.meta.url);
  for (const file of readdirSync(dir).filter((name) => /\.tsx?$/.test(name) && !name.includes(".test."))) {
    const source = readFileSync(new URL(file, dir), "utf8").replace(/url\(#/g, "");
    assert.doesNotMatch(source, /#[0-9a-fA-F]{3,8}\b/, file);
  }
});
