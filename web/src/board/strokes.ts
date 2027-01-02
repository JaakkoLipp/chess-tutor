/**
 * The shapes of Maren's marks: what a marker leaves on the board when a right hand draws quickly.
 * Units are squares, the origin is the top left corner of the board as seen. Everything is seeded by the mark itself.
 */

import type { Color, Square, Tone } from '../lib/protocol';
import { hash, random } from '../lib/seeded';

type Point = [number, number];

/** One pull of the pen: its outline, the line it was drawn along, and when it happens (0 to 1 of the whole mark). */
export interface Stroke {
  shape: string;
  spine: string;
  reach: number; // how wide the spine must be to uncover the whole shape
  start: number;
  end: number;
}

export function centre(square: Square, view: Color): Point {
  const x = square.charCodeAt(0) - 97;
  const y = 56 - square.charCodeAt(1);
  return view === 'white' ? [x + 0.5, y + 0.5] : [7.5 - x, 7.5 - y];
}

const add = (a: Point, b: Point, k = 1): Point => [a[0] + b[0] * k, a[1] + b[1] * k];
const sub = (a: Point, b: Point): Point => [a[0] - b[0], a[1] - b[1]];
const size = (a: Point) => Math.hypot(a[0], a[1]);
const unit = (a: Point): Point => [a[0] / (size(a) || 1), a[1] / (size(a) || 1)];
const left = (a: Point): Point => [a[1], -a[0]];
const f = (n: number) => String(Math.round(n * 1000) / 1000);
const line = (pts: Point[]) => 'M' + pts.map((p) => `${f(p[0])} ${f(p[1])}`).join('L');

/** Points along a quadratic curve. */
function bend(a: Point, c: Point, b: Point, steps: number): Point[] {
  return Array.from({ length: steps + 1 }, (_, i) => {
    const t = i / steps;
    const [u, v, w] = [(1 - t) ** 2, 2 * t * (1 - t), t * t];
    return [a[0] * u + c[0] * v + b[0] * w, a[1] * u + c[1] * v + b[1] * w];
  });
}

/** Slow noise between -1 and 1, for a hand that is steady but not a ruler. */
function wobble(rnd: () => number): (t: number) => number {
  const [a, b, c, d] = [rnd() * 6.28, rnd() * 6.28, 2 + rnd() * 2, 4 + rnd() * 3];
  return (t) => 0.65 * Math.sin(a + c * t * 3) + 0.35 * Math.sin(b + d * t * 3);
}

/** Give a line the body of a marker stroke: `width(t)` is its breadth at t = 0 to 1. */
function pull(pts: Point[], width: (t: number) => number, start: number, end: number): Stroke {
  const [one, two]: [Point[], Point[]] = [[], []];
  let widest = 0;
  pts.forEach((p, i) => {
    const dir = unit(sub(pts[Math.min(i + 1, pts.length - 1)], pts[Math.max(i - 1, 0)]));
    const w = width(i / (pts.length - 1)) / 2;
    widest = Math.max(widest, w);
    one.push(add(p, left(dir), w));
    two.unshift(add(p, left(dir), -w));
  });
  // The spine runs a little past both ends, so that it uncovers the rounded tips too.
  const [first, last] = [pts[0], pts[pts.length - 1]];
  const spine = [add(first, unit(sub(first, pts[1])), 0.06), ...pts, add(last, unit(sub(last, pts[pts.length - 2])), 0.06)];
  return { shape: `${line([...one, ...two])}Z`, spine: line(spine), reach: widest * 2 + 0.14, start, end };
}

/** `weight` is the breadth of the pen: 1 is her marker, less is a pencil. `full`: something stands at the end, and the head stops short of it. */
export function arrow(from: Square, to: Square, view: Color, tone: Tone, weight = 1, full = false): Stroke[] {
  const rnd = random(hash(`${from}${to}${tone}`));
  const [a, b] = [centre(from, view), centre(to, view)];
  const way = sub(b, a);
  const [dx, dy] = [Math.abs(way[0]), Math.abs(way[1])];
  const knight = (dx === 1 && dy === 2) || (dx === 2 && dy === 1);
  const solid = tone === 'danger'; // danger has its own shape, not only its own colour
  const w = wobble(rnd);
  const short = full ? -0.3 : -0.14;

  let spine: Point[];
  if (knight) {
    const long: Point = dx > dy ? [way[0], 0] : [0, way[1]];
    const corner = add(a, long);
    const [u, v] = [unit(long), unit(sub(b, corner))];
    const r = 0.5 + rnd() * 0.08;
    const begin = add(a, u, 0.3);
    const turn = add(corner, u, -r);
    const sway = left(u);
    spine = [
      ...bend(begin, add(add(begin, sub(turn, begin), 0.5), sway, 0.035 * w(1)), turn, 10),
      ...bend(turn, add(corner, u, 0.03), add(corner, v, r), 12).slice(1),
      ...bend(add(corner, v, r), add(corner, v, 0.7), add(b, v, short), 4).slice(1),
    ];
  } else {
    const u = unit(way);
    const length = size(way);
    // A step to the next square: drawn from the middle of the old one to the foot of the piece, so that it stays visible.
    const step = length < 1.5;
    const [begin, tip] = [add(a, u, step ? -0.12 : 0.3), add(b, u, step ? -0.3 : short)];
    // Hardly curved: the eye has to follow the diagonal, not the pen.
    const arch = (rnd() < 0.5 ? -1 : 1) * (0.022 + 0.011 * length) * (0.8 + rnd() * 0.4);
    const middle = add(add(begin, sub(tip, begin), 0.5 + (rnd() - 0.5) * 0.12), left(u), arch * 2);
    spine = bend(begin, middle, tip, Math.max(10, Math.round(length * 6)));
  }

  const tip = spine[spine.length - 1];
  const dir = unit(sub(tip, spine[spine.length - 4]));
  const side = left(dir);
  const k = (size(way) < 1.5 ? 0.78 : 1) * (0.35 + 0.65 * weight);
  const [back, half] = (solid ? [0.36, 0.2] : [0.27, 0.235]).map((n) => n * k);
  const [one, two] = [add(add(tip, dir, -back * 1.03), side, half), add(add(tip, dir, -back * 0.97), side, -half * 1.04)];

  // The shaft stops inside the head, so that the tip stays sharp.
  const keep = spine.filter((p) => size(sub(tip, p)) > (solid ? back * 0.7 : 0.05));
  const shaft = pull(keep, (t) => weight * (0.072 + 0.048 * t + 0.006 * w(t)), 0, 0.68);
  if (!solid) {
    const barbs = [...bend(one, add(add(one, sub(tip, one), 0.5), side, -0.02), tip, 6), ...bend(tip, add(add(two, sub(tip, two), 0.5), side, 0.02), two, 6).slice(1)];
    return [shaft, { ...pull(barbs, (t) => weight * (0.085 + 0.034 * Math.sin(Math.PI * t)), 0.66, 1), reach: 0.3 }];
  }
  const notch = add(tip, dir, -back * 0.76);
  return [shaft, { shape: `${line([tip, one, notch, two])}Z`, spine: line([add(tip, dir, -back - 0.1), add(tip, dir, 0.1)]), reach: 0.7, start: 0.62, end: 1 }];
}

/** A loop round the piece. Danger goes round twice; "it holds" ends in a tick. */
export function ring(square: Square, view: Color, tone: Tone): Stroke[] {
  const rnd = random(hash(`${square}${tone}ring`));
  const mid = centre(square, view);
  const turns = (tone === 'danger' ? 2 : 1) + 0.1 + rnd() * 0.06;
  const from = -1.15 - rnd() * 0.5; // a right hand starts at the top right and goes left
  const [squash, tilt, phase] = [0.965 + rnd() * 0.02, rnd() * 3, rnd() * 6.28];
  const steps = Math.round(turns * 44);
  const pts = Array.from({ length: steps + 1 }, (_, i): Point => {
    const t = i / steps;
    const angle = from - t * turns * 2 * Math.PI;
    const r = 0.462 - 0.034 * t + 0.009 * Math.sin(2 * angle + phase);
    const [x, y] = [r * Math.cos(angle - tilt), r * squash * Math.sin(angle - tilt)];
    // The second round of a quick hand never lies on the first one: here apart, there across it.
    const slip = tone === 'danger' ? 0.1 * Math.max(0, t - 0.4) : 0;
    return [mid[0] + x * Math.cos(tilt) - y * Math.sin(tilt) + slip * Math.cos(phase), mid[1] + x * Math.sin(tilt) + y * Math.cos(tilt) + slip * Math.sin(phase)];
  });
  const thick = tone === 'danger' ? 0.036 : 0.06;
  const w = wobble(rnd);
  const body = (t: number) => thick * (0.72 + 0.4 * Math.sin(Math.PI * Math.min(1, t * 1.15 + 0.12)) + 0.08 * w(t));
  if (tone !== 'good') return [pull(pts, body, 0, 1)];
  const tick = [...bend(add(mid, [0.15, 0.29]), add(mid, [0.23, 0.35]), add(mid, [0.27, 0.45]), 5), ...bend(add(mid, [0.27, 0.45]), add(mid, [0.36, 0.24]), add(mid, [0.52, 0.06]), 8).slice(1)];
  return [pull(pts, body, 0, 0.72), pull(tick, (t) => 0.06 + 0.035 * Math.sin(Math.PI * t), 0.72, 1)];
}

/** Quick parallel strokes across a square, for squares nobody looks after. */
export function hatch(square: Square, view: Color, tone: Tone): Stroke[] {
  const rnd = random(hash(`${square}${tone}hatch`));
  const [cx, cy] = centre(square, view);
  const count = 6;
  return Array.from({ length: count }, (_, i): Stroke => {
    // Lines of x + y = c, clipped to a square with a small margin.
    const c = -0.68 + (1.36 * (i + 0.5)) / count + (rnd() - 0.5) * 0.05;
    const m = 0.42;
    const [lo, hi] = [Math.max(-m, c - m), Math.min(m, c + m)];
    const a: Point = [cx + lo + rnd() * 0.03, cy + c - lo];
    const b: Point = [cx + hi - rnd() * 0.03, cy + c - hi];
    const mid = add(add(a, sub(b, a), 0.5), [0.02 * (rnd() - 0.5), 0.02 * (rnd() - 0.5)]);
    return pull(bend(a, mid, b, 6), (t) => 0.026 + 0.016 * Math.sin(Math.PI * t), (i / count) * 0.8, ((i + 1) / count) * 0.8 + 0.2);
  });
}
