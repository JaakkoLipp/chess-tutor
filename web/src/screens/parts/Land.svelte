<!--
  The map: skills are hills, their rating is the height, and what Maren has not seen enough of lies in fog. From below
  to above: the relief, the contour lines, the fog, the names. The names are buttons; so is the land around them.
-->
<script lang="ts">
  import { untrack } from 'svelte';
  import type { Skill } from '../../lib/api';
  import { light } from '../../lib/light.svelte';
  import { CLEAR, Fog, type FogInk, type Ink } from './fog';
  import { survey, type Inset, type Survey } from './land';

  interface Props {
    skills: Skill[];
    /** How clear each skill was on the last visit: the fog begins there and lifts to where it is now. */
    before: Record<string, number>;
    inset: Inset;
    chosen: string | null;
    pointed: string | null;
    onchoose: (id: string | null) => void;
    onpoint: (id: string | null) => void;
  }
  let { skills, before, inset, chosen, pointed, onchoose, onpoint }: Props = $props();

  interface Palette {
    tint: Ink;
    bright: Ink;
    shadow: Ink;
    /** Where the light comes from: the window on the left by day, the lamp on the right in the evening. */
    from: number;
    fog: FogInk;
  }
  const PALETTES: Record<'morning' | 'evening', Palette> = {
    morning: { tint: [127, 157, 164], bright: [253, 253, 248], shadow: [28, 47, 56], from: -1, fog: { lit: [252, 253, 252], dark: [213, 222, 224], most: 0.97 } },
    evening: { tint: [104, 136, 146], bright: [242, 196, 128], shadow: [3, 9, 12], from: 1, fog: { lit: [84, 104, 113], dark: [45, 64, 73], most: 0.95 } },
  };

  let box = $state({ width: 0, height: 0 });
  // Steps of 24 px: while a window is being resized the drawing stretches a little instead of being made anew each time.
  const size = $derived({ width: Math.round(box.width / 24) * 24, height: Math.round(box.height / 24) * 24 });
  const heights = $derived(skills.map((s) => `${s.id}:${s.rating}`).join());
  const land = $derived.by((): Survey | null => {
    // Only the heights make the land; a refresh that brings the same ones must not survey it again.
    return heights && size.width && size.height ? survey(untrack(() => skills), size.width, size.height, inset) : null;
  });
  const of = (id: string) => skills.find((s) => s.id === id)!;

  let relief: HTMLCanvasElement;
  let sky: HTMLCanvasElement;
  let frame: HTMLElement;

  /** Tint by height, light and shadow by slope, as on a printed map. */
  function shade({ grid: { cols, rows, step, z }, low, high }: Survey, p: Palette) {
    relief.width = cols;
    relief.height = rows;
    const ctx = relief.getContext('2d')!;
    const image = ctx.createImageData(cols, rows);
    for (let j = 0, i = 0; j < rows; j++) {
      for (let c = 0; c < cols; c++, i++) {
        const dx = (z[c < cols - 1 ? i + 1 : i] - z[c ? i - 1 : i]) / step;
        const dy = (z[j < rows - 1 ? i + cols : i] - z[j ? i - cols : i]) / step;
        const [nx, ny] = [-dx * 0.2, -dy * 0.2];
        const lit = (nx * p.from * 0.62 - ny * 0.62 + 0.48) / Math.hypot(nx, ny, 1) - 0.48;
        const up = Math.max(0, (z[i] - low) / (high - low)) ** 1.25;
        const [ground, glow] = [0.07 + 0.42 * up, lit > 0 ? lit * 0.62 : -lit * 0.5];
        const ink = lit > 0 ? p.bright : p.shadow;
        const all = glow + ground * (1 - glow);
        for (let k = 0; k < 3; k++) image.data[i * 4 + k] = (ink[k] * glow + p.tint[k] * ground * (1 - glow)) / all;
        image.data[i * 4 + 3] = all * 255;
      }
    }
    ctx.putImageData(image, 0, 0);
  }

  $effect(() => {
    if (land) shade(land, PALETTES[light.now]);
  });

  const LIFT = 2600; // ms
  let began = 0;

  $effect(() => {
    if (!land) return;
    const hills = land.hills;
    const goal = hills.map((h) => of(h.id).sure);
    const from = hills.map((h, i) => Math.min(goal[i], before[h.id] ?? 0));
    const fog = new Fog(sky, land.width, land.height, hills.map((h) => [h.x, h.y]), land.reach, PALETTES[light.now].fog);
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return fog.draw(0, goal);
    began ||= performance.now() + 500;
    let [request, drawn] = [0, 0];
    const step = (now: number) => {
      request = requestAnimationFrame(step);
      const lifting = now < began + LIFT * 1.5;
      if (now - drawn < (lifting ? 30 : 80)) return;
      drawn = now;
      // It clears from the window side, one hill after the other.
      const clear = goal.map((g, i) => {
        const t = Math.max(0, Math.min(1, (now - began) / LIFT - 0.45 * (hills[i].x / land.width)));
        return from[i] + (g - from[i]) * t * t * (3 - 2 * t);
      });
      fog.draw(now / 1000, clear);
    };
    request = requestAnimationFrame(step);
    return () => cancelAnimationFrame(request);
  });

  /** The hill under the pointer, if any. */
  function under(e: PointerEvent | MouseEvent): string | null {
    if (!land) return null;
    const b = frame.getBoundingClientRect();
    const [x, y] = [((e.clientX - b.left) / b.width) * land.width, ((e.clientY - b.top) / b.height) * land.height];
    const near = land.hills.map((h) => ({ id: h.id, d: Math.hypot(h.x - x, h.y - y) })).sort((a, c) => a.d - c.d)[0];
    return near.d < land.reach * 1.15 ? near.id : null;
  }

  function onpointermove(e: PointerEvent) {
    if (e.pointerType !== 'mouse') return;
    onpoint(under(e));
    frame.style.setProperty('--px', ((e.clientX / innerWidth) * 2 - 1).toFixed(3));
    frame.style.setProperty('--py', ((e.clientY / innerHeight) * 2 - 1).toFixed(3));
  }

  /** The names in the order of the land, with what is known about each. */
  const names = $derived((land?.hills ?? []).map((h) => ({ ...h, skill: of(h.id), clear: of(h.id).sure >= CLEAR })));
  /** Figures on the lines are for land one can see. */
  const figures = $derived(
    (land?.figures ?? []).filter((f) => {
      const near = names.map((h) => ({ sure: h.skill.sure, d: Math.hypot(h.x - f.x, h.y - f.y) })).sort((a, b) => a.d - b.d);
      return near[0].sure > 0.5 && near[1].sure > 0.2;
    }),
  );
  const lit = $derived(land?.hills.filter((h) => h.id === chosen || h.id === pointed) ?? []);
</script>

<!-- The names below are real buttons; a click on the land beside them is a convenience for the mouse. -->
<!-- svelte-ignore a11y_click_events_have_key_events, a11y_no_noninteractive_element_interactions -->
<div class={['land', { over: pointed }]} role="group" aria-label="The map of your skills" bind:this={frame} bind:clientWidth={box.width} bind:clientHeight={box.height} {onpointermove} onpointerleave={() => onpoint(null)} onclick={(e) => onchoose(under(e))}>
  <div class="ground">
    <canvas class="relief" bind:this={relief} aria-hidden="true"></canvas>
    {#if land}
      <svg viewBox="0 0 {land.width} {land.height}" preserveAspectRatio="none" aria-hidden="true">
        <path class="thin" d={land.thin} />
        <path class="strong" d={land.strong} />
        {#each lit as h (h.id)}<path class={['ring', { chosen: h.id === chosen }]} d={h.rings} />{/each}
        {#each figures as g, i (i)}<text x={g.x} y={g.y} dy="0.34em" transform="rotate({(g.turn * 180) / Math.PI} {g.x} {g.y})">{g.height}</text>{/each}
      </svg>
    {/if}
  </div>
  <canvas class="fog" bind:this={sky} aria-hidden="true"></canvas>
  {#if land}
    <div class="names">
      {#each names as h (h.id)}
        <button
          class={['hill', { clear: h.clear, chosen: h.id === chosen, pointed: h.id === pointed }]}
          style:left="{(h.x / land.width) * 100}%"
          style:top="{(h.y / land.height) * 100}%"
          aria-pressed={h.id === chosen}
          aria-label="{h.skill.name}. {h.clear ? `Height ${h.height}` : 'Still in fog'}{h.skill.now ? '. Your goal at the moment' : ''}"
          onclick={(e) => {
            e.stopPropagation();
            onchoose(h.id === chosen ? null : h.id);
          }}
          onfocus={(e) => e.currentTarget.matches(':focus-visible') && onpoint(h.id)}
          onblur={() => onpoint(null)}
        >
          <span class="top">
            {#if h.skill.now}<svg class="flag" viewBox="0 0 18 24"><path class="cloth" d="M3 2.500c5-2 7 2.500 13 .5-1.500 2-1.500 4.500 0 7-6 2-8-2.500-13-.5z" /><path d="M3 1v22" /></svg>
            {:else}<svg class="peak" viewBox="0 0 12 12"><path d="M6 1.800 10.800 10H1.200z" /></svg>{/if}
            {#if h.clear}<b class="tabular">{h.height}</b>{/if}
          </span>
          <span class="name">{h.skill.name}</span>
        </button>
      {/each}
    </div>
  {/if}
</div>

<style>
  .land {
    --px: 0;
    --py: 0;
    --halo: #e2eaeb;
    --contour: #58777f;
    --figure: #3b5860;
    position: absolute;
    inset: 0;
    overflow: hidden;
  }
  :global([data-light='evening']) .land {
    --halo: #14242b;
    --contour: #86a5ae;
    --figure: #9db8c0;
  }
  .over {
    cursor: pointer;
  }
  .ground,
  .names,
  .fog {
    position: absolute;
    inset: 0;
    transition: translate 1.4s cubic-bezier(0.2, 0.6, 0.3, 1);
  }
  /* The fog hangs above the land: when the head moves, it shifts more than the hills do. */
  .ground,
  .names {
    translate: calc(var(--px) * -4px) calc(var(--py) * -3px);
  }
  .fog {
    inset: -20px;
    width: calc(100% + 40px);
    height: calc(100% + 40px);
    translate: calc(var(--px) * -13px) calc(var(--py) * -9px);
    pointer-events: none;
  }
  .relief,
  .ground svg {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
  }
  .relief {
    filter: blur(5px);
  }
  .ground path {
    fill: none;
    stroke: var(--contour);
    vector-effect: non-scaling-stroke;
  }
  .thin {
    stroke-opacity: 0.55;
  }
  .strong {
    stroke-width: 1.6;
    stroke-opacity: 0.85;
  }
  .ground .ring {
    stroke: var(--sky);
    stroke-width: 1.5;
    animation: appear var(--calm);
  }
  .ground .ring.chosen {
    stroke-width: 2;
  }
  text {
    font: 500 11px var(--sans);
    text-anchor: middle;
    fill: var(--figure);
    stroke: var(--halo);
    stroke-width: 5px;
    stroke-opacity: 0.62;
    stroke-linejoin: round;
    paint-order: stroke;
    letter-spacing: 0.02em;
  }

  .names {
    pointer-events: none;
  }
  .hill {
    position: absolute;
    display: grid;
    justify-items: center;
    min-width: 84px;
    padding: 0 6px 4px;
    translate: -50% -13px;
    color: var(--ink);
    pointer-events: auto;
    text-shadow:
      0 0 3px var(--halo),
      0 0 6px var(--halo);
  }
  /* The lines stop where a name stands. */
  .hill::before {
    content: '';
    position: absolute;
    inset: 2px -10px -6px;
    z-index: -1;
    background: radial-gradient(closest-side, var(--halo) 35%, transparent);
    opacity: 0.86;
  }
  .hill:not(.clear)::before {
    opacity: 0;
  }
  .top {
    display: flex;
    align-items: center;
    gap: 5px;
    height: 24px;
    font-size: var(--t-2);
  }
  b {
    font-weight: 600;
  }
  .top svg {
    fill: none;
    stroke: currentColor;
    stroke-width: 1.6;
    stroke-linejoin: round;
    stroke-linecap: round;
    overflow: visible;
  }
  .peak {
    width: 11px;
    height: 11px;
  }
  .clear .peak {
    fill: currentColor;
  }
  .flag {
    width: 18px;
    height: 24px;
    translate: 7px -9px;
  }
  .flag .cloth {
    fill: var(--lamp-fill);
    stroke: var(--lamp-fill);
  }
  .name {
    font: italic 450 clamp(1.125rem, 0.6rem + 0.5vw, 1.5rem) / 1.1 var(--serif);
    white-space: nowrap;
  }
  .hill:not(.clear) {
    color: var(--ink-2);
    text-shadow: none;
  }
  :global([data-light='evening']) .hill:not(.clear) {
    color: color-mix(in oklab, var(--ink) 84%, var(--ink-2));
  }
  .hill:not(.clear) .peak {
    opacity: 0.7;
  }
  .hill.pointed,
  .hill.chosen {
    color: var(--sky);
  }
  .chosen .name {
    text-decoration: underline 1.5px;
    text-underline-offset: 0.22em;
  }
  @keyframes appear {
    from {
      opacity: 0;
    }
  }
  @media (max-width: 640px) {
    .name {
      font-size: 0.9375rem;
    }
    .top {
      height: 20px;
      font-size: var(--t-1);
    }
    .hill {
      min-width: 64px;
      translate: -50% -10px;
    }
  }
</style>
