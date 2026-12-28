<!-- The score sheet: a full one beside the board when there is room, otherwise the last moves in one line. -->
<script lang="ts">
  import { MediaQuery } from 'svelte/reactivity';
  import { before, nth } from '../lib/count';
  import type { PlayedMove } from '../lib/protocol';
  import Icon from './Icon.svelte';

  interface Props {
    moves: PlayedMove[];
    /** Where the game began, when that is not the usual starting position. */
    start?: string | null;
    /** Index of the position on the board; null is the present. */
    looking: number | null;
    onlook: (index: number) => void;
    brief?: boolean;
  }
  let { moves, start = null, looking, onlook, brief = false }: Props = $props();

  const at = $derived(looking ?? moves.length - 1);
  /** One row for each move of chess. When Black began, White's place in the first row stays empty. */
  const rows = $derived.by(() => {
    const [first, out] = [before(start), [] as { n: number; pair: (number | null)[] }[]];
    moves.forEach((_, i) => {
      const half = first + i;
      if (out.at(-1)?.n !== nth(half)) out.push({ n: nth(half), pair: half % 2 ? [null] : [] });
      out[out.length - 1].pair.push(i);
    });
    return out;
  });
  const narrow = new MediaQuery('(max-width: 400px)');
  /** The current move and, where there is room, the one before it. */
  const last = $derived.by(() => {
    const row = Math.max(0, rows.findIndex((r) => r.pair.includes(Math.max(at, 0))));
    return rows.slice(Math.max(0, narrow.current ? row : row - 1), row + 1);
  });

  let list = $state<HTMLElement>();
  $effect(() => {
    void moves.length;
    list?.querySelector(`[data-i="${at}"]`)?.scrollIntoView({ block: 'nearest' });
  });
</script>

{#snippet move(i: number | null)}
  {#if i === null}<span class="move">…</span>{:else}<button class={['move', { here: i === at }]} data-i={i} aria-current={i === at ? 'true' : undefined} onclick={() => onlook(i)}>{moves[i].san}</button>{/if}
{/snippet}

{#if brief}
  <div class="ribbon tabular">
    <button class="step" aria-label="One move back" disabled={at < 0} onclick={() => onlook(at - 1)}><Icon name="prev" size={18} /></button>
    <span class="last">
      {#each last as r (r.n)}<span class="n">{r.n}</span>{#each r.pair as i (i)}{@render move(i)}{/each}{/each}
    </span>
    <button class="step" aria-label="One move forward" disabled={looking === null} onclick={() => onlook(at + 1)}><Icon name="next" size={18} /></button>
  </div>
{:else}
  <div class="sheet tabular">
    <ol bind:this={list}>
      {#each rows as r (r.n)}
        <li><span class="n">{r.n}</span>{#each r.pair as i (i)}{@render move(i)}{/each}</li>
      {:else}
        <li class="none">No moves yet</li>
      {/each}
    </ol>
    <div class="steps">
      <button class="step" aria-label="To the start" disabled={at < 0} onclick={() => onlook(-1)}><Icon name="first" size={18} /></button>
      <button class="step" aria-label="One move back" disabled={at < 0} onclick={() => onlook(at - 1)}><Icon name="prev" size={18} /></button>
      <button class="step" aria-label="One move forward" disabled={looking === null} onclick={() => onlook(at + 1)}><Icon name="next" size={18} /></button>
      <button class="step" aria-label="Back to now" disabled={looking === null} onclick={() => onlook(moves.length)}><Icon name="last" size={18} /></button>
    </div>
  </div>
{/if}

<style>
  .sheet {
    display: flex;
    flex-direction: column;
    height: 100%;
    font-size: var(--t-3);
  }
  ol {
    flex: 1;
    min-height: 0;
    overflow-y: auto;
    scrollbar-width: none;
  }
  li {
    display: grid;
    grid-template-columns: 28px 1fr 1fr;
    align-items: center;
    height: 32px;
    border-bottom: 1px solid color-mix(in oklab, var(--line) 70%, transparent);
  }
  .none {
    display: flex;
    color: var(--ink-2);
    font-size: var(--t-2);
    border: 0;
  }
  .n {
    color: var(--ink-2);
    font-size: var(--t-1);
  }
  .move {
    justify-self: start;
    padding: 2px 7px;
    margin-left: -7px;
    border-radius: 4px;
    line-height: 1.4;
    transition: background-color var(--quick);
  }
  .move:hover {
    background: color-mix(in oklab, var(--line) 60%, transparent);
  }
  .here {
    font-weight: 600;
    background: color-mix(in oklab, var(--last) 34%, transparent);
  }
  .steps {
    display: flex;
    justify-content: space-between;
    padding-top: 10px;
    margin-inline: -7px;
  }
  .step {
    display: grid;
    place-items: center;
    width: 32px;
    height: 32px;
    border-radius: 6px;
    color: var(--ink-2);
    transition: color var(--quick), opacity var(--quick);
  }
  .step:hover {
    color: var(--ink);
  }
  .step:disabled {
    opacity: 0.32;
  }
  .ribbon {
    display: flex;
    align-items: center;
    gap: 2px;
    font-size: var(--t-2);
  }
  .last {
    display: flex;
    align-items: center;
    gap: 4px;
    min-width: 0;
  }
  .last .move {
    margin: 0;
    padding-inline: 5px;
  }
  .last .n:not(:first-child) {
    margin-left: 8px;
  }
</style>
