<!--
  The isobars. They spread over the whole page from Maren's portrait; the ones near her move.
  Idle they breathe, her voice runs outwards in amber, the student's voice runs inwards in blue.
  The far lines are drawn once per size, because nobody should pay battery for a wallpaper.
-->
<script lang="ts">
  import { base, trace } from './rings';

  interface Props {
    /** The portrait the lines belong to. */
    around: HTMLElement | undefined;
    voice: () => number;
    ear: () => number;
    listening: boolean;
    thinking: boolean;
    /** Every change sends one quiet ring outwards: Maren has noticed something. */
    nods: number;
    /** Every change runs the rings once across the whole page: you won. */
    sweeps?: number;
    light: string;
    /** The words. The lines stop before them, as if they stood in fog. */
    keepClear?: HTMLElement;
  }
  let { around, voice, ear, listening, thinking, nods, sweeps = 0, light, keepClear }: Props = $props();

  let far: HTMLCanvasElement;
  let near: HTMLCanvasElement;
  let rings: HTMLElement;
  let page = $state({ width: 0, height: 0 });

  const SPEED = 260; // px per second
  const SPAN = 1.6; // seconds of sound that are on their way
  const REACH = 330; // px: beyond this the lines stand still

  /** The last moments of loudness; a ring at distance d shows what was loud d / SPEED seconds ago. */
  class Trail {
    private samples = new Float32Array(160);
    private last = 0;
    push(now: number, value: number) {
      const n = this.samples.length;
      const step = SPAN / n;
      while (this.last < now) {
        this.samples[Math.floor(this.last / step) % n] = value;
        this.last = Math.max(this.last + step, now - SPAN);
      }
    }
    at(now: number, ago: number) {
      if (ago < 0 || ago >= SPAN - 0.05) return 0;
      const step = SPAN / this.samples.length;
      return this.samples[(Math.floor((now - ago) / step) + this.samples.length) % this.samples.length];
    }
  }
  const out = new Trail();
  const inward = new Trail();
  const waves: { start: number; strength: number }[] = [];
  let sweepStart = -10;

  $effect(() => {
    if (nods) waves.push({ start: performance.now() / 1000, strength: 0.5 });
  });
  $effect(() => {
    if (sweeps) sweepStart = performance.now() / 1000;
  });

  $effect(() => {
    // Everything that changes the look of the lines restarts the drawing.
    void light;
    if (!around || !page.width) return;
    const still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const style = getComputedStyle(near);
    const [line, lamp, sky] = ['--line', '--lamp-fill', '--sky'].map((v) => style.getPropertyValue(v).trim());
    const dpr = Math.min(2, window.devicePixelRatio || 1);
    const [fctx, nctx] = [far.getContext('2d')!, near.getContext('2d')!];

    const size = (REACH + 40) * 2;
    let centre = { x: 0, y: 0, inner: 0 };
    far.width = page.width * dpr;
    far.height = page.height * dpr;
    near.width = near.height = size * dpr;

    /** She may move across the room; the lines go with her, and they always stop before her words. */
    function follow(now: number) {
      const home = rings.getBoundingClientRect();
      const at = around!.getBoundingClientRect();
      const next = { x: at.left - home.left + at.width / 2, y: at.top - home.top + at.height / 2, inner: at.width / 2 + 11 };
      if (Math.abs(next.x - centre.x) + Math.abs(next.y - centre.y) + Math.abs(next.inner - centre.inner) > 0.3) {
        centre = next;
        near.style.translate = `${centre.x - size / 2}px ${centre.y - size / 2}px`;
        wide(now);
      }
      if (!keepClear) return;
      const words = keepClear.getBoundingClientRect();
      const goal = [words.left - home.left, words.right - home.left, words.top - home.top, words.bottom - home.top];
      if (goal.every((v, i) => Math.abs(v - clear[i]) < 0.5)) return;
      // The edge of the fog moves, it does not jump; only the first time it is simply there.
      const step = clear[1] ? 0.16 : 1;
      clear = goal.map((v, i) => (Math.abs(v - clear[i]) < 1 ? v : clear[i] + (v - clear[i]) * step));
      spread();
      wide(now);
    }

    // The fog before her words: a soft patch that is rubbed out of the lines. A mask in the styles would do the same,
    // but then the browser has to paint the whole page again for every breath.
    let clear = [0, 0, 0, 0]; // left, right, top, bottom of the words
    let patch = [0, 0, 0, 0]; // x, y, width, height
    const fog = document.createElement('canvas');
    const [WIDE, HIGH, COARSE] = [90, 70, 8];

    function spread() {
      const [left, right, top] = clear;
      patch = [left - WIDE, top - HIGH, right - left + 2 * WIDE, page.height - top + HIGH];
      const [w, h] = [Math.ceil(patch[2] / COARSE), Math.max(1, Math.ceil(patch[3] / COARSE))];
      [fog.width, fog.height] = [w, h];
      const ctx = fog.getContext('2d')!;
      const layer = (x: number, y: number, stops: [number, number][]) => {
        const g = ctx.createLinearGradient(0, 0, x, y);
        for (const [at, alpha] of stops) g.addColorStop(Math.min(1, at), `rgb(0 0 0 / ${alpha})`);
        ctx.fillStyle = g;
        ctx.fillRect(0, 0, w, h);
      };
      layer(w, 0, [[0, 0], [WIDE / patch[2], 1], [1 - WIDE / patch[2], 1], [1, 0]]);
      ctx.globalCompositeOperation = 'destination-in';
      layer(0, h, [[0, 0], [HIGH / patch[3], 1]]);
    }

    /** `x`, `y`: where the canvas lies on the page. */
    function rub(ctx: CanvasRenderingContext2D, x: number, y: number) {
      if (!keepClear || !patch[2]) return;
      ctx.globalAlpha = 1;
      ctx.globalCompositeOperation = 'destination-out';
      ctx.drawImage(fog, patch[0] - x, patch[1] - y, patch[2], patch[3]);
      if (page.width <= 640) {
        // On a phone the words stand beside her, and everything below them is for the hands.
        const from = clear[3] - 40 - y;
        const g = ctx.createLinearGradient(0, from, 0, from + 70);
        g.addColorStop(0, 'rgb(0 0 0 / 0)');
        g.addColorStop(1, '#000');
        ctx.fillStyle = g;
        ctx.fillRect(-x, from, page.width, page.height);
      }
      ctx.globalCompositeOperation = 'source-over';
    }

    /** The far lines, and once in a while the ring that runs across the page. */
    function wide(now: number) {
      const { x, y, inner } = centre;
      const end = Math.hypot(Math.max(x, page.width - x), Math.max(y, page.height - y)) * 1.1;
      fctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      fctx.clearRect(0, 0, page.width, page.height);
      const front = (now - sweepStart) * 900;
      for (let i = 0, r = base(0, inner); r < end; r = base(++i, inner)) {
        if (r < REACH) continue;
        const lit = Math.exp(-(((r - front) / 130) ** 2)) * Math.max(0, 1 - front / (end * 1.15));
        trace(fctx, x, y, r, inner, 0, lit * 7);
        fctx.lineWidth = i % 5 === 0 ? 1.5 : 1;
        fctx.globalAlpha = 0.3 + 0.5 * Math.exp(-(r - REACH) / 420);
        fctx.strokeStyle = line;
        fctx.stroke();
        if (lit > 0.02) {
          fctx.globalAlpha = lit * 0.85;
          fctx.lineWidth = 1.7;
          fctx.strokeStyle = lamp;
          fctx.stroke();
        }
      }
      rub(fctx, 0, 0);
    }

    let frame = 0;
    let lastDraw = 0;
    let drift = 0;
    let swept = true;

    function draw(ms: number) {
      frame = requestAnimationFrame(draw);
      const now = ms / 1000;
      follow(now);
      const [v, e] = [voice(), listening ? ear() : 0];
      while (waves.length && now - waves[0].start > SPAN) waves.shift();
      const sweeping = now - sweepStart < 3.2;
      const busy = v > 0.01 || listening || waves.length > 0 || sweeping || thinking;
      out.push(now, v);
      inward.push(now, e);
      // Breathing does not need sixty frames a second.
      if (!busy && quiet(now) && ms - lastDraw < 48) return;
      const step = Math.min(0.1, (ms - lastDraw) / 1000);
      lastDraw = ms;
      drift += step * (thinking ? 7 : 1); // while she thinks, the weather moves faster
      if (sweeping || !swept) wide(now);
      swept = !sweeping;

      const { inner } = centre;
      const mid = size / 2;
      nctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      nctx.clearRect(0, 0, size, size);
      for (let i = 0, r = base(0, inner); r < REACH; r = base(++i, inner)) {
        const d = r - inner;
        const calm = 1 - d / (REACH - inner); // everything dies away towards the still lines
        const wave = waves.reduce((sum, w) => sum + w.strength * Math.exp(-((((now - w.start) * SPEED - d - 10) / 26) ** 2)), 0);
        const spoken = Math.min(1, out.at(now, d / SPEED) + wave) * calm ** 0.7;
        const heard = inward.at(now, (REACH - inner - d) / SPEED) * (0.35 + 0.65 * calm);
        const breath = still ? 0 : Math.sin(now * 0.75 - i * 0.42) * 1.5 * calm;
        trace(nctx, mid, mid, r, inner, still ? 0 : drift * calm, breath + (spoken - heard) * 6.5);
        nctx.lineWidth = i % 5 === 0 ? 1.5 : 1;
        nctx.globalAlpha = 0.95 - 0.15 * (1 - calm);
        nctx.strokeStyle = line;
        nctx.stroke();
        for (const [amount, colour] of [[spoken, lamp], [heard, sky]] as const) {
          if (amount < 0.02) continue;
          nctx.globalAlpha = Math.min(1, amount * 1.25);
          nctx.lineWidth = 1 + 1.7 * amount;
          nctx.strokeStyle = colour;
          nctx.stroke();
        }
      }
      rub(nctx, centre.x - mid, centre.y - mid);
    }
    const quiet = (now: number) => out.at(now, 0.2) + out.at(now, 0.7) + inward.at(now, 0.2) + inward.at(now, 0.7) < 0.03;

    follow(performance.now() / 1000);
    frame = requestAnimationFrame(draw);
    return () => cancelAnimationFrame(frame);
  });
</script>

<div class="rings" bind:this={rings} aria-hidden="true" bind:clientWidth={page.width} bind:clientHeight={page.height}>
  <canvas class="far" bind:this={far}></canvas>
  <canvas class="near" bind:this={near}></canvas>
</div>

<style>
  .rings {
    position: absolute;
    inset: 0;
    overflow: hidden;
    pointer-events: none;
  }
  canvas {
    position: absolute;
    inset: 0 auto auto 0;
  }
  .far {
    width: 100%;
    height: 100%;
  }
  .near {
    width: 740px;
    height: 740px;
  }
</style>
