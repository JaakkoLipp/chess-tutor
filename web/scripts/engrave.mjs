// Draws src/board/engraving.svg: one weather chart under the whole board, seen only through its dark squares.
// Run `node scripts/engrave.mjs` after changing anything here; the result is committed.

import { writeFileSync } from 'node:fs';

const CELLS = 72; // sampling of the pressure field, per side
const LEVELS = 26;

// Highs and lows: x, y, strength, width, in board widths. Placed by eye so that lines run through every dark square.
const centres = [
  [0.22, 0.2, 1.0, 0.24],
  [0.83, 0.13, -0.9, 0.2],
  [0.62, 0.52, 0.85, 0.21],
  [0.1, 0.74, -1.0, 0.26],
  [0.92, 0.82, 0.9, 0.23],
  [0.42, 0.95, -0.6, 0.18],
];
const pressure = (x, y) =>
  centres.reduce((p, [cx, cy, s, w]) => p + s * Math.exp(-((x - cx) ** 2 + (y - cy) ** 2) / (2 * w * w)), 0) +
  0.32 * (x - y) +
  0.05 * Math.sin(9 * x + 4 * y) +
  0.04 * Math.sin(5 * x - 11 * y);

const at = [];
for (let j = 0; j <= CELLS; j++) at.push(Array.from({ length: CELLS + 1 }, (_, i) => pressure(i / CELLS, j / CELLS)));
const flat = at.flat();
const [low, high] = [Math.min(...flat), Math.max(...flat)];

/** Marching squares: the segments of one level, joined into lines. */
function contour(level) {
  const next = new Map();
  const key = (p) => p.join();
  for (let j = 0; j < CELLS; j++) {
    for (let i = 0; i < CELLS; i++) {
      const [a, b, c, d] = [at[j][i], at[j][i + 1], at[j + 1][i + 1], at[j + 1][i]];
      const cut = (u, v) => (level - u) / (v - u);
      const edges = [];
      if (a > level !== b > level) edges.push([i + cut(a, b), j]);
      if (b > level !== c > level) edges.push([i + 1, j + cut(b, c)]);
      if (c > level !== d > level) edges.push([i + cut(d, c), j + 1]);
      if (d > level !== a > level) edges.push([i, j + cut(a, d)]);
      for (let e = 0; e + 1 < edges.length; e += 2) {
        const [p, q] = [edges[e], edges[e + 1]];
        for (const [from, to] of [[p, q], [q, p]]) {
          if (!next.has(key(from))) next.set(key(from), { p: from, to: [] });
          next.get(key(from)).to.push(key(to));
        }
      }
    }
  }
  const lines = [];
  const left = new Set(next.keys());
  // Start at loose ends first, so that open lines are followed in one go; what remains are closed loops.
  const starts = [...left].sort((a, b) => next.get(a).to.length - next.get(b).to.length);
  for (const start of starts) {
    if (!left.has(start)) continue;
    const line = [];
    for (let k = start; k && left.has(k); k = next.get(k).to.find((n) => left.has(n))) {
      left.delete(k);
      line.push(next.get(k).p);
    }
    const closed = line.length > 3 && next.get(start).to.length === 2;
    lines.push({ line, closed });
  }
  return lines;
}

const n = (v) => Math.round((v / CELLS) * 800);
function path({ line, closed }) {
  const pts = line.filter((_, i) => i % 3 === 0 || i === line.length - 1);
  if (pts.length < 4) return '';
  const p = (i) => pts[closed ? (i + pts.length) % pts.length : Math.max(0, Math.min(pts.length - 1, i))];
  let d = `M${n(pts[0][0])} ${n(pts[0][1])}`;
  const last = closed ? pts.length : pts.length - 1;
  for (let i = 0; i < last; i++) {
    const [a, b, c, e] = [p(i - 1), p(i), p(i + 1), p(i + 2)];
    const s = [b[0] + (c[0] - a[0]) / 6, b[1] + (c[1] - a[1]) / 6, c[0] - (e[0] - b[0]) / 6, c[1] - (e[1] - b[1]) / 6, c[0], c[1]];
    d += `C${s.map(n).join(' ')}`;
  }
  return d;
}

const lines = [];
for (let l = 1; l < LEVELS; l++) {
  const d = contour(low + ((high - low) * l) / LEVELS).map(path).join('');
  // Every fifth line is a little stronger, as on a real chart.
  if (d) lines.push(`<path d="${d}" stroke-width="${l % 5 === 0 ? 1.7 : 0.95}"/>`);
}
let dark = '';
for (let r = 0; r < 8; r++) for (let c = 0; c < 8; c++) if ((r + c) % 2) dark += `M${c * 100} ${r * 100}h100v100h-100z`;

const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 800 800"><clipPath id="d"><path d="${dark}"/></clipPath><g clip-path="url(#d)" fill="none" stroke="#000">${lines.join('')}</g></svg>\n`;
writeFileSync(new URL('../src/board/engraving.svg', import.meta.url), svg);
console.log(`engraving.svg: ${(svg.length / 1024).toFixed(1)} kB, ${lines.length} levels`);
