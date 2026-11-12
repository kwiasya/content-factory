import { createHash } from "node:crypto";

export const canonicalJson = (x: unknown): string => {
  if (Array.isArray(x)) return `[${x.map(canonicalJson).join(",")}]`;
  if (x && typeof x === "object") {
    const o = x as Record<string, unknown>;
    return `{${Object.keys(o)
      .sort()
      .filter((k) => o[k] !== undefined)
      .map((k) => `${JSON.stringify(k)}:${canonicalJson(o[k])}`)
      .join(",")}}`;
  }
  return JSON.stringify(x);
};

export const sha256 = (s: string): string => createHash("sha256").update(s).digest("hex");

export const jobHash = (slice: unknown, engineHash: string): string => sha256(canonicalJson(slice) + engineHash).slice(0, 16);

export const fileName = (id: string, hash: string, ext: string): string => `${id.replace(/\./g, "-")}-${hash.slice(0, 8)}.${ext}`;
