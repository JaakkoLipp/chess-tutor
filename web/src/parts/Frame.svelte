<!--
  The hairline round the board that says which kind of position this is. Its label sits in a gap of the line,
  like the name of an isobar. Nobody may ever mistake a "what if" for the game.
-->
<script lang="ts">
  import type { Snippet } from 'svelte';

  export type Kind = 'game' | 'moment' | 'whatif' | 'simple' | 'puzzle' | 'past';
  let { kind, label = '', children }: { kind: Kind; label?: string; children: Snippet } = $props();

  let size = $state(0);
  let gap = $state(0);

  const OUT = 10; // px between the board and the line
  const line = $derived.by(() => {
    const [a, b, r] = [0.75, size + 2 * OUT - 0.75, 9];
    const start = a + 18;
    const end = label ? start + gap : start;
    return `M${end} ${a}H${b - r}Q${b} ${a} ${b} ${a + r}V${b - r}Q${b} ${b} ${b - r} ${b}H${a + r}Q${a} ${b} ${a} ${b - r}V${a + r}Q${a} ${a} ${a + r} ${a}H${start}`;
  });
</script>

<div class="frame {kind}" bind:clientWidth={size}>
  {@render children()}
  {#if kind !== 'game' && size}
    {#key kind}
      <svg style:inset="-{OUT}px" aria-hidden="true">
        <mask id="reveal-{kind}" maskUnits="userSpaceOnUse" x="-5" y="-5" width={size + 40} height={size + 40}><path class="pen" d={line} pathLength="1" /></mask>
        <path class="line" d={line} mask="url(#reveal-{kind})" />
      </svg>
    {/key}
    {#if label}{#key label}<p class="label" bind:clientWidth={gap} role="status">{label}</p>{/key}{/if}
  {/if}
</div>

<style>
  .frame {
    position: relative;
    --hue: var(--ink-2);
  }
  .moment {
    --hue: var(--lamp-text);
    --stroke: var(--lamp-fill);
  }
  .whatif {
    --hue: var(--sky);
    --dash: 9 6;
  }
  .simple {
    --hue: var(--sky);
    --dash: 1 6;
  }
  .past {
    --dash: 1 6;
  }
  svg {
    position: absolute;
    width: calc(100% + 20px);
    height: calc(100% + 20px);
    overflow: visible;
    pointer-events: none;
  }
  path {
    fill: none;
  }
  .line {
    stroke: var(--stroke, var(--hue));
    stroke-width: 1.5;
    stroke-linecap: round;
    stroke-dasharray: var(--dash, none);
  }
  .pen {
    stroke: #fff;
    stroke-width: 6;
    stroke-dasharray: 1 1;
    stroke-dashoffset: 1;
    animation: draw 700ms var(--ease-both) forwards;
  }
  .label {
    position: absolute;
    top: -20px;
    left: 9px;
    padding: 0 8px;
    line-height: 20px;
    white-space: nowrap;
    font-size: var(--t-2);
    font-weight: 550;
    color: var(--hue);
    animation: appear var(--scene);
  }
  @media (max-width: 640px) {
    .label {
      top: -18px;
      line-height: 16px;
      font-size: var(--t-1);
    }
  }
  @keyframes draw {
    to {
      stroke-dashoffset: 0;
    }
  }
  @keyframes appear {
    from {
      opacity: 0;
    }
  }
</style>
