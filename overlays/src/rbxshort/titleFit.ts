type Measure = (text: string, size: number) => number;

const fitSize = (lines: string[], width: number, maxSize: number, measure: Measure): number => {
  const widest = Math.max(...lines.map((line) => measure(line, maxSize)));
  const guess = Math.min(maxSize, (maxSize * width) / widest);
  if (lines.every((line) => measure(line, guess) <= width)) return guess;

  // Browser glyph metrics can vary with the font size. Verify the proposed size.
  let low = 0;
  let high = guess;
  for (let step = 0; step < 12; step++) {
    const size = (low + high) / 2;
    if (lines.every((line) => measure(line, size) <= width)) low = size;
    else high = size;
  }
  return low;
};

export const fitTitle = (
  title: string,
  width: number,
  maxSize: number,
  preferredMin: number,
  maxRows: number,
  measure: Measure,
): { rows: string[]; size: number } => {
  const words = title.trim().split(/\s+/u);
  const rows = [words.join(" ")];
  const size = fitSize(rows, width, maxSize, measure);
  if (size >= preferredMin || maxRows < 2 || words.length === 1) return { rows, size };

  let best = { rows, size };
  for (let index = 1; index < words.length; index++) {
    const candidate = [words.slice(0, index).join(" "), words.slice(index).join(" ")];
    const candidateSize = fitSize(candidate, width, maxSize, measure);
    if (candidateSize > best.size) best = { rows: candidate, size: candidateSize };
    // Keep the lines balanced even after both can use the maximum size.
    else if (candidateSize === best.size && best.rows.length === 2) {
      const imbalance = (lines: string[]) => Math.abs(measure(lines[0], maxSize) - measure(lines[1], maxSize));
      if (imbalance(candidate) < imbalance(best.rows)) best = { rows: candidate, size: candidateSize };
    }
  }
  return best;
};
