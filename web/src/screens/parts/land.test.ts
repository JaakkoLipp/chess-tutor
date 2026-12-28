import { describe, expect, it } from 'vitest';
import { contour, survey } from './land';
import { smooth } from './line';

const IDS = ['patience', 'threats', 'calculation', 'opening', 'loose', 'fork', 'discovered', 'planning', 'pin', 'skewer', 'backrank', 'mate', 'endgame'];
const skills = IDS.map((id, i) => ({ id, rating: 640 + ((i * 137) % 260) }));
const inset = { left: 40, right: 40, top: 40, bottom: 40 };

describe('the land', () => {
  it.each([[1000, 860], [390, 540]])('is as high at every top as the rating says (%i x %i)', (width, height) => {
    const land = survey(skills, width, height, inset);
    const { cols, step, z } = land.grid;
    for (const h of land.hills) {
      const ground = z[Math.round(h.y / step) * cols + Math.round(h.x / step)];
      expect(Math.abs(ground - h.height)).toBeLessThan(12); // the next point of the grid is a few px away from the top
      expect(h.x > 0 && h.x < width && h.y > 0 && h.y < height).toBe(true);
    }
  });

  it('gives lines of its own to a hill that stands out', () => {
    const land = survey(skills, 1000, 860, inset);
    const highest = land.hills.reduce((a, b) => (a.height > b.height ? a : b));
    expect(highest.rings).toMatch(/^M.*Z$/);
  });

  it('follows a line round a summit and back to its beginning', () => {
    const [cols, rows] = [21, 21];
    const z = Float32Array.from({ length: cols * rows }, (_, i) => 10 - Math.hypot((i % cols) - 10, Math.floor(i / cols) - 10));
    const lines = contour({ cols, rows, step: 1, z }, 4.5);
    expect(lines).toHaveLength(1);
    expect(lines[0].closed).toBe(true);
    for (const [x, y] of lines[0].line) expect(Math.hypot(x - 10, y - 10)).toBeCloseTo(5.5, 0);
  });
});

it('a smooth curve does not swing past its points', () => {
  const ys = [...smooth([[0, 50], [10, 50], [20, 90], [30, 90]]).matchAll(/(-?[\d.]+) (-?[\d.]+)/g)].map((m) => Number(m[2]));
  expect(Math.min(...ys)).toBeGreaterThanOrEqual(50);
  expect(Math.max(...ys)).toBeLessThanOrEqual(90);
});
