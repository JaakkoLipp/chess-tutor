/**
 * The land under the fog. Every skill is a hill, as high as its rating, and the surface runs exactly through every top.
 * Pure functions: ratings in, heights and contour lines out. Land.svelte draws them.
 */

import type { Point } from './line';
import { at, tile } from './noise';

/**
 * Where each skill lies, as shares of the land, for a wide and for a tall page. Set by hand: what belongs together is
 * near. In the north the head (time, threats, calculating), in the middle the tactics, in the south the king; the game
 * begins in the west and ends in the east. `long` and `turn` stretch each hill its own way, so that no two are alike.
 */
const PLACES: Record<string, { wide: Point; tall: Point; long: number; turn: number }> = {
  patience: { wide: [0.18, 0.15], tall: [0.2, 0.11], long: 1.2, turn: 0.4 },
  threats: { wide: [0.48, 0.12], tall: [0.53, 0.07], long: 1.12, turn: -0.2 },
  calculation: { wide: [0.79, 0.18], tall: [0.81, 0.14], long: 1.22, turn: 0.7 },
  opening: { wide: [0.1, 0.45], tall: [0.17, 0.48], long: 1.15, turn: 1.4 },
  loose: { wide: [0.35, 0.38], tall: [0.33, 0.29], long: 1.1, turn: 0.2 },
  fork: { wide: [0.62, 0.39], tall: [0.68, 0.32], long: 1.25, turn: -0.6 },
  discovered: { wide: [0.9, 0.45], tall: [0.81, 0.5], long: 1.18, turn: 1.1 },
  planning: { wide: [0.23, 0.66], tall: [0.27, 0.68], long: 1.28, turn: -0.35 },
  pin: { wide: [0.48, 0.62], tall: [0.49, 0.49], long: 1.12, turn: 0.9 },
  skewer: { wide: [0.74, 0.66], tall: [0.7, 0.69], long: 1.24, turn: 0.15 },
  backrank: { wide: [0.37, 0.88], tall: [0.19, 0.88], long: 1.14, turn: -0.8 },
  mate: { wide: [0.62, 0.89], tall: [0.52, 0.86], long: 1.1, turn: 0.5 },
  endgame: { wide: [0.89, 0.86], tall: [0.84, 0.89], long: 1.26, turn: -0.15 },
};

export interface Hill {
  id: string;
  x: number;
  y: number;
  height: number;
  /** The contour lines that go round this hill and no other. */
  rings: string;
}
export interface Grid {
  cols: number;
  rows: number;
  step: number;
  z: Float32Array;
}
export interface Survey {
  width: number;
  height: number;
  hills: Hill[];
  /** Contour lines as SVG paths; every fourth is a strong one. */
  thin: string;
  strong: string;
  /** Rating points between two lines. */
  gap: number;
  /** Figures on the strong lines. */
  figures: { height: number; x: number; y: number; turn: number }[];
  grid: Grid;
  /** The lowest and the highest ground. */
  low: number;
  high: number;
  /** How far a hill reaches, in px. */
  reach: number;
}
export interface Inset {
  left: number;
  right: number;
  top: number;
  bottom: number;
}

const STEP = 7;

/** Solve a small set of linear equations (Gauss, with pivoting). */
function solve(m: number[][], v: number[]): number[] {
  const n = v.length;
  const a = m.map((row, i) => [...row, v[i]]);
  for (let c = 0; c < n; c++) {
    const best = a.slice(c).reduce((b, row, i) => (Math.abs(row[c]) > Math.abs(a[b][c]) ? c + i : b), c);
    [a[c], a[best]] = [a[best], a[c]];
    for (let r = 0; r < n; r++) {
      if (r === c) continue;
      const f = a[r][c] / a[c][c];
      for (let k = c; k <= n; k++) a[r][k] -= f * a[c][k];
    }
  }
  return a.map((row, i) => row[n] / row[i]);
}

/** All lines of one height through the grid (marching squares), joined end to end. */
export function contour({ cols, rows, step, z }: Grid, level: number): { line: Point[]; closed: boolean }[] {
  // An edge of the grid is known by its first corner: even numbers run to the right, odd ones run down.
  const links = new Map<number, number[]>();
  const link = (a: number, b: number) => {
    links.set(a, [...(links.get(a) ?? []), b]);
    links.set(b, [...(links.get(b) ?? []), a]);
  };
  for (let j = 0; j < rows - 1; j++) {
    for (let i = 0; i < cols - 1; i++) {
      const k = j * cols + i;
      const kind = +(z[k] > level) | (+(z[k + 1] > level) << 1) | (+(z[k + cols + 1] > level) << 2) | (+(z[k + cols] > level) << 3);
      if (kind === 0 || kind === 15) continue;
      const [top, left, right, bottom] = [2 * k, 2 * k + 1, 2 * k + 3, 2 * (k + cols)];
      if (kind === 1 || kind === 14) link(left, top);
      else if (kind === 2 || kind === 13) link(top, right);
      else if (kind === 4 || kind === 11) link(right, bottom);
      else if (kind === 7 || kind === 8) link(left, bottom);
      else if (kind === 3 || kind === 12) link(left, right);
      else if (kind === 6 || kind === 9) link(top, bottom);
      else {
        // A saddle: two corners up, two down, crosswise.
        const joined = (z[k] + z[k + 1] + z[k + cols] + z[k + cols + 1]) / 4 > level === (kind === 5);
        link(left, joined ? bottom : top);
        link(right, joined ? top : bottom);
      }
    }
  }
  const place = (edge: number): Point => {
    const k = edge >> 1;
    const other = edge % 2 ? k + cols : k + 1;
    const share = (level - z[k]) / (z[other] - z[k]);
    const [i, j] = [k % cols, Math.floor(k / cols)];
    return edge % 2 ? [i * step, (j + share) * step] : [(i + share) * step, j * step];
  };
  const out: { line: Point[]; closed: boolean }[] = [];
  const done = new Set<number>();
  const follow = (first: number) => {
    const line: Point[] = [];
    let [edge, before]: [number | undefined, number] = [first, -1];
    while (edge !== undefined && !done.has(edge)) {
      done.add(edge);
      line.push(place(edge));
      const next: number | undefined = links.get(edge)!.find((e) => e !== before && !done.has(e));
      [before, edge] = [edge, next];
    }
    return line;
  };
  for (const [edge, ends] of links) if (ends.length === 1 && !done.has(edge)) out.push({ line: follow(edge), closed: false });
  for (const edge of links.keys()) if (!done.has(edge)) out.push({ line: follow(edge), closed: true });
  return out.filter((l) => l.line.length > 2);
}

const f = (n: number) => Math.round(n * 10) / 10;

/** A soft path: curves from middle to middle, with the points as handles. */
function path(p: Point[], closed: boolean): string {
  const middle = (a: Point, b: Point) => `${f((a[0] + b[0]) / 2)} ${f((a[1] + b[1]) / 2)}`;
  const start = closed ? middle(p[0], p[1]) : `${f(p[0][0])} ${f(p[0][1])}`;
  let d = `M${start}`;
  for (let i = 1; i < p.length - 1; i++) d += `Q${f(p[i][0])} ${f(p[i][1])} ${middle(p[i], p[i + 1])}`;
  const end = p[p.length - 1];
  return closed ? `${d}Q${f(end[0])} ${f(end[1])} ${middle(end, p[0])}Q${f(p[0][0])} ${f(p[0][1])} ${start}Z` : `${d}L${f(end[0])} ${f(end[1])}`;
}

function inside([x, y]: Point, line: Point[]): boolean {
  let odd = false;
  for (let i = 0, j = line.length - 1; i < line.length; j = i++) {
    const [[ax, ay], [bx, by]] = [line[i], line[j]];
    if (ay > y !== by > y && x < ((bx - ax) * (y - ay)) / (by - ay) + ax) odd = !odd;
  }
  return odd;
}

/** Where a figure can stand on a line: level, and away from the names. */
function figure(line: Point[], hills: { x: number; y: number }[], width: number, height: number) {
  let best = { cost: 0.55, x: 0, y: 0, turn: 0 };
  for (let i = 4; i < line.length - 4; i += 3) {
    const [x, y] = line[i];
    const [dx, dy] = [line[i + 3][0] - line[i - 3][0], line[i + 3][1] - line[i - 3][1]];
    const turn = Math.atan(dy / (dx || 0.001));
    const crowded = hills.some((h) => Math.abs(h.x - x) < 74 && y - h.y > -34 && y - h.y < 52);
    if (crowded || x < 60 || y < 40 || x > width - 60 || y > height - 40) continue;
    const cost = Math.abs(turn) + (y > height * 0.9 ? 0.2 : 0);
    if (cost < best.cost) best = { cost, x, y, turn };
  }
  return best.x ? best : null;
}

export function survey(skills: { id: string; rating: number }[], width: number, height: number, inset: Inset): Survey {
  const [w, h] = [width - inset.left - inset.right, height - inset.top - inset.bottom];
  const page = w / h < 0.95 ? 'tall' : 'wide';
  const reach = Math.sqrt((w * h) / 13) * 0.43;
  const known = skills.filter((s) => PLACES[s.id]);

  // The ground bends a little everywhere: without that the hills would be perfect ovals.
  const [bendX, bendY, swell] = [tile(64, [2, 5], 11), tile(64, [2, 5], 23), tile(64, [2, 4], 5)];
  const [bend, scale] = [reach * 0.62, reach / 9];
  const warp = (x: number, y: number): Point => [x + bend * (at(bendX, x / scale, y / scale) - 0.5), y + bend * (at(bendY, x / scale, y / scale) - 0.5)];
  const lowest = Math.min(...known.map((s) => s.rating));
  const floor = (x: number, y: number) => lowest - 265 + 95 * at(swell, x / (scale * 2.2), y / (scale * 2.2));

  const hills = known.map((s) => {
    const { [page]: p, long, turn } = PLACES[s.id];
    const [x, y] = [inset.left + p[0] * w, inset.top + p[1] * h];
    return { id: s.id, height: s.rating, x, y, bent: warp(x, y), long, cos: Math.cos(turn), sin: Math.sin(turn) };
  });
  type Shape = (typeof hills)[number];
  const near = (hill: Shape, [x, y]: Point) => {
    const [dx, dy] = [x - hill.bent[0], y - hill.bent[1]];
    const [along, across] = [(dx * hill.cos + dy * hill.sin) / (reach * hill.long), (dy * hill.cos - dx * hill.sin) / (reach / hill.long)];
    return Math.exp(-(along * along + across * across));
  };
  // Neighbours lift each other, so the share of each is chosen such that every top ends exactly at its rating.
  const share = solve(
    hills.map((a) => hills.map((b) => near(b, a.bent))),
    hills.map((a) => a.height - floor(a.x, a.y)),
  );

  const [cols, rows] = [Math.ceil(width / STEP) + 1, Math.ceil(height / STEP) + 1];
  const z = new Float32Array(cols * rows);
  let [low, high] = [Infinity, -Infinity];
  for (let j = 0; j < rows; j++) {
    for (let i = 0; i < cols; i++) {
      const p = warp(i * STEP, j * STEP);
      let sum = floor(i * STEP, j * STEP);
      for (let k = 0; k < hills.length; k++) sum += share[k] * near(hills[k], p);
      z[j * cols + i] = sum;
      low = Math.min(low, sum);
      high = Math.max(high, sum);
    }
  }
  const grid = { cols, rows, step: STEP, z };

  const gap = high - low > 800 ? 50 : 25;
  let [thin, strong] = ['', ''];
  const rings = new Map<string, string>();
  const figures: Survey['figures'] = [];
  for (let level = Math.ceil(low / gap) * gap; level < high; level += gap) {
    for (const { line, closed } of contour(grid, level)) {
      const d = path(line, closed);
      if (level % (gap * 4)) thin += d;
      else {
        strong += d;
        const spot = line.length * STEP > 300 ? figure(line, hills, width - inset.right, height) : null;
        if (spot && !figures.some((o) => Math.hypot(o.x - spot.x, o.y - spot.y) < 150)) figures.push({ height: level, ...spot });
      }
      const round = closed ? hills.filter((a) => inside([a.x, a.y], line)) : [];
      if (round.length === 1) rings.set(round[0].id, (rings.get(round[0].id) ?? '') + d);
    }
  }
  return { width, height, hills: hills.map(({ id, x, y, height }) => ({ id, x, y, height, rings: rings.get(id) ?? '' })), thin, strong, gap, figures, grid, low, high, reach };
}
