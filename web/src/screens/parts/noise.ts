/** Soft randomness without a seam: layers of gradient noise on a square tile that repeats in both directions. */

import { random } from '../../lib/seeded';

export interface Tile {
  size: number;
  /** Row by row, 0 to 1. */
  values: Float32Array;
}

const ease = (t: number) => t * t * t * (t * (t * 6 - 15) + 10);

/** `cells`: how many bumps fit across the tile, layer by layer, from coarse to fine. */
export function tile(size: number, cells: number[], seed: number): Tile {
  const next = random(seed);
  const values = new Float32Array(size * size);
  cells.forEach((n, layer) => {
    const weight = 0.55 ** layer;
    const lean = Float32Array.from({ length: n * n }, () => next() * 2 * Math.PI);
    const [gx, gy] = [lean.map(Math.cos), lean.map(Math.sin)];
    for (let y = 0; y < size; y++) {
      const v = (y / size) * n;
      const j = Math.floor(v);
      const [fy, sy, top, bottom] = [v - j, ease(v - j), j * n, ((j + 1) % n) * n];
      for (let x = 0; x < size; x++) {
        const u = (x / size) * n;
        const i = Math.floor(u);
        const [fx, sx, i1] = [u - i, ease(u - i), (i + 1) % n];
        const a = gx[top + i] * fx + gy[top + i] * fy;
        const b = gx[top + i1] * (fx - 1) + gy[top + i1] * fy;
        const c = gx[bottom + i] * fx + gy[bottom + i] * (fy - 1);
        const d = gx[bottom + i1] * (fx - 1) + gy[bottom + i1] * (fy - 1);
        const [up, down] = [a + (b - a) * sx, c + (d - c) * sx];
        values[y * size + x] += weight * (up + (down - up) * sy);
      }
    }
  });
  let [low, high] = [Infinity, -Infinity];
  for (const v of values) {
    low = Math.min(low, v);
    high = Math.max(high, v);
  }
  return { size, values: values.map((v) => (v - low) / (high - low)) };
}

/** The value anywhere on the endless tiling. */
export function at({ size, values }: Tile, x: number, y: number): number {
  const wrap = (n: number) => ((n % size) + size) % size;
  const [i, j] = [Math.floor(x), Math.floor(y)];
  const [fx, fy, c, c1, r, r1] = [x - i, y - j, wrap(i), wrap(i + 1), wrap(j) * size, wrap(j + 1) * size];
  const up = values[r + c] * (1 - fx) + values[r + c1] * fx;
  return up + (values[r1 + c] * (1 - fx) + values[r1 + c1] * fx - up) * fy;
}
