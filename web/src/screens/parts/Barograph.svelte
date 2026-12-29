<!--
  Your last game as a barograph would have drawn it: one pen, one line, on paper whose time lines are arcs because the
  pen sits on an arm. High means you stood better. Maren's moments are rings on the line.
-->
<script lang="ts">
  import { nth } from '../../lib/count';
  import { smooth } from './line';
  import { tidy } from '../../lib/typeset';

  interface Props {
    curve: (number | null)[];
    /** Half moves that lie before this game, for games from a set position. */
    first?: number;
    moments: { id: number; ply: number; words: string; solved: number }[];
    foe: string;
    onopen: () => void;
  }
  let { curve, first = 0, moments, foe, onopen }: Props = $props();

  const last = $derived(Math.max(1, curve.length - 1));
  const known = $derived(curve.flatMap((win, ply) => (win === null ? [] : [{ ply, win }])));
  const x = (ply: number) => (Math.min(ply, last) / last) * 100;
  const y = (win: number) => 6 + (1 - win / 100) * 88; // a little air, so that a won game does not leave the paper
  const line = $derived(smooth(known.map((k) => [x(k.ply), y(k.win)])));

  const marks = $derived(moments.map((m) => ({ ...m, here: m.ply - first })));
  const at = (ply: number) => curve[ply] ?? known.findLast((k) => k.ply <= ply)?.win ?? 50;
  const tens = $derived(Array.from({ length: last }, (_, i) => i).filter((i) => i >= 6 && i <= last - 6 && (first + i) % 20 === 0));
</script>

<div class="barograph">
  <svg viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
    {#each [25, 50, 75] as win (win)}<path class={['rule', { even: win === 50 }]} d="M-60 {y(win)}H160" />{/each}
    {#each tens as ply (ply)}<path class="rule" d="M{x(ply)} 0Q{x(ply) + 1.1} 50 {x(ply)} 100" />{/each}
  </svg>
  {#key line}<svg class="pen" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true"><path d={line} /></svg>{/key}
  <span class="side" style:top="0">Better for you</span>
  <span class="side" style:bottom="0">Better for {foe}</span>
  {#each tens as ply (ply)}<span class="ten tabular" style:left="{x(ply)}%">{(first + ply) / 2}</span>{/each}
  {#each marks as { here, ...m } (m.id)}
    <button
      class={['moment', { solved: m.solved, right: x(here) > 70 }]}
      style:left="{x(here)}%"
      style:top="{y(at(here))}%"
      aria-label="Move {nth(m.ply)}. {m.solved ? 'You have talked about it.' : 'Not talked about yet.'}"
      onclick={onopen}
    >
      <span class="tip"><b class="tabular">Move {nth(m.ply)}</b>{#if m.words}<q>{tidy(m.words)}</q>{:else if !m.solved} not talked about yet{/if}</span>
    </button>
  {/each}
</div>

<style>
  .barograph {
    position: relative;
    height: 100%;
  }
  svg {
    position: absolute;
    inset: 0;
    width: 100%;
    height: 100%;
    overflow: visible;
  }
  path {
    fill: none;
    vector-effect: non-scaling-stroke;
    stroke-linejoin: round;
    stroke-linecap: round;
  }
  .rule {
    stroke: var(--line);
    stroke-opacity: 0.6;
  }
  .even {
    stroke-opacity: 1;
  }
  .pen path {
    stroke: var(--ink);
    stroke-width: 1.75;
  }
  .pen {
    animation: write 1400ms 200ms var(--ease-both) backwards;
  }
  @keyframes write {
    from {
      clip-path: inset(-5% 100% -5% 0);
    }
    to {
      clip-path: inset(-5% 0 -5% 0);
    }
  }
  .side,
  .ten {
    position: absolute;
    font-size: var(--t-1);
    line-height: 1.4;
    color: var(--ink-2);
  }
  .side {
    left: 0;
  }
  .ten {
    top: 100%;
    padding-top: 5px;
    translate: -50% 0;
  }
  .moment {
    position: absolute;
    display: grid;
    place-items: center;
    width: 36px;
    height: 36px;
    margin: -18px;
    animation: appear var(--calm) 1300ms backwards;
  }
  .moment::before {
    content: '';
    width: 13px;
    height: 13px;
    border: 2.25px solid var(--lamp-fill);
    border-radius: 50%;
    background: var(--air);
    transition: scale var(--quick);
  }
  .solved::before {
    background: var(--lamp-fill);
  }
  .moment:hover::before {
    scale: 1.2;
  }
  .tip {
    position: absolute;
    bottom: 32px;
    left: 8px;
    width: max-content;
    max-width: min(280px, 70vw);
    padding: 7px 11px 8px;
    border-radius: 5px;
    background: var(--ink);
    color: var(--air);
    font-size: var(--t-2);
    line-height: 1.35;
    text-align: left;
    opacity: 0;
    visibility: hidden;
    transition: opacity var(--quick), visibility var(--quick);
    z-index: 2;
  }
  .right .tip {
    left: auto;
    right: 8px;
  }
  .moment:hover .tip,
  .moment:focus-visible .tip {
    opacity: 1;
    visibility: visible;
  }
  b {
    font-weight: 600;
  }
  q {
    margin-left: 7px;
  }
  @keyframes appear {
    from {
      opacity: 0;
    }
  }
</style>
