/**
 * The fog over the map. Two sheets of cloud drift through each other; where a skill is well known the fog has no hold and
 * tears open. Drawn very small and stretched, because fog has no edges: a few milliseconds, a dozen times a second.
 */

import type { Point } from './line';
import { at, tile, type Tile } from './noise';

/** From here on a hill has a height that means something. Below it, map and list both say that it lies in fog. */
export const CLEAR = 0.28;

export type Ink = [red: number, green: number, blue: number];
export interface FogInk {
  lit: Ink;
  dark: Ink;
  /** The thickest fog, 0 to 1. */
  most: number;
}

const GRAIN = 5; // px of the page per dot of fog
const SIZE = 256;

let sheets: [banks: Tile, wisps: Tile] | undefined;

/** Clouds are noise that has been stirred: each dot is looked up a little to the side, by another piece of noise. */
function clouds(): [Tile, Tile] {
  const stir = (t: Tile, by: number, seed: number): Tile => {
    const [a, b] = [tile(SIZE, [3, 7], seed), tile(SIZE, [3, 7], seed + 1)];
    return { size: SIZE, values: t.values.map((_, i) => at(t, (i % SIZE) + by * (a.values[i] - 0.5), Math.floor(i / SIZE) + by * (b.values[i] - 0.5))) };
  };
  return [stir(tile(SIZE, [3, 6, 12, 24], 41), 46, 7), stir(tile(SIZE, [5, 11, 23], 97), 30, 19)];
}

export class Fog {
  private ctx: CanvasRenderingContext2D;
  private image: ImageData;
  private w: number;
  private h: number;
  /** For each hill: how much each dot belongs to it. */
  private share: Float32Array[];
  private depth: Float32Array;
  private last = '';

  constructor(canvas: HTMLCanvasElement, width: number, height: number, hills: Point[], reach: number, private ink: FogInk) {
    sheets ??= clouds();
    this.w = canvas.width = Math.ceil(width / GRAIN);
    this.h = canvas.height = Math.ceil(height / GRAIN);
    this.ctx = canvas.getContext('2d')!;
    this.image = this.ctx.createImageData(this.w, this.h);
    this.depth = new Float32Array(this.w * this.h);
    const wide = (reach * 1.28) ** 2;
    const [bend, noise] = [reach * 1.5, sheets[0]];
    this.share = hills.map(() => new Float32Array(this.w * this.h));
    for (let i = 0; i < this.depth.length; i++) {
      const [c, r] = [i % this.w, Math.floor(i / this.w)];
      // Bent, or the border between a clear hill and a foggy one would be a straight line.
      const [x, y] = [c * GRAIN + bend * (at(noise, c * 1.7, r * 1.7) - 0.5), r * GRAIN + bend * (at(noise, c * 1.7 + 120, r * 1.7 + 60) - 0.5)];
      let sum = 0.05; // land that belongs to no hill is unknown
      hills.forEach(([a, b], k) => (sum += this.share[k][i] = Math.exp(-((x - a) ** 2 + (y - b) ** 2) / wide)));
      for (const s of this.share) s[i] /= sum;
    }
  }

  /** `clear`: how well each hill is known, 0 to 1. */
  draw(seconds: number, clear: number[]) {
    const { w, h, depth, share, image, ink } = this;
    const key = clear.join();
    if (key !== this.last) {
      this.last = key;
      depth.fill(1);
      share.forEach((s, k) => {
        for (let i = 0; i < depth.length; i++) depth[i] -= s[i] * clear[k];
      });
    }
    const [banks, wisps] = sheets!;
    const [T, U] = [banks.values, wisps.values];
    const mask = SIZE - 1;
    // Both sheets move by fractions of a dot, or the drift would be seen to tick.
    const place = (perSecond: number, start: number) => {
      const v = start + (seconds * perSecond) / GRAIN;
      const whole = Math.floor(v);
      return [((whole % SIZE) + SIZE) % SIZE, v - whole];
    };
    const [[ti, tx], [tj, ty], [ui, ux], [uj, uy]] = [place(-4.2, 0), place(-1.1, 0), place(3.4, 90), place(-1.9, 31)];
    const [t00, t10, t01, t11] = [(1 - tx) * (1 - ty), tx * (1 - ty), (1 - tx) * ty, tx * ty];
    const [u00, u10, u01, u11] = [(1 - ux) * (1 - uy), ux * (1 - uy), (1 - ux) * uy, ux * uy];
    const data = image.data;
    const [[lr, lg, lb], [dr, dg, db]] = [ink.lit, ink.dark];
    for (let y = 0, i = 0; y < h; y++) {
      const [r0, r1] = [((y + tj) & mask) * SIZE, ((y + tj + 1) & mask) * SIZE];
      const [s0, s1] = [((y + tj + 6) & mask) * SIZE, ((y + tj + 7) & mask) * SIZE];
      const [q0, q1] = [((y + uj) & mask) * SIZE, ((y + uj + 1) & mask) * SIZE];
      for (let x = 0; x < w; x++, i++) {
        const deep = depth[i];
        const o = i * 4;
        if (deep < 0.07) {
          data[o + 3] = 0;
          continue;
        }
        const [c, e] = [(x + ti) & mask, (x + ti + 1) & mask];
        const [a, b] = [(x + ui) & mask, (x + ui + 1) & mask];
        const bank = T[r0 + c] * t00 + T[r0 + e] * t10 + T[r1 + c] * t01 + T[r1 + e] * t11;
        const wisp = U[q0 + a] * u00 + U[q0 + b] * u10 + U[q1 + a] * u01 + U[q1 + b] * u11;
        const cloud = bank * 0.62 + wisp * 0.38;
        let thick = deep * 1.62 - 0.52 + (cloud - 0.5) * 1.5 * (1 - 0.55 * deep * deep);
        thick = thick < 0 ? 0 : thick > 1 ? 1 : thick;
        // Light comes from above: a bank is bright where it rises and dim below.
        const [c1, e1] = [(c + 5) & mask, (e + 5) & mask];
        const below = T[s0 + c1] * t00 + T[s0 + e1] * t10 + T[s1 + c1] * t01 + T[s1 + e1] * t11;
        let lit = 0.56 + (bank - below) * 0.9 + (cloud - 0.5) * 0.8;
        lit = lit < 0 ? 0 : lit > 1 ? 1 : lit;
        data[o] = dr + (lr - dr) * lit;
        data[o + 1] = dg + (lg - dg) * lit;
        data[o + 2] = db + (lb - db) * lit;
        data[o + 3] = 255 * ink.most * thick * thick * (3 - 2 * thick);
      }
    }
    this.ctx.putImageData(image, 0, 0);
  }
}
