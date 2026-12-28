/** The isobars round Maren's portrait: one pressure field, drawn as closed lines that never touch each other. */

/** Radius of line i, in portrait radii would be neater, but the lines must keep their distance on every screen: px. */
export const base = (i: number, inner: number) => inner + 13 * i + 0.75 * i * i;

const WAVES = [
  { k: 1, a: 0.5, turn: 0.0021, drift: 0.05, at: 0.4 },
  { k: 2, a: 0.42, turn: -0.0031, drift: -0.037, at: 2.1 },
  { k: 3, a: 0.24, turn: 0.0042, drift: 0.061, at: 4.4 },
  { k: 5, a: 0.07, turn: -0.006, drift: 0.083, at: 1.2 },
];

/**
 * How far line `r` bulges at `angle`: about -1 to 1. The shape changes slowly from line to line (`turn`) and with time
 * (`drift`), so neighbours follow each other like lines on a weather chart.
 */
export function bulge(angle: number, r: number, time: number): number {
  let n = 0;
  for (const w of WAVES) n += w.a * Math.sin(w.k * angle + w.at + w.turn * r + w.drift * time);
  return n;
}

/** Near the portrait the lines are almost circles, far away they wander. */
export const sway = (r: number, inner: number) => Math.min(0.17, 0.012 + 0.00042 * (r - inner));

const STEPS = 96;

export function trace(ctx: CanvasRenderingContext2D, x: number, y: number, r: number, inner: number, time: number, push = 0) {
  const s = sway(r, inner);
  ctx.beginPath();
  // Quadratic curves through the midpoints: smooth with few points.
  const point = (i: number): [number, number] => {
    const angle = (i / STEPS) * 2 * Math.PI;
    const d = r * (1 + s * bulge(angle, r, time)) + push;
    return [x + d * Math.cos(angle), y + d * 0.985 * Math.sin(angle)];
  };
  let [px, py] = point(0);
  const [qx, qy] = point(-1);
  ctx.moveTo((px + qx) / 2, (py + qy) / 2);
  for (let i = 1; i <= STEPS; i++) {
    const [nx, ny] = point(i);
    ctx.quadraticCurveTo(px, py, (px + nx) / 2, (py + ny) / 2);
    [px, py] = [nx, ny];
  }
  ctx.closePath();
}
