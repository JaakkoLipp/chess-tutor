<!-- Maren's marks and the student's: arrows above the pieces, rings and hatching behind them, so that a ring goes round
     the piece and does not cross it out. -->
<script lang="ts">
  import { fade } from 'svelte/transition';
  import type { Color, Mark, Square, Tone } from '../lib/protocol';
  import { arrow, hatch, ring, type Stroke } from './strokes';

  interface Props {
    marks: Mark[];
    view: Color;
    layer: 'above' | 'below';
    /** Where pieces stand: an arrow does not cover the one it points at. */
    pieces?: ReadonlySet<Square>;
    strength?: number;
    /** Being drawn right now by the student: follow the hand, do not animate. */
    still?: boolean;
    /** Not said by anybody, only a help to the eye: thin, and it comes slowly out of the fog. */
    quiet?: boolean;
  }
  let { marks, view, layer, pieces, strength = 1, still = false, quiet = false }: Props = $props();

  interface Drawing {
    key: string;
    what: Mark['do'];
    tone: Tone;
    strokes: Stroke[];
  }

  const id = $props.id();
  const DRAW_MS = 300;

  const drawings = $derived.by(() => {
    const all = new Map<string, Drawing>();
    const put = (what: Mark['do'], where: string, tone: Tone, strokes: () => Stroke[]) => {
      const key = `${what}-${where}-${tone}-${view}`;
      if (!all.has(key)) all.set(key, { key, what, tone, strokes: strokes() });
    };
    for (const m of marks) {
      if ((m.do === 'arrow') !== (layer === 'above')) continue;
      if (m.do === 'arrow') put(m.do, m.from + m.to, m.tone, () => arrow(m.from, m.to, view, m.tone, quiet ? 0.45 : 1, pieces?.has(m.to)));
      else m.squares.forEach((s: Square) => put(m.do, s, m.tone, () => (m.do === 'ring' ? ring : hatch)(s, view, m.tone)));
    }
    return [...all.values()];
  });
</script>

<svg
  class={[layer, { still: still || quiet, quiet }]}
  viewBox="0 0 8 8"
  aria-hidden="true"
  style:opacity={strength}
  in:fade|global={{ duration: quiet ? 600 : 0 }}
  out:fade|global={{ duration: quiet ? 120 : 0 }}
>
  {#each drawings as d (d.key)}
    <g class="mark {d.tone} {d.what}" out:fade={{ duration: still ? 0 : 150 }}>
      {#each d.strokes as s, i (i)}
        <mask id="{id}{d.key}{i}" maskUnits="userSpaceOnUse" x="-1" y="-1" width="10" height="10">
          <path
            class="spine"
            d={s.spine}
            pathLength="1"
            stroke-width={s.reach}
            style:animation-duration="{(s.end - s.start) * DRAW_MS}ms"
            style:animation-delay="{s.start * DRAW_MS}ms"
          />
        </mask>
      {/each}
      {#if d.what !== 'shade'}
        {#each d.strokes as s, i (i)}
          <path class="edge" d={s.shape} mask="url(#{id}{d.key}{i})" />
        {/each}
      {/if}
      {#each d.strokes as s, i (i)}
        <path class="ink" d={s.shape} mask="url(#{id}{d.key}{i})" />
      {/each}
    </g>
  {/each}
</svg>

<style>
  svg {
    position: absolute;
    inset: 0 auto auto 0;
    width: var(--fit, 100%);
    height: var(--fit, 100%);
    overflow: visible;
    pointer-events: none;
    transition: opacity var(--calm);
  }
  .above {
    z-index: 9;
  }
  .below {
    z-index: 1;
  }
  .idea {
    --mark: var(--mark-idea);
  }
  .danger {
    --mark: var(--mark-danger);
  }
  .good {
    --mark: var(--mark-good);
  }
  .you {
    --mark: var(--mark-you);
  }
  .mark {
    opacity: 0.95;
  }
  .shade {
    opacity: 0.62;
  }
  .ink {
    fill: var(--mark);
    stroke: var(--mark);
    stroke-width: 0.018;
    stroke-linejoin: round;
  }
  /* Like the casing of a road on a map: a thin light edge keeps the stroke readable on sand, fog and pieces alike. */
  .edge {
    fill: var(--mark-edge);
    stroke: var(--mark-edge);
    stroke-width: 0.066;
    stroke-linejoin: round;
    opacity: 0.8;
  }
  .spine {
    fill: none;
    stroke: #fff;
    stroke-linecap: butt;
    stroke-linejoin: round;
    stroke-dasharray: 1 2;
    stroke-dashoffset: 1;
    animation: draw linear forwards;
  }
  .still .spine {
    animation: none;
    stroke-dashoffset: 0;
  }
  .still .mark {
    opacity: 0.7;
  }
  .quiet .shade {
    opacity: 0.34;
  }
  .quiet .edge {
    stroke-width: 0.03;
    opacity: 0.55;
  }
  @keyframes draw {
    to {
      stroke-dashoffset: 0;
    }
  }
  @media (prefers-reduced-motion: reduce) {
    .mark {
      animation: appear 160ms !important;
    }
  }
  @keyframes appear {
    from {
      opacity: 0;
    }
  }
</style>
