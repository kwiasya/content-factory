// Word keys: every timed event of GameLong names a word of the voice-over, never a literal second,
// so a new VO (estimated clock → measured draft → final) only re-resolves the keys. Pure (node --test).
//
// String form, `<line>[$][@<word>[#n]][~e][±dt]`:
//   "c03.l02"            the line's first word starts
//   "c03.l02$"           the line's last word ends
//   "c03.l02@Real"       the first word "Real" starts (case and punctuation ignored: "real," matches)
//   "c03.l02@Real#2"     its 2nd occurrence
//   "c03.l02@[3]"        word index 3 (0-based); "c03.l02@1993" is the word "1993"
//   "c03.l02@Real~e"     that word ends
//   "c03.l02@Real+0.3"   0.3 s after it starts ("-0.2" before); also after "$" and "~e"
// Object form: {line, word?: string | index, nth? (or n), edge?: "s"|"e", at?: "start"|"end", dt?} (the writer's
// cues-v2 keys are this form). Line start/end are the VO line's `start`/`end` fields when present.
// A word that ends in a signed number ("-1", "+10%" is fine) needs the index or object form.

import type { Vo, VoLine, VoWord } from "../gameshort/types.ts";
import type { Key, KeyObj } from "./types.ts";

const RE = /^([^@$~]+?)(\$)?(?:@(.+?)(?:#(\d+))?)?(~e)?([+-]\d+(?:\.\d+)?)?$/;

export const norm = (w: string): string => w.toLowerCase().normalize("NFKD").replace(/[^\p{L}\p{N}]/gu, "");

export const parseKey = (k: Key): KeyObj => {
  if (typeof k !== "string") return k;
  const m = RE.exec(k.trim());
  if (!m) throw new Error(`gamelong key "${k}": not <line>[$][@word[#n]][~e][±dt]`);
  const [, line, end, word, nth, e, dt] = m;
  const o: KeyObj = { line };
  if (end) o.at = "end";
  if (word !== undefined) o.word = /^\[\d+\]$/.test(word) ? Number(word.slice(1, -1)) : word;
  if (nth) o.nth = Number(nth);
  if (e) o.edge = "e";
  if (dt) o.dt = Number(dt);
  return o;
};

export type VoIndex = Map<string, VoLine>;

export const indexVo = (vo: Vo): VoIndex => new Map(vo.lines.map((l) => [l.id, l]));

const show = (k: Key): string => (typeof k === "string" ? k : JSON.stringify(k));

/** The word a key names (null for a line start or end key). */
export const keyWord = (k: Key, ix: VoIndex): { line: VoLine; word: VoWord | null } => {
  const o = parseKey(k);
  if (o.at && o.word !== undefined) throw new Error(`gamelong key ${show(k)}: both a word and a line ${o.at}`);
  const line = ix.get(o.line);
  if (!line) throw new Error(`gamelong key ${show(k)}: no line ${o.line} in the voice-over`);
  if (!line.words.length) throw new Error(`gamelong key ${show(k)}: line ${o.line} has no words`);
  if (o.word === undefined) return { line, word: null };
  if (typeof o.word === "number") {
    const w = line.words[o.word];
    if (!w) throw new Error(`gamelong key ${show(k)}: line ${o.line} has ${line.words.length} words`);
    return { line, word: w };
  }
  const want = norm(o.word);
  const hits = line.words.filter((w) => norm(w.w) === want);
  const n = o.nth ?? o.n ?? 1;
  if (hits.length < n) throw new Error(`gamelong key ${show(k)}: "${o.word}" occurs ${hits.length}× in ${o.line} ("${line.text}")`);
  return { line, word: hits[n - 1] };
};

/** Seconds on the VO clock. */
export const resolveKey = (k: Key, ix: VoIndex): number => {
  const o = parseKey(k);
  const { line, word } = keyWord(k, ix);
  let t: number;
  if (word) t = o.edge === "e" ? word.e : word.s;
  // A line's start and end are its own fields when the VO has them (the writer's keys mean those), else its words'.
  else t = o.at === "end" ? (line.end ?? Math.max(...line.words.map((w) => w.e))) : (line.start ?? Math.min(...line.words.map((w) => w.s)));
  return Math.round((t + (o.dt ?? 0)) * 1000) / 1000;
};
