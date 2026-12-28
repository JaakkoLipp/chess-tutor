export type Point = [x: number, y: number];

/** A curve through all points that never rises or falls where the numbers do not (monotone cubic, Fritsch and Carlson). */
export function smooth(p: Point[]): string {
  if (p.length < 2) return p.length ? `M${p[0]}h.01` : '';
  const slope = p.slice(1).map(([x, y], i) => (y - p[i][1]) / (x - p[i][0] || 1));
  const lean = p.map((_, i) => {
    const [a, b] = [slope[i - 1] ?? slope[i], slope[i] ?? slope[i - 1]];
    return a * b <= 0 ? 0 : (2 * a * b) / (a + b);
  });
  const f = (n: number) => +n.toFixed(2);
  return p.slice(1).reduce((d, [x, y], i) => {
    const [px, py] = p[i];
    const third = (x - px) / 3;
    return `${d}C${f(px + third)} ${f(py + lean[i] * third)} ${f(x - third)} ${f(y - lean[i + 1] * third)} ${f(x)} ${f(y)}`;
  }, `M${f(p[0][0])} ${f(p[0][1])}`);
}
